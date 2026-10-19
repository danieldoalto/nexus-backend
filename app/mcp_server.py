from __future__ import annotations

from contextlib import contextmanager
from typing import Literal
from uuid import uuid4

from fastmcp import FastMCP

from app.config import get_settings
from app.logging_utils import bind_log_context, generate_request_id, log_app_event, setup_logging
from app.models import (
    CommandExecutionResponse,
    JobAcceptedResponse,
    JobStatusResponse,
    ServiceDetailResponse,
    ServiceFileContentResponse,
    ServiceFileEntryResponse,
    ServiceFileListResponse,
    ServiceFileOperationResponse,
    ServiceFolderCreateResponse,
    ServiceFolderDeleteResponse,
    ServiceFolderSummaryResponse,
    ServicesReloadResponse,
    ServiceSummaryResponse,
)
from app.runtime import (
    build_script_command,
    ensure_services_loaded,
    get_service_info_metadata,
    loaded_service_paths,
    reload_services as runtime_reload_services,
    reload_services_if_needed,
    resolve_service_script_path,
    schedule_job_task,
    service_manager,
    workspace_manager,
)
from app.services.executor import run_shell_command
from app.services.jobs import create_job, get_job_for_status_read, public_job_view
from app.services.workspace import ServiceWorkspaceError

settings = get_settings()
setup_logging()

mcp = FastMCP(
    settings.mcp.name,
    instructions=settings.mcp.instructions,
    version=settings.mcp.version,
    mask_error_details=settings.mcp.mask_error_details,
)


def _raise_workspace_value_error(exc: ServiceWorkspaceError) -> None:
    raise ValueError(exc.detail) from exc


@contextmanager
def _tool_logging_context(tool_name: str, **fields: object):
    request_id = generate_request_id("mcp")
    with bind_log_context(
        request_id=request_id,
        transport="mcp",
        component="mcp",
        operation=tool_name,
        **fields,
    ):
        yield request_id


async def _get_service_or_raise(service_id: str):
    await ensure_services_loaded()
    service = service_manager.get_service(service_id)
    if service is None:
        raise ValueError("Service not found")
    return service


@mcp.tool(description="Lista os servicos carregados em memoria.")
async def list_services() -> list[ServiceSummaryResponse]:
    with _tool_logging_context("list_services") as request_id:
        await ensure_services_loaded()
        services = [
            ServiceSummaryResponse(
                id=service.id,
                name=service.name,
                description=service.description,
                tags=service.tags,
                links=service.links,
            )
            for service in service_manager.list_services()
        ]
        log_app_event(
            "mcp.list_services.completed",
            "Services listed via MCP",
            component="mcp",
            operation="list_services",
            request_id=request_id,
            status="success",
            meta={"services_count": len(services)},
        )
        return services


@mcp.tool(description="Recarrega os services_config e atualiza o cache em memoria.")
async def reload_services() -> ServicesReloadResponse:
    with _tool_logging_context("reload_services") as request_id:
        loaded_services = await runtime_reload_services()
        log_app_event(
            "mcp.reload_services.completed",
            "Services reloaded via MCP",
            component="mcp",
            operation="reload_services",
            request_id=request_id,
            status="success",
            meta={"services_count": len(loaded_services)},
        )
        return ServicesReloadResponse(
            message="Services reloaded successfully",
            services_count=len(loaded_services),
            service_ids=sorted(loaded_services.keys()),
        )


@mcp.tool(description="Obtem os detalhes de um servico, consulta o status ao vivo e informa a convencao de `info.md`.")
async def get_service(service_id: str) -> ServiceDetailResponse:
    with _tool_logging_context("get_service", service_id=service_id) as request_id:
        service = await _get_service_or_raise(service_id)
        command_result = await run_shell_command(service.core_commands.status)
        info_file_path, info_file_exists = get_service_info_metadata(service_id)
        log_app_event(
            "mcp.get_service.completed",
            "Service detail read via MCP",
            component="mcp",
            operation="get_service",
            request_id=request_id,
            service_id=service_id,
            status="success",
            meta={"status_exit_code": command_result["exit_code"]},
        )
        return ServiceDetailResponse(
            **service.model_dump(),
            info_file_path=info_file_path,
            info_file_exists=info_file_exists,
            status="running" if command_result["exit_code"] == 0 else "stopped",
            status_stdout=str(command_result["stdout"]),
            status_stderr=str(command_result["stderr"]),
            status_exit_code=int(command_result["exit_code"]),
        )


