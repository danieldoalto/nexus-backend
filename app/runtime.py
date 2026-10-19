from __future__ import annotations

import asyncio
import shlex
import sys
import time
from pathlib import Path

from app.config import get_settings
from app.logging_utils import get_log_context, log_app_event
from app.services.jobs import run_job_command
from app.services.manager import ServiceManager
from app.services.workspace import INFO_FILE_NAME, ServiceWorkspaceManager

settings = get_settings()

service_manager = ServiceManager(settings.services.config_root_path)
workspace_manager = ServiceWorkspaceManager(service_manager.config_root)

_services_load_lock = asyncio.Lock()
_services_loaded_once = False
_background_job_tasks: set[asyncio.Task[None]] = set()


def _handle_background_job_task_done(task: asyncio.Task[None]) -> None:
    _background_job_tasks.discard(task)
    if task.cancelled():
        log_app_event(
            "job.task.cancelled",
            "Background job task cancelled",
            level=30,
            component="runtime",
            operation="schedule_job_task",
            status="cancelled",
        )
        return

    try:
        task.result()
    except Exception as exc:
        log_app_event(
            "job.task.failed",
            "Background job task failed unexpectedly",
            level=40,
            component="runtime",
            operation="schedule_job_task",
            status="failed",
            error_code="job.task_failed",
            error_detail=str(exc),
        )


async def ensure_services_loaded() -> dict[str, object]:
    global _services_loaded_once

    async with _services_load_lock:
        if not _services_loaded_once:
            started_at = time.perf_counter()
            await service_manager.load_services()
            _services_loaded_once = True
            log_app_event(
                "service.load.initialized",
                "Initial service cache loaded",
                component="runtime",
                operation="ensure_services_loaded",
                status="success",
                duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
                meta={"services_count": len(service_manager.services_db)},
            )

        return service_manager.services_db


async def reload_services() -> dict[str, object]:
    global _services_loaded_once

    async with _services_load_lock:
        started_at = time.perf_counter()
        loaded_services = await service_manager.load_services()
        _services_loaded_once = True
        log_app_event(
            "service.reload.completed",
            "Services reloaded",
            component="runtime",
            operation="reload_services",
            status="success",
            duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
            meta={"services_count": len(loaded_services), "service_ids": sorted(loaded_services.keys())},
        )
        return loaded_services


def build_script_command(script_type: str, script_path: str) -> str:
    quoted_path = shlex.quote(script_path)

    if script_type == "bash":
        return f"bash {quoted_path}"

    if script_type == "python":
        python_executable = shlex.quote(sys.executable)
        return f"{python_executable} {quoted_path}"

    raise ValueError(f"Unsupported script type: {script_type}")


def loaded_service_paths() -> set[Path]:
    return set(service_manager.service_paths.values())


def resolve_service_script_path(service_id: str, relative_script_path: str) -> Path:
    service_path = service_manager.get_service_path(service_id)
    if service_path is None:
        raise ValueError("Service path not available")

    resolved_service_path = service_path.resolve()
    resolved_script_path = (service_path / relative_script_path).resolve()
    if resolved_service_path not in resolved_script_path.parents:
        raise ValueError("Invalid script path")

    return resolved_script_path


def get_service_info_metadata(service_id: str) -> tuple[str, bool]:
    service_path = service_manager.get_service_path(service_id)
    if service_path is None:
        return INFO_FILE_NAME, False

    info_path = service_path / INFO_FILE_NAME
    info_exists = info_path.is_file() and not info_path.is_symlink()
    return INFO_FILE_NAME, info_exists


def schedule_job_task(
    job_id: str,
    command: str,
    timeout_seconds: float,
    cwd: str | None = None,
    current_context: dict[str, object] | None = None,
) -> None:
    if current_context is None:
        current_context = get_log_context()
    log_app_event(
        "job.task.dispatching",
        "Dispatching background job task",
        component="runtime",
        operation="schedule_job_task",
        job_id=job_id,
        status="started",
        meta={"cwd": cwd, "timeout_seconds": timeout_seconds},
    )
    try:
        task = asyncio.create_task(
            run_job_command(
                job_id,
                command,
                timeout_seconds,
                cwd,
                current_context=current_context,
            )
        )
    except Exception as exc:
        log_app_event(
            "job.task.dispatch_failed",
            "Failed to dispatch background job task",
            level=40,
            component="runtime",
            operation="schedule_job_task",
            job_id=job_id,
            status="failed",
            error_code="job.dispatch_failed",
            error_detail=str(exc),
            meta={"cwd": cwd, "timeout_seconds": timeout_seconds},
        )
        raise

    _background_job_tasks.add(task)
    task.add_done_callback(_handle_background_job_task_done)
    log_app_event(
        "job.task.scheduled",
        "Background job task scheduled",
        component="runtime",
        operation="schedule_job_task",
        job_id=job_id,
        status="started",
        meta={"cwd": cwd, "timeout_seconds": timeout_seconds},
    )


async def reload_services_if_needed(reload_required: bool) -> bool:
    if not reload_required:
        return False

    await reload_services()
    return True
