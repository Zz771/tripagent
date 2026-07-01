"""FastAPI主应用"""

import logging
import sys

# Windows GBK 终端兼容：hello_agents 库内有 emoji print，需 UTF-8 输出
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from ..config import get_settings, validate_config, print_config
from .routes import trip, poi, map as map_routes

# 获取配置
settings = get_settings()
http_logger = logging.getLogger("trip_planner.http")

# 创建FastAPI应用
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="基于HelloAgents框架的智能旅行规划助手API",
    docs_url="/docs",
    redoc_url="/redoc"
)

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(trip.router, prefix="/api")
app.include_router(poi.router, prefix="/api")
app.include_router(map_routes.router, prefix="/api")


def _log_http_request_start(request: Request, logger=http_logger) -> None:
    client = request.client.host if request.client else "unknown"
    message = (
        "HTTP request started "
        f"method={request.method} "
        f"path={request.url.path} "
        f"client={client}"
    )
    logger.info(message)
    print(f"INFO:trip_planner.http:{message}", flush=True)


def _log_http_request_end(request: Request, status_code: int, logger=http_logger) -> None:
    message = (
        "HTTP request finished "
        f"method={request.method} "
        f"path={request.url.path} "
        f"status_code={status_code}"
    )
    logger.info(message)
    print(f"INFO:trip_planner.http:{message}", flush=True)


@app.middleware("http")
async def log_all_http_requests(request: Request, call_next):
    _log_http_request_start(request)
    response = await call_next(request)
    _log_http_request_end(request, response.status_code)
    return response


@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    print("\n" + "="*60)
    print(f" {settings.app_name} v{settings.app_version}")
    print("="*60)
    
    # 打印配置信息
    print_config()
    
    # 验证配置
    try:
        validate_config()
        print("\n 配置验证通过")
    except ValueError as e:
        print(f"\n 配置验证失败:\n{e}")
        print("\n请检查.env文件并确保所有必要的配置项都已设置")
        raise
    
    print("\n" + "="*60)
    print(f" API文档: http://localhost:{settings.port}/docs")
    print(f" ReDoc文档: http://localhost:{settings.port}/redoc")
    print("="*60 + "\n")


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭事件"""
    print("\n" + "="*60)
    print(" 应用正在关闭...")
    print("="*60 + "\n")


@app.get("/")
async def root():
    """根路径"""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
        "docs": "/docs",
        "redoc": "/redoc"
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "app.api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True
    )

