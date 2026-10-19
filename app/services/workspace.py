from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

import yaml
from pydantic import ValidationError

from app.config import get_settings
from app.logging_utils import log_audit_event, log_security_event
from app.models import CoreCommands, ServiceConfig

settings = get_settings()

ALLOWED_TEXT_EXTENSIONS = set(settings.workspace.allowed_text_extensions)
MAX_TEXT_FILE_SIZE = settings.workspace.max_text_file_size_bytes
INFO_FILE_NAME = settings.workspace.info_file_name
ALLOWED_SERVICE_ID_CHARACTERS = set(settings.workspace.allowed_service_id_characters)


def build_default_info_markdown(service_id: str, name: str, description: str, tags: list[str]) -> str:
    overview = description or "Add a short description for this service."
    tags_line = ", ".join(tags) if tags else "none"
    return (
        f"# {name}\n\n"
        "## Overview\n\n"
        f"- Service ID: `{service_id}`\n"
        f"- Tags: {tags_line}\n\n"
        f"{overview}\n\n"
        "## Notes\n\n"
        "- Add operational notes, usage guidance, links, and troubleshooting details here.\n"
        f"- This file follows the `{INFO_FILE_NAME}` convention and can be edited or deleted via the generic file APIs.\n"
    )


class ServiceWorkspaceError(Exception):
    def __init__(self, detail: str, status_code: int = 400) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@dataclass(slots=True)
class FileMutationResult:
    relative_path: str
    reload_required: bool


