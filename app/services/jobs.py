from __future__ import annotations

import time

from app.logging_utils import bind_log_context, log_job_event
from app.services.executor import run_shell_command

jobs_db: dict[str, dict[str, object]] = {}
TERMINAL_JOB_STATUSES = {"completed", "failed"}


def create_job(
    job_id: str,
    service_id: str,
    script_id: str,
    request_id: str | None = None,
) -> dict[str, object]:
    job = {
        "job_id": job_id,
        "service_id": service_id,
        "script_id": script_id,
        "status": "running",
        "exit_code": None,
        "stdout": "",
        "stderr": "",
        "_request_id": request_id,
        "_started_at": time.perf_counter(),
    }
    jobs_db[job_id] = job
    log_job_event(
        "job.created",
        "Background job created",
        component="jobs",
        operation="create_job",
        request_id=request_id,
        job_id=job_id,
        service_id=service_id,
        script_id=script_id,
        status="started",
    )
    return job


def get_job(job_id: str) -> dict[str, object] | None:
    return jobs_db.get(job_id)


def public_job_view(job: dict[str, object]) -> dict[str, object]:
    return {
        "job_id": job["job_id"],
        "service_id": job["service_id"],
        "script_id": job["script_id"],
        "status": job["status"],
        "exit_code": job["exit_code"],
        "stdout": job["stdout"],
        "stderr": job["stderr"],
    }


def get_job_for_status_read(job_id: str) -> dict[str, object] | None:
    job = jobs_db.get(job_id)
    if job is None:
        return None

    if job.get("status") in TERMINAL_JOB_STATUSES:
        removed_job = jobs_db.pop(job_id, None)
        if removed_job is not None:
            log_job_event(
                "job.consumed",
                "Terminal job removed after status read",
                component="jobs",
                operation="get_job_for_status_read",
                request_id=str(removed_job.get("_request_id") or ""),
                job_id=str(removed_job["job_id"]),
                service_id=str(removed_job["service_id"]),
                script_id=str(removed_job["script_id"]),
                status=str(removed_job["status"]),
            )
        return removed_job

    return job


def update_job(job_id: str, **fields: object) -> dict[str, object] | None:
    job = jobs_db.get(job_id)
    if job is None:
        return None

    job.update(fields)
    return job


async def run_job_command(
    job_id: str,
    command: str,
    timeout_seconds: float,
    cwd: str | None = None,
    current_context: dict[str, object] | None = None,
) -> None:
    job = jobs_db.get(job_id)
    request_id = current_context.get("request_id") if current_context else job.get("_request_id") if job else None
    service_id = str(job["service_id"]) if job is not None else None
    script_id = str(job["script_id"]) if job is not None else None

    context_values = dict(current_context or {})
    context_values.update(
        {
            "request_id": request_id,
            "job_id": job_id,
            "service_id": service_id,
            "script_id": script_id,
            "component": "jobs",
            "operation": "run_job_command",
        }
    )

    with bind_log_context(**context_values):
        try:
            log_job_event(
                "job.command.started",
                "Background job command execution started",
                component="jobs",
                operation="run_job_command",
                job_id=job_id,
                service_id=service_id,
                script_id=script_id,
                status="started",
                meta={"cwd": cwd, "timeout_seconds": timeout_seconds},
            )
            result = await run_shell_command(
                command,
                timeout_seconds=timeout_seconds,
                cwd=cwd,
            )
            duration_ms = None
            if job is not None and isinstance(job.get("_started_at"), float):
                duration_ms = round((time.perf_counter() - float(job["_started_at"])) * 1000, 3)

            update_job(
                job_id,
                status="completed" if result["exit_code"] == 0 else "failed",
                exit_code=result["exit_code"],
                stdout=result["stdout"],
                stderr=result["stderr"],
            )
            log_job_event(
                "job.completed",
                "Background job finished",
                level=20 if result["exit_code"] == 0 else 30,
                component="jobs",
                operation="run_job_command",
                job_id=job_id,
                service_id=service_id,
                script_id=script_id,
                status="success" if result["exit_code"] == 0 else "failed",
                duration_ms=duration_ms,
                meta={"cwd": cwd, "exit_code": result["exit_code"], "timeout_seconds": timeout_seconds},
            )
        except Exception as exc:
            update_job(
                job_id,
                status="failed",
                exit_code=-1,
                stdout="",
                stderr=str(exc),
            )
            log_job_event(
                "job.failed",
                "Unexpected error while running background job",
                level=40,
                component="jobs",
                operation="run_job_command",
                job_id=job_id,
                service_id=service_id,
                script_id=script_id,
                status="failed",
                error_code="job.unexpected_error",
                error_detail=str(exc),
            )
