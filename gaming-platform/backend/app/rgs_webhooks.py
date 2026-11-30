import hashlib
import hmac
import uuid
from decimal import Decimal
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.compliance import enforce_jurisdiction, enforce_kitty_exposure
from app.config import settings
from app.database import get_db
from app.models import User, Wallet
from app.wallet_engine import credit_win, place_bet

router = APIRouter(prefix="/rgs", tags=["RGS Seamless Wallet"])


class RGSBetRequest(BaseModel):
    user_id: uuid.UUID
    currency: str  # GC | SC
    amount: Decimal
    round_id: str
    game_id: str
    max_multiplier: Decimal = Decimal("500.00")


class RGSWinRequest(BaseModel):
    user_id: uuid.UUID
    currency: str  # GC | SC
    amount: Decimal
    round_id: str
    game_id: str


async def verify_rgs_signature(request: Request, x_rgs_signature: str = Header(...)) -> None:
    raw_body = await request.body()
    expected = hmac.new(
        settings.rgs_api_secret.encode(),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, x_rgs_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid RGS HMAC signature.")


@router.get("/balance/{user_id}")
async def get_balance(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(verify_rgs_signature),
):
    wallet = await db.get(Wallet, user_id)
    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found.")
    return {
        "user_id": str(user_id),
        "gc_balance": wallet.gc_balance,
        "sc_balance": str(wallet.unplayed_sc + wallet.redeemable_sc),
        "redeemable_sc": str(wallet.redeemable_sc),
    }


@router.post("/bet")
async def rgs_bet(
    payload: RGSBetRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(verify_rgs_signature),
):
    user = await db.get(User, payload.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if payload.currency == "SC":
        await enforce_jurisdiction(db, user.state_code)
        enforce_kitty_exposure(payload.amount, payload.max_multiplier)

    wallet = await place_bet(
        db=db,
        user_id=payload.user_id,
        currency=payload.currency,
        amount=payload.amount,
        idempotency_key=f"bet:{payload.round_id}",
        game_id=payload.game_id,
    )
    return {
        "status": "ok",
        "gc_balance": wallet.gc_balance,
        "sc_balance": str(wallet.unplayed_sc + wallet.redeemable_sc),
    }


@router.post("/win")
async def rgs_win(
    payload: RGSWinRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(verify_rgs_signature),
):
    wallet = await credit_win(
        db=db,
        user_id=payload.user_id,
        currency=payload.currency,
        amount=payload.amount,
        idempotency_key=f"win:{payload.round_id}",
        game_id=payload.game_id,
    )
    return {
        "status": "ok",
        "gc_balance": wallet.gc_balance,
        "sc_balance": str(wallet.unplayed_sc + wallet.redeemable_sc),
    }
