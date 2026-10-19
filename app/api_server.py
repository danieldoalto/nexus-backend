from __future__ import annotations

import argparse

import uvicorn

from app.config import get_settings
from app.logging_utils import log_app_event, setup_logging


def main() -> None:
    settings = get_settings()
    setup_logging()

    parser = argparse.ArgumentParser(description="Inicia a API usando config.yml como padrao.")
    parser.add_argument("--host", default=settings.api.host)
    parser.add_argument("--port", type=int, default=settings.api.port)
    args = parser.parse_args()

    log_app_event(
        "api_server.start",
        "API server runner starting",
        component="api_server",
        operation="main",
        status="started",
        meta={"host": args.host, "port": args.port, "app_module": settings.api.app_module},
    )
    uvicorn.run(settings.api.app_module, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