@mcp.tool(description="Executa start, stop ou restart em um servico.")
async def run_service_action(
    service_id: str,
    action: Literal["start", "stop", "restart"],
) -> CommandExecutionResponse:
    with _tool_logging_context("run_service_action", service_id=service_id) as request_id:
        service = await _get_service_or_raise(service_id)
        command = getattr(service.core_commands, action, None)
        if not command:
            raise ValueError("Action not configured for service")

        command_result = await run_shell_command(command)
        log_app_event(
            "mcp.run_service_action.completed",
            "Service action executed via MCP",
            component="mcp",
            operation="run_service_action",
            request_id=request_id,
            service_id=service_id,
            status="success" if command_result["exit_code"] == 0 else "failed",
            meta={"action": action, "exit_code": command_result["exit_code"]},
        )
        return CommandExecutionResponse(
            success=command_result["exit_code"] == 0,
            stdout=str(command_result["stdout"]),
            stderr=str(command_result["stderr"]),
            exit_code=int(command_result["exit_code"]),
        )


@mcp.tool(description="Dispara um script customizado em background e retorna um job_id.")
async def run_service_script(service_id: str, script_id: str) -> JobAcceptedResponse:
    with _tool_logging_context("run_service_script", service_id=service_id, script_id=script_id) as request_id:
        service = await _get_service_or_raise(service_id)
        script = next((item for item in service.custom_scripts if item.id == script_id), None)
        if script is None:
            raise ValueError("Script not found")

        try:
            script_path = resolve_service_script_path(service_id, script.file)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

        if not script_path.is_file():
            raise ValueError("Script file not found")

        job_id = str(uuid4())
        command = build_script_command(script.type, str(script_path))
        create_job(job_id, service_id, script_id, request_id=request_id)
        schedule_job_task(job_id, command, float(script.timeout), str(script_path.parent))
        log_app_event(
            "mcp.run_service_script.accepted",
            "Service script accepted via MCP",
            component="mcp",
            operation="run_service_script",
            request_id=request_id,
            job_id=job_id,
            service_id=service_id,
            script_id=script_id,
            status="started",
            meta={"timeout_seconds": float(script.timeout)},
        )
        return JobAcceptedResponse(job_id=job_id)


@mcp.tool(description="Consulta o status atual de um job de script. Jobs terminais sao consumidos pela leitura.")
async def get_job_status(job_id: str) -> JobStatusResponse:
    with _tool_logging_context("get_job_status", job_id=job_id) as request_id:
        job = get_job_for_status_read(job_id)
        if job is None:
            raise ValueError("Job not found")
        log_app_event(
            "mcp.get_job_status.completed",
            "Job status read via MCP",
            component="mcp",
            operation="get_job_status",
            request_id=request_id,
            job_id=job_id,
            service_id=str(job["service_id"]),
            script_id=str(job["script_id"]),
            status=str(job["status"]),
        )
        return JobStatusResponse.model_validate(public_job_view(job))


@mcp.tool(description="Lista as pastas encontradas em services_config/.")
async def list_service_folders() -> list[ServiceFolderSummaryResponse]:
    with _tool_logging_context("list_service_folders") as request_id:
        await ensure_services_loaded()
        folders = await workspace_manager.list_service_folders(loaded_service_paths())
        log_app_event(
            "mcp.list_service_folders.completed",
            "Service folders listed via MCP",
            component="mcp",
            operation="list_service_folders",
            request_id=request_id,
            status="success",
            meta={"folders_count": len(folders)},
        )
        return [ServiceFolderSummaryResponse.model_validate(folder) for folder in folders]


@mcp.tool(description="Cria uma nova pasta de servico, gera um service.yml valido e inicializa o arquivo convencional info.md.")
async def create_service_folder(
    service_id: str,
    name: str | None = None,
    description: str = "",
    tags: list[str] | None = None,
) -> ServiceFolderCreateResponse:
    with _tool_logging_context("create_service_folder", service_id=service_id) as request_id:
        try:
            created_service = await workspace_manager.create_service_folder(
                service_id=service_id,
                name=name,
                description=description,
                tags=tags or [],
            )
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        await runtime_reload_services()
        log_app_event(
            "mcp.create_service_folder.completed",
            "Service folder created via MCP",
            component="mcp",
            operation="create_service_folder",
            request_id=request_id,
            service_id=service_id,
            status="success",
        )
        return ServiceFolderCreateResponse(
            message="Service folder created successfully",
            service_id=created_service["service_id"],
            folder_path=created_service["folder_path"],
            info_file_path=created_service["info_file_path"],
            reloaded=True,
        )


@mcp.tool(description="Apaga a pasta de um servico. Exige confirm=true.")
async def delete_service_folder(
    service_id: str,
    confirm: bool,
) -> ServiceFolderDeleteResponse:
    with _tool_logging_context("delete_service_folder", service_id=service_id) as request_id:
        try:
            deleted_service = await workspace_manager.delete_service_folder(service_id, confirm)
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        await runtime_reload_services()
        log_app_event(
            "mcp.delete_service_folder.completed",
            "Service folder deleted via MCP",
            component="mcp",
            operation="delete_service_folder",
            request_id=request_id,
            service_id=service_id,
            status="success",
        )
        return ServiceFolderDeleteResponse(
            message="Service folder deleted successfully",
            service_id=deleted_service["service_id"],
            folder_path=deleted_service["folder_path"],
            reloaded=True,
        )


