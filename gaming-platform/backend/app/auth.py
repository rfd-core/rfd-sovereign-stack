from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException, Header, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models import User, Wallet, LedgerEntry

router = APIRouter(prefix="/auth", tags=["Authentication & Compliance"])

# 24 Restricted Jurisdictions (Sweepstakes Excluded States)
RESTRICTED_STATES = {
    "AZ", "CA", "CT", "DE", "FL", "IA", "ID", "IL", "IN", "LA", "MD", "ME",
    "MI", "MN", "MS", "MT", "NV", "NJ", "NY", "OK", "PA", "RI", "TN", "WA", "WV"
}


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str
    password: str
    dob: date
    state_code: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


def create_access_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=24),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


async def get_current_user(
    authorization: str = Header(..., description="Bearer <token>"),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid auth header.")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        user_id = payload.get("sub")
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register_player(payload: RegisterRequest, db: AsyncSession = Depends(get_db)):
    state = payload.state_code.strip().upper()
    if state in RESTRICTED_STATES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Sweepstakes play is not available in {state}.",
        )

    today = date.today()
    age = today.year - payload.dob.year - ((today.month, today.day) < (payload.dob.month, payload.dob.day))
    if age < 21:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Players must be at least 21 years of age.",
        )

    existing = await db.execute(
        select(User).where((User.email == payload.email.lower()) | (User.username == payload.username))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email or username already registered.")

    pw_hash = bcrypt.hashpw(payload.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    user = User(
        email=payload.email.lower(),
        username=payload.username.strip(),
        password_hash=pw_hash,
        state_code=state,
        is_age_verified=True,
    )
    db.add(user)
    await db.flush()

    # Initialize Dual-Currency Wallet (10,000 Welcome GC + 1.00 Welcome SC with 1x playthrough)
    wallet = Wallet(
        user_id=user.id,
        gc_balance=Decimal("10000.00"),
        sc_unplayed=Decimal("1.00"),
        sc_redeemable=Decimal("0.00"),
    )
    db.add(wallet)
    db.add(LedgerEntry(
        user_id=user.id,
        currency="GC",
        tx_type="WELCOME_BONUS",
        amount=Decimal("10000.00"),
        balance_after=Decimal("10000.00"),
        reference_id=f"welcome_gc_{user.id}",
    ))
    db.add(LedgerEntry(
        user_id=user.id,
        currency="SC",
        tx_type="WELCOME_BONUS",
        amount=Decimal("1.00"),
        balance_after=Decimal("1.00"),
        reference_id=f"welcome_sc_{user.id}",
    ))
    await db.commit()

    return {
        "access_token": create_access_token(str(user.id)),
        "token_type": "bearer",
        "user": {"id": str(user.id), "username": user.username, "state_code": user.state_code},
    }


@router.post("/login")
async def login_player(payload: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if not user or not bcrypt.checkpw(payload.password.encode("utf-8"), user.password_hash.encode("utf-8")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    return {
        "access_token": create_access_token(str(user.id)),
        "token_type": "bearer",
        "user": {"id": str(user.id), "username": user.username, "state_code": user.state_code},
    }
