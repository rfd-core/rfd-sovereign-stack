import uuid
from decimal import Decimal
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import LedgerTransaction, Wallet


async def _get_existing_tx(db: AsyncSession, idempotency_key: str) -> LedgerTransaction | None:
    stmt = select(LedgerTransaction).where(LedgerTransaction.idempotency_key == idempotency_key)
    return (await db.execute(stmt)).scalar_one_or_none()


async def _lock_wallet(db: AsyncSession, user_id: uuid.UUID) -> Wallet:
    stmt = select(Wallet).where(Wallet.user_id == user_id).with_for_update()
    wallet = (await db.execute(stmt)).scalar_one_or_none()
    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found.")
    return wallet


async def credit_amoe_or_bonus_sc(
    db: AsyncSession,
    user_id: uuid.UUID,
    amount: Decimal,
    idempotency_key: str,
    tx_type: str = "amoe",
) -> Wallet:
    if await _get_existing_tx(db, idempotency_key):
        return await _lock_wallet(db, user_id)

    wallet = await _lock_wallet(db, user_id)
    wallet.unplayed_sc += amount
    total_sc = wallet.unplayed_sc + wallet.redeemable_sc

    db.add(
        LedgerTransaction(
            idempotency_key=idempotency_key,
            user_id=user_id,
            currency="SC",
            tx_type=tx_type,
            amount=amount,
            balance_after=total_sc,
        )
    )
    await db.commit()
    await db.refresh(wallet)
    return wallet


async def place_bet(
    db: AsyncSession,
    user_id: uuid.UUID,
    currency: str,
    amount: Decimal,
    idempotency_key: str,
    game_id: str,
) -> Wallet:
    if amount <= 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Bet amount must be positive.")

    if await _get_existing_tx(db, idempotency_key):
        return await _lock_wallet(db, user_id)

    wallet = await _lock_wallet(db, user_id)

    if currency == "GC":
        stake = int(amount)
        if wallet.gc_balance < stake:
            raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient GC balance.")
        wallet.gc_balance -= stake
        bal_after = Decimal(wallet.gc_balance)
    elif currency == "SC":
        total_sc = wallet.unplayed_sc + wallet.redeemable_sc
        if total_sc < amount:
            raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient SC balance.")
        # Consume unplayed_sc first to satisfy 1x playthrough requirement
        if wallet.unplayed_sc >= amount:
            wallet.unplayed_sc -= amount
        else:
            remainder = amount - wallet.unplayed_sc
            wallet.unplayed_sc = Decimal("0.00")
            wallet.redeemable_sc -= remainder
        bal_after = wallet.unplayed_sc + wallet.redeemable_sc
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid currency.")

    db.add(
        LedgerTransaction(
            idempotency_key=idempotency_key,
            user_id=user_id,
            currency=currency,
            tx_type="bet",
            amount=-amount,
            balance_after=bal_after,
            game_id=game_id,
        )
    )
    await db.commit()
    await db.refresh(wallet)
    return wallet


async def credit_win(
    db: AsyncSession,
    user_id: uuid.UUID,
    currency: str,
    amount: Decimal,
    idempotency_key: str,
    game_id: str,
) -> Wallet:
    if amount < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Win amount cannot be negative.")

    if await _get_existing_tx(db, idempotency_key):
        return await _lock_wallet(db, user_id)

    wallet = await _lock_wallet(db, user_id)

    if currency == "GC":
        wallet.gc_balance += int(amount)
        bal_after = Decimal(wallet.gc_balance)
    elif currency == "SC":
        # Gameplay winnings go directly into redeemable_sc
        wallet.redeemable_sc += amount
        bal_after = wallet.unplayed_sc + wallet.redeemable_sc
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid currency.")

    db.add(
        LedgerTransaction(
            idempotency_key=idempotency_key,
            user_id=user_id,
            currency=currency,
            tx_type="win",
            amount=amount,
            balance_after=bal_after,
            game_id=game_id,
        )
    )
    await db.commit()
    await db.refresh(wallet)
    return wallet
