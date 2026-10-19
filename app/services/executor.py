from __future__ import annotations

import asyncio

from app.config import get_settings
from app.logging_utils import log_app_event, truncate_for_log


async def run_shell_command(
    command: str,
    timeout_seconds: float | None = None,
    cwd: str | None = None,
) -> dict[str, str | int]:
    if timeout_seconds is None:
        timeout_seconds = get_settings().executor.default_timeout_seconds

    log_app_event(
        "command.started",
        "Shell command execution started",
        component="executor",
        operation="run_shell_command",
        status="started",
        meta={
            "command": truncate_for_log(command),
            "cwd": cwd,
            "timeout_seconds": timeout_seconds,
        },
    )

    process = await asyncio.create_subprocess_shell(
        command,
        cwd=cwd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=timeout_seconds,
        )
    except asyncio.TimeoutError:
        process.kill()
        await process.communicate()
        log_app_event(
            "command.timeout",
            "Shell command timed out",
            level=30,
            component="executor",
            operation="run_shell_command",
            status="timeout",
            meta={
                "command": truncate_for_log(command),
                "cwd": cwd,
                "timeout_seconds": timeout_seconds,
            },
        )
        return {
            "stdout": "",
            "stderr": f"Command timed out after {timeout_seconds} seconds",
            "exit_code": 124,
        }

    result = {
        "stdout": stdout.decode().strip(),
        "stderr": stderr.decode().strip(),
        "exit_code": process.returncode or 0,
    }
    log_app_event(
        "command.completed",
        "Shell command finished",
        level=20 if result["exit_code"] == 0 else 30,
        component="executor",
        operation="run_shell_command",
        status="success" if result["exit_code"] == 0 else "failed",
        meta={
            "command": truncate_for_log(command),
            "cwd": cwd,
            "timeout_seconds": timeout_seconds,
            "exit_code": result["exit_code"],
            "stdout_preview": truncate_for_log(str(result["stdout"])),
            "stderr_preview": truncate_for_log(str(result["stderr"])),
        },
    )
    return result
