from __future__ import annotations

import argparse
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = PROJECT_ROOT / "config.yml"


class AppMetadataConfig(BaseModel):
    title: str = "Servicos Dashboard Backend"
    version: str = "0.1.0"


class CorsConfig(BaseModel):
    allow_origins: list[str] = Field(default_factory=lambda: ["*"])
    allow_credentials: bool = True
    allow_methods: list[str] = Field(default_factory=lambda: ["*"])
    allow_headers: list[str] = Field(default_factory=lambda: ["*"])


class ApiConfig(BaseModel):
    app_module: str = "app.main:app"
    host: str = "127.0.0.1"
    port: int = 8001
    cors: CorsConfig = Field(default_factory=CorsConfig)


class MpcConfig(BaseModel):
    name: str = "Servicos Dashboard MCP"
    instructions: str = (
        "Servidor MCP para gerenciar servicos Linux descritos por YAML em "
        "services_config/. As tools expostas reutilizam a logica interna da API HTTP."
    )
    version: str = "0.1.0"
    mask_error_details: bool = False


class ServicesConfig(BaseModel):
    config_root: str = "services_config"

    @property
    def config_root_path(self) -> Path:
        return _resolve_path(self.config_root)


class WorkspaceConfig(BaseModel):
    allowed_text_extensions: list[str] = Field(
        default_factory=lambda: [".md", ".py", ".sh", ".txt", ".yml", ".yaml"]
    )
    max_text_file_size_bytes: int = 1024 * 1024
    info_file_name: str = "info.md"
    allowed_service_id_characters: str = (
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
    )


class RuntimeConfig(BaseModel):
    directory: str = ".runtime"
    server_startup_wait_seconds: float = 1.0

    @property
    def directory_path(self) -> Path:
        return _resolve_path(self.directory)


class ExecutorConfig(BaseModel):
    default_timeout_seconds: float = 10.0


class LoggingConfig(BaseModel):
    level: str = "INFO"
    directory: str = ".runtime/logs"
    app_file: str = "app.jsonl"
    audit_file: str = "audit.jsonl"
    security_file: str = "security.jsonl"
    jobs_file: str = "jobs.jsonl"
    rotation_max_bytes: int = 3 * 1024 * 1024
    rotation_backup_count: int = 5
    command_preview_chars: int = 400

    @property
    def directory_path(self) -> Path:
        return _resolve_path(self.directory)


class ManageApiConfig(BaseModel):
    server_module: str = "app.api_server"
    default_local_host: str = "127.0.0.1"
    default_network_host: str = "0.0.0.0"
    default_port: int = 8001


class Settings(BaseModel):
    app: AppMetadataConfig = Field(default_factory=AppMetadataConfig)
    api: ApiConfig = Field(default_factory=ApiConfig)
    mcp: MpcConfig = Field(default_factory=MpcConfig)
    services: ServicesConfig = Field(default_factory=ServicesConfig)
    workspace: WorkspaceConfig = Field(default_factory=WorkspaceConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    executor: ExecutorConfig = Field(default_factory=ExecutorConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    manage_api: ManageApiConfig = Field(default_factory=ManageApiConfig)


def _resolve_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


def load_settings(config_file: Path = CONFIG_FILE) -> Settings:
    with config_file.open("r", encoding="utf-8") as file:
        raw_data = yaml.safe_load(file) or {}

    if not isinstance(raw_data, dict):
        raise ValueError("config.yml must contain a YAML mapping")

    return Settings.model_validate(raw_data)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def get_config_value(path: str) -> Any:
    settings = get_settings()
    current: Any = settings

    for part in path.split("."):
        if isinstance(current, BaseModel):
            if not hasattr(current, part):
                raise KeyError(path)
            current = getattr(current, part)
            continue

        if isinstance(current, dict):
            if part not in current:
                raise KeyError(path)
            current = current[part]
            continue

        raise KeyError(path)

    if isinstance(current, Path):
        return str(current)

    return current


def _print_value(value: Any) -> None:
    if isinstance(value, bool):
        print(str(value).lower())
        return

    if isinstance(value, (dict, list)):
        print(json.dumps(value, ensure_ascii=False))
        return

    print(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Le valores do config.yml do projeto.")
    parser.add_argument("command", choices=["get"])
    parser.add_argument("path", help="Caminho com pontos, ex.: api.port")
    args = parser.parse_args()

    if args.command == "get":
        value = get_config_value(args.path)
        _print_value(value)


if __name__ == "__main__":
    main()