@mcp.tool(description="Lista os arquivos de texto permitidos dentro de uma pasta de servico.")
async def list_service_files(service_id: str) -> ServiceFileListResponse:
    with _tool_logging_context("list_service_files", service_id=service_id) as request_id:
        await ensure_services_loaded()
        try:
            files = await workspace_manager.list_files(service_id)
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        log_app_event(
            "mcp.list_service_files.completed",
            "Service files listed via MCP",
            component="mcp",
            operation="list_service_files",
            request_id=request_id,
            service_id=service_id,
            status="success",
            meta={"files_count": len(files)},
        )
        return ServiceFileListResponse(
            service_id=service_id,
            files=[ServiceFileEntryResponse.model_validate(file) for file in files],
        )


@mcp.tool(description="Le o conteudo UTF-8 de um arquivo dentro da pasta do servico.")
async def read_service_file(service_id: str, path: str) -> ServiceFileContentResponse:
    with _tool_logging_context("read_service_file", service_id=service_id, path=path) as request_id:
        await ensure_services_loaded()
        try:
            content = await workspace_manager.read_file(service_id, path)
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        log_app_event(
            "mcp.read_service_file.completed",
            "Service file read via MCP",
            component="mcp",
            operation="read_service_file",
            request_id=request_id,
            service_id=service_id,
            status="success",
            meta={"path": path},
        )
        return ServiceFileContentResponse(service_id=service_id, path=path, content=content)


@mcp.tool(description="Cria um novo arquivo de texto dentro da pasta do servico.")
async def create_service_file(
    service_id: str,
    path: str,
    content: str,
) -> ServiceFileOperationResponse:
    with _tool_logging_context("create_service_file", service_id=service_id, path=path) as request_id:
        await ensure_services_loaded()
        try:
            mutation = await workspace_manager.create_file(service_id, path, content)
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        reloaded = await reload_services_if_needed(mutation.reload_required)
        log_app_event(
            "mcp.create_service_file.completed",
            "Service file created via MCP",
            component="mcp",
            operation="create_service_file",
            request_id=request_id,
            service_id=service_id,
            status="success",
            meta={"path": mutation.relative_path, "reloaded": reloaded},
        )
        return ServiceFileOperationResponse(
            message="File created successfully",
            service_id=service_id,
            path=mutation.relative_path,
            reloaded=reloaded,
        )


@mcp.tool(description="Sobrescreve totalmente um arquivo de texto do servico.")
async def update_service_file(
    service_id: str,
    path: str,
    content: str,
) -> ServiceFileOperationResponse:
    with _tool_logging_context("update_service_file", service_id=service_id, path=path) as request_id:
        await ensure_services_loaded()
        try:
            mutation = await workspace_manager.update_file(service_id, path, content)
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        reloaded = await reload_services_if_needed(mutation.reload_required)
        log_app_event(
            "mcp.update_service_file.completed",
            "Service file updated via MCP",
            component="mcp",
            operation="update_service_file",
            request_id=request_id,
            service_id=service_id,
            status="success",
            meta={"path": mutation.relative_path, "reloaded": reloaded},
        )
        return ServiceFileOperationResponse(
            message="File updated successfully",
            service_id=service_id,
            path=mutation.relative_path,
            reloaded=reloaded,
        )


@mcp.tool(description="Apaga um arquivo de texto permitido do servico.")
async def delete_service_file(service_id: str, path: str) -> ServiceFileOperationResponse:
    with _tool_logging_context("delete_service_file", service_id=service_id, path=path) as request_id:
        await ensure_services_loaded()
        try:
            mutation = await workspace_manager.delete_file(service_id, path)
        except ServiceWorkspaceError as exc:
            _raise_workspace_value_error(exc)

        reloaded = await reload_services_if_needed(mutation.reload_required)
        log_app_event(
            "mcp.delete_service_file.completed",
            "Service file deleted via MCP",
            component="mcp",
            operation="delete_service_file",
            request_id=request_id,
            service_id=service_id,
            status="success",
            meta={"path": mutation.relative_path, "reloaded": reloaded},
        )
        return ServiceFileOperationResponse(
            message="File deleted successfully",
            service_id=service_id,
            path=mutation.relative_path,
            reloaded=reloaded,
        )


def main() -> None:
    log_app_event(
        "mcp.start",
        "MCP server starting",
        component="mcp",
        operation="main",
        status="started",
    )
    mcp.run()


if __name__ == "__main__":
    main()
