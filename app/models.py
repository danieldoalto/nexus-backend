from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class CoreCommands(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "status": "systemctl is-active example_service",
                    "start": "sudo systemctl start example_service",
                    "stop": "sudo systemctl stop example_service",
                    "restart": "sudo systemctl restart example_service",
                }
            ]
        },
    )

    status: str = Field(
        ...,
        description="Comando Linux usado para consultar o status do servico.",
        examples=["systemctl is-active example_service"],
    )
    start: str = Field(
        ...,
        description="Comando Linux usado para iniciar o servico.",
        examples=["sudo systemctl start example_service"],
    )
    stop: str = Field(
        ...,
        description="Comando Linux usado para parar o servico.",
        examples=["sudo systemctl stop example_service"],
    )
    restart: str = Field(
        ...,
        description="Comando Linux usado para reiniciar o servico.",
        examples=["sudo systemctl restart example_service"],
    )


class CustomScript(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "id": "limpar_cache",
                    "name": "Limpar Cache",
                    "type": "bash",
                    "file": "limpar.sh",
                    "timeout": 60,
                }
            ]
        },
    )

    id: str = Field(..., description="Identificador unico do script.", examples=["limpar_cache"])
    name: str = Field(..., description="Nome amigavel exibido para o usuario.", examples=["Limpar Cache"])
    type: Literal["bash", "python"] = Field(
        ...,
        description="Tipo do interpretador usado para executar o script.",
        examples=["bash"],
    )
    file: str = Field(
        ...,
        description="Nome do arquivo do script dentro da pasta do servico.",
        examples=["limpar.sh"],
    )
    timeout: int = Field(
        gt=0,
        description="Tempo maximo de execucao do script, em segundos.",
        examples=[60],
    )


class ServiceLink(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "id": "app",
                    "name": "Abrir App",
                    "url": "http://localhost:3000",
                    "kind": "web",
                    "open_mode": "window",
                }
            ]
        },
    )

    id: str = Field(..., description="Identificador unico do link dentro do servico.", examples=["app"])
    name: str = Field(..., description="Nome amigavel exibido para o usuario.", examples=["Abrir App"])
    url: AnyHttpUrl = Field(..., description="URL HTTP/HTTPS usada para abrir o servico.")
    kind: Literal["web", "admin", "docs", "monitoring", "other"] = Field(
        default="web",
        description="Categoria visual do link para uso no frontend.",
        examples=["web"],
    )
    open_mode: Literal["window", "tab", "external"] = Field(
        default="window",
        description="Sugestao de abertura para o frontend.",
        examples=["window"],
    )


class ServiceConfig(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "id": "example_service",
                    "name": "Example Service",
                    "description": "Servico ficticio para validar a carga de configuracoes YAML",
                    "tags": ["web", "database"],
                    "core_commands": {
                        "status": "systemctl is-active example_service",
                        "start": "sudo systemctl start example_service",
                        "stop": "sudo systemctl stop example_service",
                        "restart": "sudo systemctl restart example_service",
                    },
                    "links": [
                        {
                            "id": "app",
                            "name": "Abrir App",
                            "url": "http://localhost:3000",
                            "kind": "web",
                            "open_mode": "window",
                        }
                    ],
                    "custom_scripts": [
                        {
                            "id": "limpar_cache",
                            "name": "Limpar Cache",
                            "type": "bash",
                            "file": "limpar.sh",
                            "timeout": 60,
                        }
                    ],
                }
            ]
        },
    )

    id: str = Field(..., description="Identificador unico do servico.", examples=["example_service"])
    name: str = Field(..., description="Nome amigavel do servico.", examples=["Example Service"])
    description: str = Field(
        ...,
        description="Descricao do servico para exibicao no dashboard.",
        examples=["Servico ficticio para validar a carga de configuracoes YAML"],
    )
    tags: list[str] = Field(
        ...,
        description="Etiquetas usadas para agrupamento e busca.",
        examples=[["web", "database"]],
    )
    core_commands: CoreCommands
    links: list[ServiceLink] = Field(
        default_factory=list,
        description="Links HTTP/HTTPS associados ao servico para abertura via frontend.",
    )
    custom_scripts: list[CustomScript] = Field(
        default_factory=list,
        description="Lista de scripts customizados disponiveis para o servico.",
    )


class ServiceActionRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"action": "restart"}]},
    )

    action: str = Field(
        min_length=1,
        description="Acao principal solicitada para o servico.",
        examples=["restart"],
    )


class ErrorResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"detail": "Service not found"}]},
    )

    detail: str = Field(..., description="Mensagem de erro retornada pela API.", examples=["Service not found"])


class ServiceSummaryResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "id": "example_service",
                    "name": "Example Service",
                    "description": "Servico ficticio para validar a carga de configuracoes YAML",
                    "tags": ["web", "database"],
                    "links": [
                        {
                            "id": "app",
                            "name": "Abrir App",
                            "url": "http://localhost:3000",
                            "kind": "web",
                            "open_mode": "window",
                        }
                    ],
                }
            ]
        },
    )

    id: str = Field(..., examples=["example_service"])
    name: str = Field(..., examples=["Example Service"])
    description: str = Field(..., examples=["Servico ficticio para validar a carga de configuracoes YAML"])
    tags: list[str] = Field(..., examples=[["web", "database"]])
    links: list[ServiceLink] = Field(default_factory=list)


class ServicesReloadResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "message": "Services reloaded successfully",
                    "services_count": 2,
                    "service_ids": ["example_service", "ttyd"],
                }
            ]
        },
    )

    message: str = Field(..., examples=["Services reloaded successfully"])
    services_count: int = Field(..., ge=0, examples=[2])
    service_ids: list[str] = Field(..., examples=[["example_service", "ttyd"]])


class ServiceFolderSummaryResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "folder_name": "ttyd",
                    "service_id": "ttyd",
                    "has_service_yml": True,
                    "loaded": True,
                    "file_count": 3,
                }
            ]
        },
    )

    folder_name: str = Field(..., examples=["ttyd"])
    service_id: str | None = Field(..., examples=["ttyd"])
    has_service_yml: bool = Field(..., examples=[True])
    loaded: bool = Field(..., examples=[True])
    file_count: int = Field(..., ge=0, examples=[3])


class ServiceFolderCreateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "id": "novo_servico",
                    "name": "Novo Servico",
                    "description": "Servico criado pela API",
                    "tags": ["web"],
                }
            ]
        },
    )

    id: str = Field(..., min_length=1, examples=["novo_servico"])
    name: str | None = Field(default=None, examples=["Novo Servico"])
    description: str = Field(default="", examples=["Servico criado pela API"])
    tags: list[str] = Field(default_factory=list, examples=[["web"]])


class ServiceFolderCreateResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "message": "Service folder created successfully",
                    "service_id": "novo_servico",
                    "folder_path": "services_config/novo_servico",
                    "info_file_path": "services_config/novo_servico/info.md",
                    "reloaded": True,
                }
            ]
        },
    )

    message: str = Field(..., examples=["Service folder created successfully"])
    service_id: str = Field(..., examples=["novo_servico"])
    folder_path: str = Field(..., examples=["services_config/novo_servico"])
    info_file_path: str = Field(..., examples=["services_config/novo_servico/info.md"])
    reloaded: bool = Field(..., examples=[True])


class ServiceFolderDeleteResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "message": "Service folder deleted successfully",
                    "service_id": "novo_servico",
                    "folder_path": "services_config/novo_servico",
                    "reloaded": True,
                }
            ]
        },
    )

    message: str = Field(..., examples=["Service folder deleted successfully"])
    service_id: str = Field(..., examples=["novo_servico"])
    folder_path: str = Field(..., examples=["services_config/novo_servico"])
    reloaded: bool = Field(..., examples=[True])


class ServiceFileEntryResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "path": "scripts/check.sh",
                    "name": "check.sh",
                    "extension": ".sh",
                    "size": 128,
                }
            ]
        },
    )

    path: str = Field(..., examples=["scripts/check.sh"])
    name: str = Field(..., examples=["check.sh"])
    extension: str = Field(..., examples=[".sh"])
    size: int = Field(..., ge=0, examples=[128])


class ServiceFileListResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "service_id": "ttyd",
                    "files": [
                        {
                            "path": "service.yml",
                            "name": "service.yml",
                            "extension": ".yml",
                            "size": 512,
                        },
                        {
                            "path": "status.sh",
                            "name": "status.sh",
                            "extension": ".sh",
                            "size": 220,
                        },
                    ],
                }
            ]
        },
    )

    service_id: str = Field(..., examples=["ttyd"])
    files: list[ServiceFileEntryResponse] = Field(default_factory=list)


class ServiceFileContentResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "service_id": "ttyd",
                    "path": "status.sh",
                    "content": "#!/usr/bin/env bash\nsystemctl is-active ttyd\n",
                }
            ]
        },
    )

    service_id: str = Field(..., examples=["ttyd"])
    path: str = Field(..., examples=["status.sh"])
    content: str = Field(..., examples=["#!/usr/bin/env bash\nsystemctl is-active ttyd\n"])


class ServiceFileWriteRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "path": "notes/readme.md",
                    "content": "# Meu Servico\n\nAnotacoes locais.\n",
                }
            ]
        },
    )

    path: str = Field(..., min_length=1, examples=["notes/readme.md"])
    content: str = Field(..., examples=["# Meu Servico\n\nAnotacoes locais.\n"])


class ServiceFileOperationResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "message": "File updated successfully",
                    "service_id": "ttyd",
                    "path": "status.sh",
                    "reloaded": False,
                }
            ]
        },
    )

    message: str = Field(..., examples=["File updated successfully"])
    service_id: str = Field(..., examples=["ttyd"])
    path: str = Field(..., examples=["status.sh"])
    reloaded: bool = Field(..., examples=[False])


class ServiceDetailResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "id": "example_service",
                    "name": "Example Service",
                    "description": "Servico ficticio para validar a carga de configuracoes YAML",
                    "tags": ["web", "database"],
                    "core_commands": {
                        "status": "systemctl is-active example_service",
                        "start": "sudo systemctl start example_service",
                        "stop": "sudo systemctl stop example_service",
                        "restart": "sudo systemctl restart example_service",
                    },
                    "links": [
                        {
                            "id": "app",
                            "name": "Abrir App",
                            "url": "http://localhost:3000",
                            "kind": "web",
                            "open_mode": "window",
                        }
                    ],
                    "custom_scripts": [
                        {
                            "id": "limpar_cache",
                            "name": "Limpar Cache",
                            "type": "bash",
                            "file": "limpar.sh",
                            "timeout": 60,
                        }
                    ],
                    "info_file_path": "info.md",
                    "info_file_exists": True,
                    "status": "stopped",
                    "status_stdout": "inactive",
                    "status_stderr": "",
                    "status_exit_code": 4,
                }
            ]
        },
    )

    id: str = Field(..., examples=["example_service"])
    name: str = Field(..., examples=["Example Service"])
    description: str = Field(..., examples=["Servico ficticio para validar a carga de configuracoes YAML"])
    tags: list[str] = Field(..., examples=[["web", "database"]])
    core_commands: CoreCommands
    links: list[ServiceLink] = Field(default_factory=list)
    custom_scripts: list[CustomScript] = Field(default_factory=list)
    info_file_path: str = Field(..., examples=["info.md"])
    info_file_exists: bool = Field(..., examples=[True])
    status: Literal["running", "stopped"] = Field(..., examples=["stopped"])
    status_stdout: str = Field(..., examples=["inactive"])
    status_stderr: str = Field(..., examples=[""])
    status_exit_code: int = Field(..., examples=[4])


class CommandExecutionResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "success": False,
                    "stdout": "",
                    "stderr": "Command timed out after 10.0 seconds",
                    "exit_code": 124,
                }
            ]
        },
    )

    success: bool = Field(..., examples=[False])
    stdout: str = Field(..., examples=[""])
    stderr: str = Field(..., examples=["Command timed out after 10.0 seconds"])
    exit_code: int = Field(..., examples=[124])


class JobAcceptedResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"job_id": "829ae197-15d1-40b4-b6df-d9600f9c4569"}]},
    )

    job_id: str = Field(..., description="Identificador unico do job em background.", examples=["829ae197-15d1-40b4-b6df-d9600f9c4569"])


class JobStatusResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "job_id": "829ae197-15d1-40b4-b6df-d9600f9c4569",
                    "service_id": "example_service",
                    "script_id": "limpar_cache",
                    "status": "completed",
                    "exit_code": 0,
                    "stdout": "Cache limpo com sucesso",
                    "stderr": "",
                }
            ]
        },
    )

    job_id: str = Field(..., examples=["829ae197-15d1-40b4-b6df-d9600f9c4569"])
    service_id: str = Field(..., examples=["example_service"])
    script_id: str = Field(..., examples=["limpar_cache"])
    status: Literal["running", "completed", "failed"] = Field(..., examples=["completed"])
    exit_code: int | None = Field(..., examples=[0])
    stdout: str = Field(..., examples=["Cache limpo com sucesso"])
    stderr: str = Field(..., examples=[""])
