---
name: "servicos-mcp"
description: "Uses the Servicos Dashboard MCP server to inspect services, jobs, folders, and files. Invoke when the user wants MCP-based operations instead of direct REST or filesystem edits."
---

# Servicos MCP

Use this skill when working with the local MCP server of the `nexus-backend` project.

This skill is for agent behavior. It explains when to use the MCP server, how to connect to it, what capabilities it exposes, and when another path is better.

## When To Invoke

Invoke this skill when any of the following is true:

- the user explicitly asks to use the MCP server;
- the user wants to operate through MCP tools rather than direct HTTP calls;
- the user wants an MCP client configuration or MCP-oriented workflow;
- the user wants service, job, folder, or file operations through the MCP abstraction;
- you need to explain or validate what the local MCP server can do.

Do not invoke this skill for:

- simple documentation-only questions that are already answered by reading project files;
- direct code edits where no MCP interaction is needed;
- generic REST API usage when the user explicitly wants plain HTTP examples.

## Project Context

Project root:

```text
<REPO>
```

Local MCP server entrypoint:

```text
uv run python -m app.mcp_server
```

Important architecture note:

- the current MCP server is local and uses internal Python runtime state;
- it does not consume the FastAPI HTTP layer;
- it operates on the local host where it runs;
- if installed on another machine, it will act on that other machine;
- a remote HTTP-based MCP is planned but is not implemented yet.

## First Checks

Before recommending or using this MCP, confirm the basics:

1. The project dependencies are installed.
2. The entrypoint `app.mcp_server` exists.
3. The user wants MCP behavior, not only raw REST calls.
4. The target client supports MCP over STDIO.

Useful verification command:

```bash
cd <REPO>
uv run python -m app.mcp_server
```

Expected result:

- FastMCP banner appears;
- server starts in STDIO mode;
- no immediate import error occurs.

## Capabilities Exposed By The MCP

The local MCP currently exposes tools for these domains:

### Services

- `list_services`
- `reload_services`
- `get_service`
- `run_service_action`

### Scripts And Jobs

- `run_service_script`
- `get_job_status` (consome jobs terminais ao consultar)

### Content Management

- `list_service_folders`
- `create_service_folder`
- `delete_service_folder`
- `list_service_files`
- `read_service_file`
- `create_service_file`
- `update_service_file`
- `delete_service_file`

These tools mirror the internal project logic and closely match the REST API behavior.

Convention for service documentation:

- each service can keep an `info.md` file at the root of its folder;
- new service folders created by the backend initialize this file automatically;
- read, create, update, or delete it through the generic file tools using path `info.md`.

## Preferred Decision Rules

Use MCP when:

- the user is integrating with an MCP-compatible client;
- the user wants tool-driven operations from an agent;
- the workflow should stay inside the MCP ecosystem.

Prefer REST API when:

- the user asks for `curl`, HTTP, Swagger, frontend, or remote API integration;
- the operation is intended for another machine via network;
- the user wants standard web-service semantics.

Prefer direct code or filesystem work when:

- the task is to modify implementation files;
- the user is changing project behavior, not operating the existing backend.

## Safe Operating Guidelines

When using or documenting this MCP, preserve these constraints:

- service folders live under `services_config/`;
- folder name must match `service.yml` field `id`;
- allowed file extensions are `.md`, `.sh`, `.py`, `.yml`, `.yaml`, `.txt`;
- file writes are atomic;
- `service.yml` must remain valid against the project schema;
- path traversal and symlink escapes are blocked;
- deleting a service folder requires explicit confirmation semantics.

Never describe this MCP as remote-capable unless the HTTP MCP server has actually been implemented.

## Recommended Client Command

For most MCP clients that support `command`, `args`, and `cwd`, recommend:

```json
{
  "command": "uv",
  "args": ["run", "python", "-m", "app.mcp_server"],
  "cwd": "<REPO>",
  "env": {}
}
```

If a client does not support `cwd`, recommend a wrapper shell script.

## Hermes Note

Hermes uses YAML configuration under:

```text
~/.hermes/config.yaml
```

Relevant structure:

```yaml
mcp_servers:
  servicos-local:
    command: "uv"
    args:
      - "run"
      - "python"
      - "-m"
      - "app.mcp_server"
    env: {}
    cwd: "<REPO>"
```

## Response Guidance

When helping a user with this MCP:

1. State clearly that the current MCP is local.
2. Distinguish MCP usage from REST API usage.
3. Prefer exact paths and ready-to-paste config examples.
4. Mention limitations if the user asks about another computer or remote usage.
5. If the request actually needs a remote MCP, say that a dedicated HTTP MCP server still needs to be implemented.

## Useful Project References

- `<REPO>/app/mcp_server.py`
- `<REPO>/app/runtime.py`
- `<REPO>/README.md`
- `<REPO>/mcp/configs.md`

## Example Use Cases

Invoke this skill for prompts like:

- "Configure this MCP in Trae."
- "How do I use the services MCP in Hermes?"
- "Can this MCP run on another machine?"
- "Give me a Claude Desktop config for this MCP."
- "Use the MCP way instead of calling the REST API."