class ServiceWorkspaceManager:
    def __init__(self, config_root: str | Path) -> None:
        self.config_root = Path(config_root)

    async def list_service_folders(self, loaded_paths: set[Path]) -> list[dict[str, object]]:
        return await asyncio.to_thread(self._list_service_folders, loaded_paths)

    async def create_service_folder(
        self,
        service_id: str,
        name: str | None,
        description: str,
        tags: list[str],
    ) -> dict[str, str]:
        return await asyncio.to_thread(
            self._create_service_folder,
            service_id,
            name,
            description,
            tags,
        )

    async def delete_service_folder(self, service_id: str, confirm: bool) -> dict[str, str]:
        return await asyncio.to_thread(self._delete_service_folder, service_id, confirm)

    async def list_files(self, service_id: str) -> list[dict[str, object]]:
        return await asyncio.to_thread(self._list_files, service_id)

    async def read_file(self, service_id: str, relative_path: str) -> str:
        return await asyncio.to_thread(self._read_file, service_id, relative_path)

    async def create_file(self, service_id: str, relative_path: str, content: str) -> FileMutationResult:
        return await asyncio.to_thread(self._create_file, service_id, relative_path, content)

    async def update_file(self, service_id: str, relative_path: str, content: str) -> FileMutationResult:
        return await asyncio.to_thread(self._update_file, service_id, relative_path, content)

    async def delete_file(self, service_id: str, relative_path: str) -> FileMutationResult:
        return await asyncio.to_thread(self._delete_file, service_id, relative_path)

    def _list_service_folders(self, loaded_paths: set[Path]) -> list[dict[str, object]]:
        self.config_root.mkdir(parents=True, exist_ok=True)
        loaded_resolved = {path.resolve() for path in loaded_paths}
        folders: list[dict[str, object]] = []

        for service_dir in sorted(path for path in self.config_root.iterdir() if path.is_dir()):
            service_file = service_dir / "service.yml"
            folders.append(
                {
                    "folder_name": service_dir.name,
                    "service_id": self._extract_service_id(service_file),
                    "has_service_yml": service_file.is_file(),
                    "loaded": service_dir.resolve() in loaded_resolved,
                    "file_count": self._count_allowed_files(service_dir),
                }
            )

        log_audit_event(
            "workspace.folder_listed",
            "Service folders listed",
            component="workspace",
            operation="list_service_folders",
            status="success",
            meta={"folders_count": len(folders)},
        )
        return folders

    def _create_service_folder(
        self,
        service_id: str,
        name: str | None,
        description: str,
        tags: list[str],
    ) -> dict[str, str]:
        normalized_service_id = self._validate_service_id(service_id)
        service_dir = self.config_root / normalized_service_id

        if service_dir.exists():
            raise ServiceWorkspaceError("Service folder already exists", status_code=409)

        service_dir.mkdir(parents=True, exist_ok=False)

        service_config = ServiceConfig(
            id=normalized_service_id,
            name=name or normalized_service_id,
            description=description,
            tags=tags,
            core_commands=CoreCommands(
                status=f"systemctl is-active {normalized_service_id}",
                start=f"sudo systemctl start {normalized_service_id}",
                stop=f"sudo systemctl stop {normalized_service_id}",
                restart=f"sudo systemctl restart {normalized_service_id}",
            ),
            links=[],
            custom_scripts=[],
        )

        content = yaml.safe_dump(
            service_config.model_dump(mode="json"),
            allow_unicode=False,
            sort_keys=False,
            default_flow_style=False,
        )
        self._atomic_write(service_dir / "service.yml", content)
        self._atomic_write(
            service_dir / INFO_FILE_NAME,
            build_default_info_markdown(
                normalized_service_id,
                service_config.name,
                service_config.description,
                service_config.tags,
            ),
        )
        log_audit_event(
            "workspace.folder_created",
            "Service folder created",
            component="workspace",
            operation="create_service_folder",
            service_id=normalized_service_id,
            status="success",
            meta={"folder_path": self._relative_to_project(service_dir)},
        )

        return {
            "service_id": normalized_service_id,
            "folder_path": self._relative_to_project(service_dir),
            "info_file_path": self._relative_to_project(service_dir / INFO_FILE_NAME),
        }

    def _delete_service_folder(self, service_id: str, confirm: bool) -> dict[str, str]:
        if not confirm:
            self._raise_logged_error(
                "Deletion requires confirm=true",
                status_code=400,
                category="security",
                event="workspace.folder_delete_denied",
                operation="delete_service_folder",
                service_id=service_id,
                error_code="workspace.delete_not_confirmed",
            )

        service_dir = self._get_service_dir(service_id)
        shutil.rmtree(service_dir)
        log_audit_event(
            "workspace.folder_deleted",
            "Service folder deleted",
            component="workspace",
            operation="delete_service_folder",
            service_id=service_dir.name,
            status="success",
            meta={"folder_path": self._relative_to_project(service_dir)},
        )
        return {
            "service_id": service_dir.name,
            "folder_path": self._relative_to_project(service_dir),
        }

    def _list_files(self, service_id: str) -> list[dict[str, object]]:
        service_dir = self._get_service_dir(service_id)
        files: list[dict[str, object]] = []

        for file_path in sorted(path for path in service_dir.rglob("*") if path.is_file() and not path.is_symlink()):
            if file_path.suffix.lower() not in ALLOWED_TEXT_EXTENSIONS:
                continue

            relative_path = file_path.relative_to(service_dir).as_posix()
            stat = file_path.stat()
            files.append(
                {
                    "path": relative_path,
                    "name": file_path.name,
                    "extension": file_path.suffix.lower(),
                    "size": stat.st_size,
                }
            )

        log_audit_event(
            "workspace.file_listed",
            "Service files listed",
            component="workspace",
            operation="list_files",
            service_id=service_id,
            status="success",
            meta={"files_count": len(files)},
        )
        return files

    def _read_file(self, service_id: str, relative_path: str) -> str:
        file_path, _ = self._resolve_service_file(service_id, relative_path, require_exists=True)
        self._ensure_regular_text_file(file_path)
        self._ensure_size_limit(file_path)

        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            self._raise_logged_error(
                "Only UTF-8 text files are supported",
                status_code=400,
                category="security",
                event="workspace.file_read_denied",
                operation="read_file",
                service_id=service_id,
                path=relative_path,
                error_code="workspace.invalid_encoding",
            )
            raise AssertionError("unreachable") from exc

        log_audit_event(
            "workspace.file_read",
            "Service file read",
            component="workspace",
            operation="read_file",
            service_id=service_id,
            status="success",
            meta={"path": relative_path, "size_bytes": len(content.encode('utf-8'))},
        )
        return content

    def _create_file(self, service_id: str, relative_path: str, content: str) -> FileMutationResult:
        file_path, normalized_relative_path = self._resolve_service_file(
            service_id,
            relative_path,
            require_exists=False,
        )

        if file_path.exists():
            self._raise_logged_error(
                "File already exists",
                status_code=409,
                category="security",
                event="workspace.file_create_denied",
                operation="create_file",
                service_id=service_id,
                path=normalized_relative_path,
                error_code="workspace.file_exists",
            )

        file_path.parent.mkdir(parents=True, exist_ok=True)
        self._validate_file_content(service_id, normalized_relative_path, content)
        self._atomic_write(file_path, content)
        log_audit_event(
            "workspace.file_created",
            "Service file created",
            component="workspace",
            operation="create_file",
            service_id=service_id,
            status="success",
            meta={"path": normalized_relative_path, "reload_required": normalized_relative_path == "service.yml"},
        )
        return FileMutationResult(
            relative_path=normalized_relative_path,
            reload_required=normalized_relative_path == "service.yml",
        )

    def _update_file(self, service_id: str, relative_path: str, content: str) -> FileMutationResult:
        file_path, normalized_relative_path = self._resolve_service_file(
            service_id,
            relative_path,
            require_exists=True,
        )
        self._ensure_regular_text_file(file_path)
        self._validate_file_content(service_id, normalized_relative_path, content)
        self._atomic_write(file_path, content)
        log_audit_event(
            "workspace.file_updated",
            "Service file updated",
            component="workspace",
            operation="update_file",
            service_id=service_id,
            status="success",
            meta={"path": normalized_relative_path, "reload_required": normalized_relative_path == "service.yml"},
        )
        return FileMutationResult(
            relative_path=normalized_relative_path,
            reload_required=normalized_relative_path == "service.yml",
        )

    def _delete_file(self, service_id: str, relative_path: str) -> FileMutationResult:
        file_path, normalized_relative_path = self._resolve_service_file(
            service_id,
            relative_path,
            require_exists=True,
        )
        self._ensure_regular_text_file(file_path)
        file_path.unlink()
        log_audit_event(
            "workspace.file_deleted",
            "Service file deleted",
            component="workspace",
            operation="delete_file",
            service_id=service_id,
            status="success",
            meta={"path": normalized_relative_path, "reload_required": normalized_relative_path == "service.yml"},
        )
        return FileMutationResult(
            relative_path=normalized_relative_path,
            reload_required=normalized_relative_path == "service.yml",
        )

    def _get_service_dir(self, service_id: str) -> Path:
        normalized_service_id = self._validate_service_id(service_id)
        service_dir = self.config_root / normalized_service_id

        if service_dir.is_symlink():
            self._raise_logged_error(
                "Symlink service folders are not supported",
                status_code=400,
                category="security",
                event="workspace.service_dir_denied",
                operation="get_service_dir",
                service_id=normalized_service_id,
                error_code="workspace.symlink_service_dir",
                meta={"folder_path": service_dir.as_posix()},
            )

        if not service_dir.is_dir():
            self._raise_logged_error(
                "Service folder not found",
                status_code=404,
                category="app",
                event="workspace.service_dir_missing",
                operation="get_service_dir",
                service_id=normalized_service_id,
                error_code="workspace.service_dir_missing",
                meta={"folder_path": service_dir.as_posix()},
            )

        return service_dir

    def _resolve_service_file(
        self,
        service_id: str,
        relative_path: str,
        require_exists: bool,
    ) -> tuple[Path, str]:
        service_dir = self._get_service_dir(service_id).resolve()
        normalized_relative_path = self._validate_relative_path(relative_path)
        target_path = service_dir.joinpath(*PurePosixPath(normalized_relative_path).parts)

        resolved_target = target_path.resolve(strict=False)
        if service_dir not in resolved_target.parents and resolved_target != service_dir:
            self._raise_logged_error(
                "Invalid file path",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="resolve_service_file",
                service_id=service_id,
                path=normalized_relative_path,
                error_code="workspace.invalid_path",
                meta={"resolved_path": resolved_target.as_posix()},
            )

        if target_path.exists() and target_path.is_symlink():
            self._raise_logged_error(
                "Symlink files are not supported",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="resolve_service_file",
                service_id=service_id,
                path=normalized_relative_path,
                error_code="workspace.symlink_file",
            )

        if require_exists and not target_path.is_file():
            self._raise_logged_error(
                "File not found",
                status_code=404,
                category="app",
                event="workspace.file_missing",
                operation="resolve_service_file",
                service_id=service_id,
                path=normalized_relative_path,
                error_code="workspace.file_missing",
            )

        if target_path.suffix.lower() not in ALLOWED_TEXT_EXTENSIONS:
            self._raise_logged_error(
                "File extension is not allowed",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="resolve_service_file",
                service_id=service_id,
                path=normalized_relative_path,
                error_code="workspace.extension_denied",
            )

        return target_path, normalized_relative_path

    def _validate_file_content(self, service_id: str, relative_path: str, content: str) -> None:
        if len(content.encode("utf-8")) > MAX_TEXT_FILE_SIZE:
            self._raise_logged_error(
                "File exceeds maximum allowed size",
                status_code=400,
                category="security",
                event="workspace.file_size_denied",
                operation="validate_file_content",
                service_id=service_id,
                path=relative_path,
                error_code="workspace.file_too_large",
            )

        if relative_path == "service.yml":
            self._validate_service_yaml(service_id, content)

    def _validate_service_yaml(self, service_id: str, content: str) -> None:
        try:
            payload = yaml.safe_load(content)
        except yaml.YAMLError as exc:
            self._raise_logged_error(
                f"Invalid YAML content: {exc}",
                status_code=400,
                category="security",
                event="workspace.service_yaml_invalid",
                operation="validate_service_yaml",
                service_id=service_id,
                path="service.yml",
                error_code="workspace.invalid_yaml",
            )

        if not isinstance(payload, dict):
            self._raise_logged_error(
                "service.yml must contain a YAML mapping",
                status_code=400,
                category="security",
                event="workspace.service_yaml_invalid",
                operation="validate_service_yaml",
                service_id=service_id,
                path="service.yml",
                error_code="workspace.invalid_service_mapping",
            )

        try:
            service_config = ServiceConfig.model_validate(payload)
        except ValidationError as exc:
            self._raise_logged_error(
                f"Invalid service.yml: {exc}",
                status_code=400,
                category="security",
                event="workspace.service_yaml_invalid",
                operation="validate_service_yaml",
                service_id=service_id,
                path="service.yml",
                error_code="workspace.invalid_service_schema",
            )

        if service_config.id != service_id:
            self._raise_logged_error(
                "service.yml id must match the service folder name",
                status_code=400,
                category="security",
                event="workspace.service_yaml_invalid",
                operation="validate_service_yaml",
                service_id=service_id,
                path="service.yml",
                error_code="workspace.service_id_mismatch",
            )

    def _ensure_regular_text_file(self, file_path: Path) -> None:
        if not file_path.is_file():
            self._raise_logged_error(
                "File not found",
                status_code=404,
                category="app",
                event="workspace.file_missing",
                operation="ensure_regular_text_file",
                error_code="workspace.file_missing",
                meta={"path": file_path.as_posix()},
            )

        if file_path.is_symlink():
            self._raise_logged_error(
                "Symlink files are not supported",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="ensure_regular_text_file",
                error_code="workspace.symlink_file",
                meta={"path": file_path.as_posix()},
            )

        if file_path.suffix.lower() not in ALLOWED_TEXT_EXTENSIONS:
            self._raise_logged_error(
                "File extension is not allowed",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="ensure_regular_text_file",
                error_code="workspace.extension_denied",
                meta={"path": file_path.as_posix()},
            )

    def _ensure_size_limit(self, file_path: Path) -> None:
        if file_path.stat().st_size > MAX_TEXT_FILE_SIZE:
            self._raise_logged_error(
                "File exceeds maximum allowed size",
                status_code=400,
                category="security",
                event="workspace.file_size_denied",
                operation="ensure_size_limit",
                error_code="workspace.file_too_large",
                meta={"path": file_path.as_posix()},
            )

    def _validate_service_id(self, service_id: str) -> str:
        normalized = service_id.strip()
        if not normalized:
            self._raise_logged_error(
                "Service id cannot be empty",
                status_code=400,
                category="security",
                event="workspace.service_id_denied",
                operation="validate_service_id",
                error_code="workspace.empty_service_id",
            )

        if any(character not in ALLOWED_SERVICE_ID_CHARACTERS for character in normalized):
            self._raise_logged_error(
                "Service id contains invalid characters",
                status_code=400,
                category="security",
                event="workspace.service_id_denied",
                operation="validate_service_id",
                service_id=normalized,
                error_code="workspace.invalid_service_id",
            )

        return normalized

    def _validate_relative_path(self, relative_path: str) -> str:
        normalized = relative_path.strip().replace("\\", "/")
        if not normalized:
            self._raise_logged_error(
                "File path cannot be empty",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="validate_relative_path",
                error_code="workspace.empty_path",
            )

        pure_path = PurePosixPath(normalized)
        if pure_path.is_absolute():
            self._raise_logged_error(
                "Absolute paths are not allowed",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="validate_relative_path",
                path=normalized,
                error_code="workspace.absolute_path_denied",
            )

        if any(part in {"", ".", ".."} for part in pure_path.parts):
            self._raise_logged_error(
                "Invalid file path",
                status_code=400,
                category="security",
                event="workspace.path_denied",
                operation="validate_relative_path",
                path=normalized,
                error_code="workspace.invalid_path",
            )

        return pure_path.as_posix()

    def _count_allowed_files(self, service_dir: Path) -> int:
        count = 0
        for file_path in service_dir.rglob("*"):
            if file_path.is_file() and not file_path.is_symlink() and file_path.suffix.lower() in ALLOWED_TEXT_EXTENSIONS:
                count += 1
        return count

    def _extract_service_id(self, service_file: Path) -> str | None:
        if not service_file.is_file():
            return None

        try:
            payload = yaml.safe_load(service_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            return None

        if isinstance(payload, dict):
            service_id = payload.get("id")
            if isinstance(service_id, str) and service_id.strip():
                return service_id.strip()

        return None

    def _atomic_write(self, file_path: Path, content: str) -> None:
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=file_path.parent,
            delete=False,
        ) as temporary_file:
            temporary_file.write(content)
            temporary_path = Path(temporary_file.name)

        temporary_path.replace(file_path)

    def _relative_to_project(self, path: Path) -> str:
        project_root = self.config_root.parent
        return path.relative_to(project_root).as_posix()

    def _raise_logged_error(
        self,
        detail: str,
        status_code: int,
        *,
        category: str,
        event: str,
        operation: str,
        service_id: str | None = None,
        path: str | None = None,
        error_code: str | None = None,
        meta: dict[str, object] | None = None,
    ) -> None:
        log_fields = {
            "component": "workspace",
            "operation": operation,
            "service_id": service_id,
            "path": path,
            "status": "denied" if category == "security" else "failed",
            "error_code": error_code,
            "error_detail": detail,
            "meta": meta,
        }
        if category == "security":
            log_security_event(event, detail, level=logging.WARNING, **log_fields)
        else:
            log_audit_event(event, detail, level=logging.WARNING, **log_fields)
        raise ServiceWorkspaceError(detail, status_code=status_code)
