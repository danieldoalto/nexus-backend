from __future__ import annotations

import time
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.logging_utils import bind_log_context, generate_request_id, log_app_event, setup_logging
from app.models import (
    CommandExecutionResponse,
    ErrorResponse,
    JobAcceptedResponse,
    JobStatusResponse,
    ServiceFileContentResponse,
    ServiceFileEntryResponse,
    ServiceFileListResponse,
    ServiceFileOperationResponse,
    ServiceFileWriteRequest,
    ServiceActionRequest,
    ServiceDetailResponse,
    ServiceFolderCreateRequest,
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

ALLOWED_ACTIONS = {"start", "stop", "restart"}
SERVICE_TAG = "Services"
SCRIPT_TAG = "Scripts"
JOB_TAG = "Jobs"
CONTENT_TAG = "Content"
SERVICE_NOT_FOUND_RESPONSE = {
    404: {
        "model": ErrorResponse,
        "description": "Service not found",
        "content": {
            "application/json": {
                "examples": {
                    "serviceNotFound": {
                        "summary": "Servico inexistente",
                        "value": {"detail": "Service not found"},
                    }
                }
            }
        },
    }
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    log_app_event(
        "app.start",
        "HTTP application starting",
        component="api",
        operation="lifespan",
        status="started",
    )
    await ensure_services_loaded()
    app.state.service_manager = service_manager
    app.state.workspace_manager = workspace_manager
    try:
        yield
    finally:
        log_app_event(
            "app.shutdown",
            "HTTP application shutting down",
            component="api",
            operation="lifespan",
            status="success",
        )


app = FastAPI(
    title=settings.app.title,
    version=settings.app.version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api.cors.allow_origins,
    allow_credentials=settings.api.cors.allow_credentials,
    allow_methods=settings.api.cors.allow_methods,
    allow_headers=settings.api.cors.allow_headers,
)


@app.middleware("http")
async def add_request_logging(request: Request, call_next) -> Response:
    request_id = generate_request_id("req")
    started_at = time.perf_counter()

    with bind_log_context(
        request_id=request_id,
        transport="http",
        component="api",
        method=request.method,
        path=request.url.path,
    ):
        try:
            response = await call_next(request)
        except Exception as exc:
            log_app_event(
                "access.request.failed",
                "HTTP request failed with unhandled exception",
                level=40,
                component="api",
                operation="http_request",
                status="failed",
                duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
                error_code="http.unhandled_exception",
                error_detail=str(exc),
            )
            raise

        response.headers["X-Request-ID"] = request_id
        log_app_event(
            "access.request.completed",
            "HTTP request completed",
            level=20 if response.status_code < 400 else 30,
            component="api",
            operation="http_request",
            status="success" if response.status_code < 400 else "failed",
            duration_ms=round((time.perf_counter() - started_at) * 1000, 3),
            meta={"response_status": response.status_code},
        )
        return response


def raise_workspace_error(exc: ServiceWorkspaceError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@app.get(
    "/api/v1/services",
    response_model=list[ServiceSummaryResponse],
    tags=[SERVICE_TAG],
    summary="Listar servicos",
    description=(
        "Retorna uma lista resumida dos servicos carregados em memoria. "
        "Esta rota nao executa verificacao de status ao vivo para permanecer rapida."
    ),
    response_description="Lista de servicos carregados com dados resumidos.",
)
async def list_services() -> list[ServiceSummaryResponse]:
    return [
        ServiceSummaryResponse(
            id=service.id,
            name=service.name,
            description=service.description,
            tags=service.tags,
            links=service.links,
        )
        for service in service_manager.list_services()
    ]


@app.post(
    "/api/v1/services/reload",
    response_model=ServicesReloadResponse,
    tags=[SERVICE_TAG],
    summary="Recarregar servicos",
    description=(
        "Relê a pasta `services_config` e reconstrói o banco em memoria de servicos "
        "sem reiniciar a aplicacao."
    ),
    response_description="Resumo da recarga manual dos servicos configurados.",
)
async def reload_services() -> ServicesReloadResponse:
    loaded_services = await runtime_reload_services()
    log_app_event(
        "service.reload.requested",
        "Services reload requested via HTTP",
        component="api",
        operation="reload_services",
        status="success",
        meta={"services_count": len(loaded_services)},
    )
    return ServicesReloadResponse(
        message="Services reloaded successfully",
        services_count=len(loaded_services),
        service_ids=sorted(loaded_services.keys()),
    )


@app.get(
    "/api/v1/service-folders",
    response_model=list[ServiceFolderSummaryResponse],
    tags=[CONTENT_TAG],
    summary="Listar pastas de servico",
    description=(
        "Lista as subpastas encontradas em `services_config/`, indicando se possuem "
        "`service.yml`, se estao carregadas na memoria e quantos arquivos de texto suportados existem."
    ),
    response_description="Lista de pastas de servico detectadas na raiz de configuracao.",
)
async def list_service_folders() -> list[ServiceFolderSummaryResponse]:
    folders = await workspace_manager.list_service_folders(loaded_service_paths())
    return [ServiceFolderSummaryResponse.model_validate(folder) for folder in folders]


@app.post(
    "/api/v1/service-folders",
    status_code=status.HTTP_201_CREATED,
    response_model=ServiceFolderCreateResponse,
    tags=[CONTENT_TAG],
    summary="Criar pasta de servico",
    description=(
        "Cria `services_config/<id>/`, gera um `service.yml` inicial valido, inicializa "
        "o arquivo convencional `info.md` e recarrega automaticamente o cache de servicos."
    ),
    response_description="Resumo da criacao da nova pasta de servico.",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid service id or invalid input"},
        409: {"model": ErrorResponse, "description": "Service folder already exists"},
    },
)
async def create_service_folder(payload: ServiceFolderCreateRequest) -> ServiceFolderCreateResponse:
    try:
        created_service = await workspace_manager.create_service_folder(
            service_id=payload.id,
            name=payload.name,
            description=payload.description,
            tags=payload.tags,
        )
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    await service_manager.load_services()
    return ServiceFolderCreateResponse(
        message="Service folder created successfully",
        service_id=created_service["service_id"],
        folder_path=created_service["folder_path"],
        info_file_path=created_service["info_file_path"],
        reloaded=True,
    )


@app.delete(
    "/api/v1/service-folders/{service_id}",
    response_model=ServiceFolderDeleteResponse,
    tags=[CONTENT_TAG],
    summary="Apagar pasta de servico",
    description=(
        "Remove recursivamente a pasta do servico escolhido. Para seguranca, exige "
        "o parametro `confirm=true`."
    ),
    response_description="Resumo da exclusao da pasta de servico.",
    responses={
        400: {"model": ErrorResponse, "description": "Deletion not confirmed or invalid service id"},
        404: {"model": ErrorResponse, "description": "Service folder not found"},
    },
)
async def delete_service_folder(
    service_id: str,
    confirm: bool = Query(default=False, description="Confirma a exclusao recursiva da pasta."),
) -> ServiceFolderDeleteResponse:
    try:
        deleted_service = await workspace_manager.delete_service_folder(service_id, confirm)
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    await service_manager.load_services()
    return ServiceFolderDeleteResponse(
        message="Service folder deleted successfully",
        service_id=deleted_service["service_id"],
        folder_path=deleted_service["folder_path"],
        reloaded=True,
    )


@app.get(
    "/api/v1/service-folders/{service_id}/files",
    response_model=ServiceFileListResponse,
    tags=[CONTENT_TAG],
    summary="Listar arquivos do servico",
    description=(
        "Lista recursivamente os arquivos de texto permitidos dentro da pasta do servico."
    ),
    response_description="Arquivos de texto disponiveis dentro da pasta do servico.",
    responses={
        404: {"model": ErrorResponse, "description": "Service folder not found"},
    },
)
async def list_service_files(service_id: str) -> ServiceFileListResponse:
    try:
        files = await workspace_manager.list_files(service_id)
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    return ServiceFileListResponse(
        service_id=service_id,
        files=[ServiceFileEntryResponse.model_validate(file) for file in files],
    )


@app.get(
    "/api/v1/service-folders/{service_id}/files/content",
    response_model=ServiceFileContentResponse,
    tags=[CONTENT_TAG],
    summary="Ler conteudo de arquivo",
    description=(
        "Recupera o conteudo UTF-8 de um arquivo permitido dentro da pasta do servico."
    ),
    response_description="Conteudo atual do arquivo solicitado.",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid file path, unsupported extension, or oversized file"},
        404: {"model": ErrorResponse, "description": "Service folder or file not found"},
    },
)
async def read_service_file(
    service_id: str,
    path: str = Query(..., description="Caminho relativo do arquivo dentro da pasta do servico."),
) -> ServiceFileContentResponse:
    try:
        content = await workspace_manager.read_file(service_id, path)
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    return ServiceFileContentResponse(service_id=service_id, path=path, content=content)


@app.post(
    "/api/v1/service-folders/{service_id}/files",
    status_code=status.HTTP_201_CREATED,
    response_model=ServiceFileOperationResponse,
    tags=[CONTENT_TAG],
    summary="Criar arquivo de servico",
    description=(
        "Cria um novo arquivo de texto dentro da pasta do servico. Se o arquivo for "
        "`service.yml`, o conteudo e validado antes da gravacao e o cache e recarregado."
    ),
    response_description="Resumo da criacao do arquivo.",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid path, unsupported extension, or invalid service.yml"},
        404: {"model": ErrorResponse, "description": "Service folder not found"},
        409: {"model": ErrorResponse, "description": "File already exists"},
    },
)
async def create_service_file(
    service_id: str,
    payload: ServiceFileWriteRequest,
) -> ServiceFileOperationResponse:
    try:
        mutation = await workspace_manager.create_file(service_id, payload.path, payload.content)
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    reloaded = await reload_services_if_needed(mutation.reload_required)
    return ServiceFileOperationResponse(
        message="File created successfully",
        service_id=service_id,
        path=mutation.relative_path,
        reloaded=reloaded,
    )


