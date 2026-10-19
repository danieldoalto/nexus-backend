# RESTful API Documentation

## Overview

This document describes the current REST API for the Service Management Dashboard backend.

- Framework: FastAPI
- Runtime: Linux only
- Content type: `application/json`
- Authentication: none for now
- Interactive docs: `/docs`

## Base URL

Local development example:

```text
http://127.0.0.1:8001
```

All endpoints below use the `/api/v1` prefix.

## General Notes

- Service definitions are loaded from `services_config/*/service.yml`
- Service definitions can be reloaded manually without restarting the API
- Service folder management is restricted to `services_config/`
- File management supports only UTF-8 text files
- Allowed file extensions: `.md`, `.py`, `.sh`, `.txt`, `.yml`, `.yaml`
- The API blocks path traversal and symlink access
- Changes to `service.yml` trigger automatic reload of the in-memory service registry
- Core actions are currently limited to `start`, `stop`, and `restart`
- Custom scripts run asynchronously in background jobs
- Commands that require interactive `sudo` may timeout if `NOPASSWD` is not configured

## Data Contracts

### Service Summary

Returned by `GET /api/v1/services`.

```json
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
      "open_mode": "window"
    }
  ]
}
```

### Service Detail

Returned by `GET /api/v1/services/{service_id}`.

```json
{
  "id": "example_service",
  "name": "Example Service",
  "description": "Servico ficticio para validar a carga de configuracoes YAML",
  "tags": ["web", "database"],
  "core_commands": {
    "status": "systemctl is-active example_service",
    "start": "sudo systemctl start example_service",
    "stop": "sudo systemctl stop example_service",
    "restart": "sudo systemctl restart example_service"
  },
  "links": [
    {
      "id": "app",
      "name": "Abrir App",
      "url": "http://localhost:3000",
      "kind": "web",
      "open_mode": "window"
    }
  ],
  "custom_scripts": [
    {
      "id": "limpar_cache",
      "name": "Limpar Cache",
      "type": "bash",
      "file": "limpar.sh",
      "timeout": 60
    }
  ],
  "status": "stopped",
  "status_stdout": "inactive",
  "status_stderr": "",
  "status_exit_code": 4
}
```

### Service Folder Summary

Returned by `GET /api/v1/service-folders`.

```json
{
  "folder_name": "ttyd",
  "service_id": "ttyd",
  "has_service_yml": true,
  "loaded": true,
  "file_count": 3
}
```

### Create Service Folder Request

Used by `POST /api/v1/service-folders`.

```json
{
  "id": "novo_servico",
  "name": "Novo Servico",
  "description": "Servico criado pela API",
  "tags": ["web"]
}
```

### File Write Request

Used by `POST /api/v1/service-folders/{service_id}/files` and `PUT /api/v1/service-folders/{service_id}/files/content`.

```json
{
  "path": "notes/readme.md",
  "content": "# Meu Servico\n\nAnotacoes locais.\n"
}
```

### File Content Response

Returned by `GET /api/v1/service-folders/{service_id}/files/content`.

```json
{
  "service_id": "ttyd",
  "path": "status.sh",
  "content": "#!/usr/bin/env bash\nsystemctl is-active ttyd\n"
}
```

### Service Action Request

Used by `POST /api/v1/services/{service_id}/action`.

```json
{
  "action": "restart"
}
```

Allowed values:

- `start`
- `stop`
- `restart`

### Services Reload Response

Returned by `POST /api/v1/services/reload`.

```json
{
  "message": "Services reloaded successfully",
  "services_count": 2,
  "service_ids": ["example_service", "ttyd"]
}
```

### Job Response

Returned by `GET /api/v1/jobs/{job_id}`.

```json
{
  "job_id": "829ae197-15d1-40b4-b6df-d9600f9c4569",
  "service_id": "example_service",
  "script_id": "limpar_cache",
  "status": "completed",
  "exit_code": 0,
  "stdout": "Cache limpo com sucesso",
  "stderr": ""
}
```

Possible job statuses:

- `running`
- `completed`
- `failed`

## Endpoints

### 1. List Services

`GET /api/v1/services`

Returns a lightweight list of loaded services without live status checks.

### 2. Reload Services

`POST /api/v1/services/reload`

Reloads `services_config/*/service.yml` files and rebuilds the in-memory service registry without restarting the FastAPI process.

### 3. List Service Folders

`GET /api/v1/service-folders`

Lists the service directories found under `services_config/`.

#### Success Response

Status: `200 OK`

```json
[
  {
    "folder_name": "example_service",
    "service_id": "example_service",
    "has_service_yml": true,
    "loaded": true,
    "file_count": 2
  },
  {
    "folder_name": "ttyd",
    "service_id": "ttyd",
    "has_service_yml": true,
    "loaded": true,
    "file_count": 3
  }
]
```

### 4. Create Service Folder

`POST /api/v1/service-folders`

Creates `services_config/<id>/`, writes a valid initial `service.yml`, and reloads the in-memory service cache.

#### Success Response

Status: `201 Created`

```json
{
  "message": "Service folder created successfully",
  "service_id": "novo_servico",
  "folder_path": "services_config/novo_servico",
  "reloaded": true
}
```

#### Error Responses

Status: `400 Bad Request`

