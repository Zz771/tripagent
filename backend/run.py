"""启动脚本"""

import logging
import os
import sys
from pathlib import Path
import uvicorn
from app.config import get_settings

# 禁用 stdout 缓冲，让 print 实时输出
os.environ["PYTHONUNBUFFERED"] = "1"

# 修复 Windows GBK 终端无法输出 hello_agents 内部 emoji 的问题
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def configure_logging(log_level: str, log_file: Path | None = None) -> None:
    """Configure app logging and quiet noisy reload watcher messages."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s:%(name)s:%(message)s")
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    root_logger.addHandler(stream_handler)

    if log_file is None:
        log_file = Path(__file__).resolve().parent / "logs" / "app.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    logging.getLogger("watchfiles.main").setLevel(logging.WARNING)


def build_uvicorn_options(settings=None) -> dict:
    settings = settings or get_settings()
    base_dir = Path(__file__).resolve().parent
    reload_enabled = os.getenv("UVICORN_RELOAD", "").lower() in {"1", "true", "yes"}

    options = {
        "app": "app.api.main:app",
        "host": settings.host,
        "port": settings.port,
        "reload": reload_enabled,
        "log_level": settings.log_level.lower(),
    }
    if reload_enabled:
        options["reload_dirs"] = [str(base_dir / "app")]
    return options


if __name__ == "__main__":
    settings = get_settings()
    configure_logging(settings.log_level)
    uvicorn_options = build_uvicorn_options(settings)
    app_path = uvicorn_options.pop("app")
    uvicorn.run(app_path, **uvicorn_options)
