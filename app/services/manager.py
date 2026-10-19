from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

import yaml
from pydantic import ValidationError

from app.config import get_settings
from app.logging_utils import log_app_event, log_security_event
from app.models import ServiceConfig

logger = logging.getLogger(__name__)


class ServiceManager:
    def __init__(self, config_root: str | Path | None = None) -> None:
        default_root = get_settings().services.config_root_path
        self.config_root = Path(config_root) if config_root is not None else default_root
        self.services_db: dict[str, ServiceConfig] = {}
        self.service_paths: dict[str, Path] = {}

    async def load_services(self) -> dict[str, ServiceConfig]:
        started_at = time.perf_counter()
        service_files = await asyncio.to_thread(self._discover_service_files)

        loaded_services: dict[str, ServiceConfig] = {}
        loaded_paths: dict[str, Path] = {}
        for service_file in service_files:
            loaded_entry = await asyncio.to_thread(self._load_service_file, service_file)
            if loaded_entry is None:
                continue
            service, service_dir = loaded_entry

            if service.id in loaded_services:
                log_security_event(
                    "service.duplicate_id_ignored",
                    "Duplicate service id ignored during load",
                    component="services.manager",
                    operation="load_services",
                    service_id=service.id,
                    meta={"service_file": service_file.as_posix()},
                )
                continue

            loaded_services[service.id] = service
            loaded_paths[service.id] = service_dir

        self.services_db = loaded_services
        self.service_paths = loaded_paths
        log_app_event(
            "service.load.completed",
            "Service definitions loaded from disk",
            component="services.manager",
            operation="load_services",
            status="success",
            duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
            meta={"services_count": len(self.services_db)},
        )
        return self.services_db

    def get_service(self, service_id: str) -> ServiceConfig | None:
        return self.services_db.get(service_id)

    def list_services(self) -> list[ServiceConfig]:
        return list(self.services_db.values())

    def get_service_path(self, service_id: str) -> Path | None:
        return self.service_paths.get(service_id)

    def _discover_service_files(self) -> list[Path]:
        if not self.config_root.exists():
            log_app_event(
                "service.config_root_missing",
                "Service config root does not exist",
                level=logging.WARNING,
                component="services.manager",
                operation="discover_service_files",
                status="failed",
                meta={"config_root": self.config_root.as_posix()},
            )
            return []

        return sorted(
            path
            for path in self.config_root.iterdir()
            if path.is_dir() and not path.is_symlink() and (path / "service.yml").is_file()
        )

    def _load_service_file(self, service_dir: Path) -> tuple[ServiceConfig, Path] | None:
        service_file = service_dir / "service.yml"

        try:
            raw_content = service_file.read_text(encoding="utf-8")
            payload = yaml.safe_load(raw_content)
        except OSError as exc:
            log_app_event(
                "service.config_read_failed",
                "Unable to read service configuration",
                level=logging.WARNING,
                component="services.manager",
                operation="load_service_file",
                status="failed",
                error_code="service.config_read_failed",
                error_detail=str(exc),
                meta={"service_file": service_file.as_posix()},
            )
            return None
        except yaml.YAMLError as exc:
            log_security_event(
                "service.config_invalid_yaml",
                "Invalid YAML in service definition",
                component="services.manager",
                operation="load_service_file",
                status="failed",
                error_code="service.invalid_yaml",
                error_detail=str(exc),
                meta={"service_file": service_file.as_posix()},
            )
            return None

        if payload is None:
            log_app_event(
                "service.config_empty",
                "Empty service configuration ignored",
                level=logging.WARNING,
                component="services.manager",
                operation="load_service_file",
                status="failed",
                meta={"service_file": service_file.as_posix()},
            )
            return None

        if not isinstance(payload, dict):
            log_security_event(
                "service.config_invalid_shape",
                "Service configuration must be a YAML mapping",
                component="services.manager",
                operation="load_service_file",
                status="failed",
                error_code="service.invalid_mapping",
                meta={"service_file": service_file.as_posix()},
            )
            return None

        try:
            return ServiceConfig.model_validate(payload), service_dir
        except ValidationError as exc:
            log_security_event(
                "service.config_validation_failed",
                "Service configuration failed schema validation",
                component="services.manager",
                operation="load_service_file",
                status="failed",
                error_code="service.validation_failed",
                error_detail=str(exc),
                meta={"service_file": service_file.as_posix()},
            )
            return None