```json
{
  "detail": "Service id contains invalid characters"
}
```

Status: `409 Conflict`

```json
{
  "detail": "Service folder already exists"
}
```

### 5. Delete Service Folder

`DELETE /api/v1/service-folders/{service_id}?confirm=true`

Deletes the service directory recursively. The request must include `confirm=true`.

#### Success Response

Status: `200 OK`

```json
{
  "message": "Service folder deleted successfully",
  "service_id": "novo_servico",
  "folder_path": "services_config/novo_servico",
  "reloaded": true
}
```

#### Error Responses

Status: `400 Bad Request`

```json
{
  "detail": "Deletion requires confirm=true"
}
```

Status: `404 Not Found`

```json
{
  "detail": "Service folder not found"
}
```

### 6. List Service Files

`GET /api/v1/service-folders/{service_id}/files`

Lists allowed text files recursively within the selected service folder.

#### Success Response

Status: `200 OK`

```json
{
  "service_id": "ttyd",
  "files": [
    {
      "path": "service.yml",
      "name": "service.yml",
      "extension": ".yml",
      "size": 512
    },
    {
      "path": "status.sh",
      "name": "status.sh",
      "extension": ".sh",
      "size": 220
    }
  ]
}
```

### 7. Read Service File

`GET /api/v1/service-folders/{service_id}/files/content?path=notes/readme.md`

Reads the UTF-8 content of a supported file.

#### Success Response

Status: `200 OK`

```json
{
  "service_id": "ttyd",
  "path": "status.sh",
  "content": "#!/usr/bin/env bash\nsystemctl is-active ttyd\n"
}
```

#### Error Responses

Status: `400 Bad Request`

```json
{
  "detail": "Invalid file path"
}
```

Status: `404 Not Found`

```json
{
  "detail": "File not found"
}
```

### 8. Create Service File

`POST /api/v1/service-folders/{service_id}/files`

Creates a new text file inside the selected service folder.

#### Success Response

Status: `201 Created`

```json
{
  "message": "File created successfully",
  "service_id": "ttyd",
  "path": "notes/readme.md",
  "reloaded": false
}
```

#### Special Behavior

- If the target file is `service.yml`, the API validates the YAML structure before saving.
- When `service.yml` is created successfully, the service cache is reloaded automatically.

### 9. Update Service File

`PUT /api/v1/service-folders/{service_id}/files/content`

Overwrites the full content of an existing file.

#### Success Response

Status: `200 OK`

```json
{
  "message": "File updated successfully",
  "service_id": "ttyd",
  "path": "status.sh",
  "reloaded": false
}
```

#### Validation Example

Saving an invalid `service.yml` returns:

```json
{
  "detail": "Invalid service.yml: ..."
}
```

### 10. Delete Service File

`DELETE /api/v1/service-folders/{service_id}/files?path=notes/readme.md`

Deletes a supported file from the selected service folder.

#### Success Response

Status: `200 OK`

```json
{
  "message": "File deleted successfully",
  "service_id": "ttyd",
  "path": "notes/readme.md",
  "reloaded": false
}
```

#### Special Behavior

- If the deleted file is `service.yml`, the service registry is reloaded automatically.

### 11. Get Service Detail

`GET /api/v1/services/{service_id}`

Returns the full service configuration and executes the configured `core_commands.status` command.

### 12. Run Core Service Action

`POST /api/v1/services/{service_id}/action`

Executes one of the core service actions and waits for the command to finish.

### 13. Run Custom Script

`POST /api/v1/services/{service_id}/scripts/{script_id}/run`

Triggers a custom script in the background and returns immediately with a job identifier.

### 14. Get Job Status

`GET /api/v1/jobs/{job_id}`

Returns the current execution state and captured logs for a previously started custom script.

## Security and Validation Notes

- All file paths are interpreted as relative to the selected service folder.
- Absolute paths are rejected.
- `..`, `.`, and empty path segments are rejected.
- Symlink files are rejected.
- File handling is restricted to text files with supported extensions.
- File writes are atomic.
- `service.yml` must remain valid according to the `ServiceConfig` schema.
- The `id` inside `service.yml` must match the folder name.
- `links` may be an empty list, but when present it only accepts `http` or `https` URLs.

## Typical Flow

1. Call `GET /api/v1/service-folders` to see available service directories.
2. Call `POST /api/v1/service-folders` to create a new service folder with a valid starter `service.yml`.
3. Call `POST /api/v1/service-folders/{service_id}/files` to create notes, scripts, or helper files.
4. Call `PUT /api/v1/service-folders/{service_id}/files/content` to edit files.
5. Call `GET /api/v1/services` or `GET /api/v1/services/{service_id}` to confirm the service is loaded.
6. Call `POST /api/v1/services/{service_id}/action` to control the service.
7. Call `POST /api/v1/services/{service_id}/scripts/{script_id}/run` to launch a long-running custom script.
8. Poll `GET /api/v1/jobs/{job_id}` until the job status changes from `running` to `completed` or `failed`.

## Implementation Reference

Current API implementation lives in:

- `app/main.py`
- `app/models.py`
- `app/services/executor.py`
- `app/services/manager.py`
- `app/services/jobs.py`
- `app/services/workspace.py`
