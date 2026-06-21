"""
出租房 / 物业 / 公司 / 宿舍管理系统 —— API 入口

运营级部署目标:2500 房间 或 1000 户 / 20000 人员
货币:统一使用 USD($)
支付方式:现金(cash) / USDT
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, engine
from app.routers import organizations, rooms, persons, contracts, access, utilities, broadband, payments

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="出租房/物业/公司/宿舍管理系统",
    description="门禁 · 水电 · 宽带预付费 · 按人数收费 · 现金/USDT 支付,货币统一 USD($)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(organizations.router)
app.include_router(rooms.router)
app.include_router(persons.router)
app.include_router(contracts.router)
app.include_router(access.router)
app.include_router(utilities.router)
app.include_router(broadband.router)
app.include_router(payments.router)


@app.get("/", tags=["健康检查"])
def root():
    return {"status": "ok", "service": "property-management-system", "currency": "USD"}


@app.get("/health", tags=["健康检查"])
def health():
    return {"status": "healthy"}
