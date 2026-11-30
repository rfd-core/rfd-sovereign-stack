from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.auth import router as auth_router
from app.cashier import router as cashier_router
from fastapi.middleware.cors import CORSMiddleware
from app.amoe import router as amoe_router
from app.compliance import seed_restricted_states
from app.database import AsyncSessionLocal, Base, engine
from app.rgs_webhooks import router as rgs_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        await seed_restricted_states(session)
    yield


app = FastAPI(
    title="Alibamu Nation Sweepstakes Core API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://alibamunation.com", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(rgs_router)
app.include_router(amoe_router)


@app.get("/health")
async def health():
    return {"status": "ok", "platform": "alibamunation.com"}

app.include_router(auth_router)
app.include_router(cashier_router)