@app.put(
    "/api/v1/service-folders/{service_id}/files/content",
    response_model=ServiceFileOperationResponse,
    tags=[CONTENT_TAG],
    summary="Editar arquivo de servico",
    description=(
        "Sobrescreve totalmente um arquivo de texto existente dentro da pasta do servico. "
        "Mudancas em `service.yml` sao validadas e aplicadas com recarga automatica."
    ),
    response_description="Resumo da atualizacao do arquivo.",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid path, unsupported extension, or invalid service.yml"},
        404: {"model": ErrorResponse, "description": "Service folder or file not found"},
    },
)
async def update_service_file(
    service_id: str,
    payload: ServiceFileWriteRequest,
) -> ServiceFileOperationResponse:
    try:
        mutation = await workspace_manager.update_file(service_id, payload.path, payload.content)
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    reloaded = await reload_services_if_needed(mutation.reload_required)
    return ServiceFileOperationResponse(
        message="File updated successfully",
        service_id=service_id,
        path=mutation.relative_path,
        reloaded=reloaded,
    )


@app.delete(
    "/api/v1/service-folders/{service_id}/files",
    response_model=ServiceFileOperationResponse,
    tags=[CONTENT_TAG],
    summary="Apagar arquivo de servico",
    description=(
        "Remove um arquivo permitido dentro da pasta do servico. Se o arquivo apagado for "
        "`service.yml`, o cache de servicos e recarregado automaticamente."
    ),
    response_description="Resumo da exclusao do arquivo.",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid file path or unsupported extension"},
        404: {"model": ErrorResponse, "description": "Service folder or file not found"},
    },
)
async def delete_service_file(
    service_id: str,
    path: str = Query(..., description="Caminho relativo do arquivo dentro da pasta do servico."),
) -> ServiceFileOperationResponse:
    try:
        mutation = await workspace_manager.delete_file(service_id, path)
    except ServiceWorkspaceError as exc:
        raise_workspace_error(exc)

    reloaded = await reload_services_if_needed(mutation.reload_required)
    return ServiceFileOperationResponse(
        message="File deleted successfully",
        service_id=service_id,
        path=mutation.relative_path,
        reloaded=reloaded,
    )


