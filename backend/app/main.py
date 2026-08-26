"""FastAPI 入口。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import init_db
from .routers import chat, experts, scan

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # 预热专家种子数据
    from .database import SessionLocal
    from .routers.experts import list_experts

    with SessionLocal() as db:
        list_experts(db=db)
    logger.info("Backend 启动完成")
    yield


app = FastAPI(title="银行防火墙 AI 合规助手", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Demo 用途；生产应限制
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(experts.router)
app.include_router(chat.router)
app.include_router(scan.router)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "bank-firewall-backend"}
