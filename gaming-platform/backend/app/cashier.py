from datetime import datetime, timezone
from decimal import Decimal
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.models import User, Wallet, LedgerEntry

router = APIRouter(prefix="/cashier", tags=["Cashier & AMOE"])


class RedeemRequest(BaseModel):
    amount_sc: Decimal
    payout_method: str = "ACH"
    destination_tag: str


@router.get("/wallet")
async def get_wallet_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Wallet).where(Wallet.user_id == current_user.id))
    wallet = result.scalar_one()
    return {
        "username": current_user.username,
        "state_code": current_user.state_code,
        "gc_balance": float(wallet.gc_balance),
        "sc_unplayed": float(wallet.sc_unplayed),
        "sc_redeemable": float(wallet.sc_redeemable),
        "sc_total": float(wallet.sc_unplayed + wallet.sc_redeemable),
        "min_redeem_sc": float(settings.min_redeem_sc),
    }


@router.post("/claim-daily-sc")
async def claim_daily_amoe_sc(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Free Alternative Method of Entry (AMOE): 0.25 SC once per UTC day with 1x playthrough."""
    today_key = f"amoe_{current_user.id}_{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    existing = await db.execute(select(LedgerEntry).where(LedgerEntry.reference_id == today_key))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily Free SC already claimed today. Come back tomorrow!",
        )

    result = await db.execute(select(Wallet).where(Wallet.user_id == current_user.id).with_for_update())
    wallet = result.scalar_one()
    bonus = Decimal(str(settings.daily_amoe_sc))
    wallet.sc_unplayed += bonus

    db.add(LedgerEntry(
        user_id=current_user.id,
        currency="SC",
        tx_type="DAILY_AMOE",
        amount=bonus,
        balance_after=wallet.sc_unplayed + wallet.sc_redeemable,
        reference_id=today_key,
    ))
    await db.commit()

    return {
        "status": "claimed",
        "credited_sc": float(bonus),
        "sc_total": float(wallet.sc_unplayed + wallet.sc_redeemable),
    }


@router.post("/redeem")
async def request_sc_redemption(
    payload: RedeemRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Redeem played-through (1x) Sweepstakes Coins at 1 SC = $1.00 USD (minimum 50.00 SC)."""
    min_redeem = Decimal(str(settings.min_redeem_sc))
    if payload.amount_sc < min_redeem:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Minimum redemption is {min_redeem} SC.",
        )

    result = await db.execute(select(Wallet).where(Wallet.user_id == current_user.id).with_for_update())
    wallet = result.scalar_one()

    if wallet.sc_redeemable < payload.amount_sc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Insufficient redeemable SC. Available: {wallet.sc_redeemable} SC (1x playthrough required).",
        )

    wallet.sc_redeemable -= payload.amount_sc
    ref_id = f"redeem_{uuid.uuid4().hex[:12]}"
    db.add(LedgerEntry(
        user_id=current_user.id,
        currency="SC",
        tx_type="REDEMPTION_REQUEST",
        amount=-payload.amount_sc,
        balance_after=wallet.sc_unplayed + wallet.sc_redeemable,
        reference_id=ref_id,
    ))
    await db.commit()

    return {
        "status": "pending_review",
        "reference_id": ref_id,
        "redeemed_sc": float(payload.amount_sc),
        "usd_value": float(payload.amount_sc),
        "payout_method": payload.payout_method,
        "remaining_redeemable_sc": float(wallet.sc_redeemable),
    }
