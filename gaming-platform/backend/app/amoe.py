import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.compliance import enforce_jurisdiction
from app.config import settings
from app.database import get_db
from app.models import User
from app.wallet_engine import credit_amoe_or_bonus_sc

router = APIRouter(prefix="/amoe", tags=["Free Entry / AMOE"])


@router.post("/daily-claim/{user_id}")
async def claim_daily_sc(user_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    await enforce_jurisdiction(db, user.state_code)

    now = datetime.now(timezone.utc)
    if user.last_daily_amoe_at and (now - user.last_daily_amoe_at) < timedelta(hours=24):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily free SC bonus already claimed within the last 24 hours.",
        )

    day_key = now.strftime("%Y-%m-%d")
    user.last_daily_amoe_at = now
    wallet = await credit_amoe_or_bonus_sc(
        db=db,
        user_id=user.id,
        amount=settings.daily_amoe_sc,
        idempotency_key=f"daily-amoe:{user.id}:{day_key}",
        tx_type="amoe",
    )
    return {
        "status": "claimed",
        "credited_sc": str(settings.daily_amoe_sc),
        "unplayed_sc": str(wallet.unplayed_sc),
        "redeemable_sc": str(wallet.redeemable_sc),
    }