@app.get(
    "/api/v1/services/{service_id}",
    response_model=ServiceDetailResponse,
    tags=[SERVICE_TAG],
    summary="Obter detalhes de um servico",
    description=(
        "Retorna a configuracao completa do servico e executa o comando definido "
        "em `core_commands.status` para informar o estado atual. Tambem informa a "
        "convencao do arquivo `info.md` do servico."
    ),
    response_description="Detalhes do servico com status atual resolvido a partir do comando Linux.",
    responses=SERVICE_NOT_FOUND_RESPONSE,
)
async def get_service(service_id: str) -> ServiceDetailResponse:
    service = service_manager.get_service(service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")

    command_result = await run_shell_command(service.core_commands.status)
    info_file_path, info_file_exists = get_service_info_metadata(service_id)
    log_app_event(
        "service.detail.read",
        "Service detail read via HTTP",
        component="api",
        operation="get_service",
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


@app.post(
    "/api/v1/services/{service_id}/action",
    response_model=CommandExecutionResponse,
    tags=[SERVICE_TAG],
    summary="Executar acao principal do servico",
    description=(
        "Executa uma acao sincrona de controle do servico usando os comandos "
        "configurados em `core_commands`. As acoes aceitas sao `start`, `stop` e `restart`."
    ),
    response_description="Resultado da execucao do comando solicitado.",
    responses={
        **SERVICE_NOT_FOUND_RESPONSE,
        400: {
            "model": ErrorResponse,
            "description": "Invalid service action or action not configured for service",
            "content": {
                "application/json": {
                    "examples": {
                        "invalidAction": {
                            "summary": "Acao invalida",
                            "value": {"detail": "Invalid service action"},
                        },
                        "actionNotConfigured": {
                            "summary": "Acao nao configurada",
                            "value": {"detail": "Action not configured for service"},
                        },
                    }
                }
            },
        },
    },
)
async def run_service_action(
    service_id: str,
    payload: ServiceActionRequest,
) -> CommandExecutionResponse:
    service = service_manager.get_service(service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")

    action = payload.action.strip().lower()
    if action not in ALLOWED_ACTIONS:
        raise HTTPException(status_code=400, detail="Invalid service action")

    command = getattr(service.core_commands, action, None)
    if not command:
        raise HTTPException(status_code=400, detail="Action not configured for service")

    command_result = await run_shell_command(command)
    log_app_event(
        "service.action.executed",
        "Service action executed via HTTP",
        component="api",
        operation="run_service_action",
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


@app.post(
    "/api/v1/services/{service_id}/scripts/{script_id}/run",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=JobAcceptedResponse,
    tags=[SCRIPT_TAG],
    summary="Disparar script customizado",
    description=(
        "Inicia a execucao de um script customizado em background usando o despachador "
        "interno de jobs. "
        "A resposta retorna imediatamente um `job_id` para consulta posterior."
    ),
    response_description="Job aceito para execucao assincrona.",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "Service, script, or script file not found",
            "content": {
                "application/json": {
                    "examples": {
                        "serviceNotFound": {
                            "summary": "Servico inexistente",
                            "value": {"detail": "Service not found"},
                        },
                        "scriptNotFound": {
                            "summary": "Script nao encontrado no YAML",
                            "value": {"detail": "Script not found"},
                        },
                        "scriptFileNotFound": {
                            "summary": "Arquivo do script nao encontrado",
                            "value": {"detail": "Script file not found"},
                        },
                    }
                }
            },
        },
        500: {
            "model": ErrorResponse,
            "description": "Service path not available",
            "content": {
                "application/json": {
                    "examples": {
                        "servicePathUnavailable": {
                            "summary": "Caminho do servico indisponivel",
                            "value": {"detail": "Service path not available"},
                        }
                    }
                }
            },
        },
    },
)
async def run_service_script(
    service_id: str,
    script_id: str,
) -> JobAcceptedResponse:
    service = service_manager.get_service(service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")

    script = next((item for item in service.custom_scripts if item.id == script_id), None)
    if script is None:
        raise HTTPException(status_code=404, detail="Script not found")

    try:
        script_path = resolve_service_script_path(service_id, script.file)
    except ValueError as exc:
        detail = str(exc)
        if detail == "Service path not available":
            raise HTTPException(status_code=500, detail=detail) from exc
        raise HTTPException(status_code=400, detail=detail) from exc

    if not script_path.is_file():
        raise HTTPException(status_code=404, detail="Script file not found")

    job_id = str(uuid4())
    command = build_script_command(script.type, str(script_path))
    request_id = generate_request_id("job")
    create_job(job_id, service_id, script_id, request_id=request_id)
    schedule_job_task(
        job_id,
        command,
        float(script.timeout),
        str(script_path.parent),
        {
            "request_id": request_id,
            "transport": "http",
            "component": "api",
            "operation": "run_service_script",
            "service_id": service_id,
            "script_id": script_id,
        },
    )
    log_app_event(
        "service.script.accepted",
        "Service script accepted for background execution via HTTP",
        component="api",
        operation="run_service_script",
        request_id=request_id,
        job_id=job_id,
        service_id=service_id,
        script_id=script_id,
        status="started",
        meta={"timeout_seconds": float(script.timeout)},
    )
    return JobAcceptedResponse(job_id=job_id)


@app.get(
    "/api/v1/jobs/{job_id}",
    response_model=JobStatusResponse,
    tags=[JOB_TAG],
    summary="Consultar status de job",
    description=(
        "Retorna o estado atual de um job de script customizado, incluindo "
        "codigo de saida e logs capturados. Jobs em estado terminal "
        "(`completed` ou `failed`) sao consumidos por esta leitura e deixam "
        "de poder ser consultados novamente."
    ),
    response_description="Estado atual do job solicitado.",
    responses={
        404: {
            "model": ErrorResponse,
            "description": "Job not found",
            "content": {
                "application/json": {
                    "examples": {
                        "jobNotFound": {
                            "summary": "Job inexistente",
                            "value": {"detail": "Job not found"},
                        }
                    }
                }
            },
        }
    },
)
async def get_job_status(job_id: str) -> JobStatusResponse:
    job = get_job_for_status_read(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    public_job = public_job_view(job)
    log_app_event(
        "job.status.read",
        "Job status read via HTTP",
        component="api",
        operation="get_job_status",
        request_id=str(job.get("_request_id") or ""),
        job_id=job_id,
        service_id=str(job["service_id"]),
        script_id=str(job["script_id"]),
        status=str(job["status"]),
    )
    return JobStatusResponse.model_validate(public_job)
