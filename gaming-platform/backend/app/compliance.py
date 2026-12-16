from datetime import date
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import settings
from app.models import RestrictedState

DEFAULT_BLOCKED_STATES = {
    "AZ": "Cease & desist / regulatory restriction",
    "CA": "Statutory sweepstakes ban",
    "CT": "Statutory sweepstakes ban",
    "DE": "Regulatory enforcement restriction",
    "FL": "Regulatory restriction",
    "ID": "Statutory prize restriction",
    "IL": "Regulatory restriction",
    "IN": "Statutory sweepstakes ban",
    "IA": "Regulatory restriction",
    "LA": "Statutory sweepstakes ban",
    "MD": "Cease & desist enforcement",
    "ME": "Statutory sweepstakes ban",
    "MI": "Regulatory enforcement ban",
    "MN": "Regulatory restriction",
    "MS": "Regulatory restriction",
    "MT": "Statutory sweepstakes ban",
    "NJ": "Statutory sweepstakes ban",
    "NV": "Statutory gaming restriction",
    "NY": "Regulatory enforcement ban",
    "OK": "Statutory sweepstakes ban",
    "PA": "Regulatory restriction",
    "TN": "Statutory sweepstakes ban",
    "WA": "Statutory online gaming ban",
    "WV": "Regulatory restriction",
}


async def seed_restricted_states(db: AsyncSession) -> None:
    for code, reason in DEFAULT_BLOCKED_STATES.items():
        existing = await db.get(RestrictedState, code)
        if not existing:
            db.add(RestrictedState(state_code=code, reason=reason, active=True))
    await db.commit()


async def enforce_jurisdiction(db: AsyncSession, state_code: str) -> None:
    stmt = select(RestrictedState).where(
        RestrictedState.state_code == state_code.upper(),
        RestrictedState.active.is_(True),
    )
    restricted = (await db.execute(stmt)).scalar_one_or_none()
    if restricted:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Promotional sweepstakes play is unavailable in {state_code.upper()}.",
        )


def enforce_age(dob: date, min_age: int = 18) -> None:
    today = date.today()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age < min_age:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Must be at least {min_age} years old to participate.",
        )


def enforce_kitty_exposure(bet_sc: Decimal, max_multiplier: Decimal) -> None:
    potential_win = bet_sc * max_multiplier
    if potential_win > settings.max_single_win_sc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bet exceeds max single-spin payout cap of {settings.max_single_win_sc} SC.",
        )
