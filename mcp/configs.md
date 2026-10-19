# Configuracoes MCP para Clientes

Este documento centraliza exemplos de configuracao para conectar o servidor MCP deste projeto em diferentes clientes.

## Escopo

Hoje o projeto possui este servidor MCP:

- MCP local por STDIO: `uv run python -m app.mcp_server`

Este servidor:

- roda no mesmo computador do projeto;
- usa o runtime Python local;
- nao consome a API HTTP;
- opera sobre o `services_config/` local e sobre os comandos locais do host.

Importante:

- os exemplos abaixo sao para o MCP local atual;
- um MCP HTTP remoto ainda nao foi implementado neste repositorio;
- onde o cliente suportar URL remota, essa parte fica documentada apenas como modelo futuro.

## Dados Base do Projeto

Use estes valores como referencia:

- projeto: `<REPO>`
- entrypoint MCP local: `app.mcp_server`
- comando recomendado: `uv run python -m app.mcp_server`

## Regra Geral

Sempre que o cliente suportar `cwd`, prefira informar:

```json
"<REPO>"
```

Isso evita problemas de import e garante que `uv` rode no projeto correto.

Se o cliente nao suportar `cwd`, use uma das alternativas:

- criar um script wrapper;
- chamar `bash -lc` e fazer `cd` antes de executar;
- ou informar o caminho absoluto do Python da `.venv` se necessario.

## Padrao Recomendado

Sempre que o cliente suportar `command + args + cwd`, a configuracao ideal e:

```json
{
  "command": "uv",
  "args": ["run", "python", "-m", "app.mcp_server"],
  "cwd": "<REPO>"
}
```

## Wrapper Opcional

Para clientes que nao lidam bem com `cwd`, voce pode criar um launcher como:

```bash
#!/usr/bin/env bash
cd <REPO>
exec uv run python -m app.mcp_server
```

Se salvar isso como:

```text
<REPO>/mcp/run-local-mcp.sh
```

alguns clientes podem apontar apenas para:

```json
{
  "command": "<REPO>/mcp/run-local-mcp.sh",
  "args": []
}
```

## 1. Trae

Formato mais comum: `mcpServers` com `command`, `args` e `env`. Em alguns fluxos o Trae tambem aceita servidores remotos por `url`.

Possivel local de configuracao manual no Linux:

```text
~/.config/Trae/mcp.json
```

Exemplo recomendado para este projeto:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

Se a UI do Trae pedir preenchimento manual:

- Name: `servicos-local`
- Type: `Command`
- Command: `uv`
- Args: `run python -m app.mcp_server`
- CWD: `<REPO>`

Observacao:

- se uma versao do Trae nao aceitar `cwd` no JSON, use o wrapper shell descrito acima.

## 2. Claude Desktop

Claude Desktop usa configuracao por `claude_desktop_config.json` e, na pratica, o arquivo local e focado em servidores STDIO.

Local de configuracao:

- Linux: `~/.config/Claude/claude_desktop_config.json`
- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\\Claude\\claude_desktop_config.json`

Exemplo recomendado:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

Observacoes importantes:

- reinicie o Claude Desktop apos editar o arquivo;
- evite logs em `stdout` no servidor MCP;
- para este projeto, use STDIO;
- para um MCP HTTP futuro, o Claude Desktop normalmente exige outro fluxo, como connector proprio ou bridge.

## 3. Claude Code

Claude Code costuma aceitar configuracoes MCP mais flexiveis que o Claude Desktop, inclusive cenarios HTTP em algumas versoes. Para o estado atual deste projeto, use o servidor local por STDIO.

Exemplo de configuracao local:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

Se voce mantiver arquivos separados por ambiente, preserve o mesmo padrao de `command`, `args` e `cwd`.

## 4. OpenCode

O OpenCode usa um formato diferente dos clientes baseados em `mcpServers`. O ponto mais importante e:

- ele costuma exigir `type`;
- para servidor local usa `type: "local"`;
- o comando costuma ser um array unico, nao `command` + `args` separados;
- usa `environment`, nao `env`.

Locais comuns:

- global: `~/.config/opencode/opencode.json`
- projeto: `opencode.json` ou `.opencode/opencode.json`

Exemplo recomendado:

```json
{
  "mcp": {
    "servicos-local": {
      "type": "local",
      "command": ["uv", "run", "python", "-m", "app.mcp_server"],
      "environment": {},
      "enabled": true,
      "timeout": 5000,
      "cwd": "<REPO>"
    }
  }
}
```

Observacoes:

- em algumas instalacoes, `cwd` pode nao ser suportado pelo parser especifico; se isso acontecer, use o wrapper shell;
- se precisar usar wrapper:

```json
{
  "mcp": {
    "servicos-local": {
      "type": "local",
      "command": ["<REPO>/mcp/run-local-mcp.sh"],
      "environment": {},
      "enabled": true,
      "timeout": 5000
    }
  }
}
```

## 5. Antigravity

Antigravity costuma usar um arquivo `mcp_config.json` e aceita formato parecido com `mcpServers`.

Locais comuns:

- Linux/macOS: `~/.gemini/antigravity/mcp_config.json`
- Windows: `%USERPROFILE%\\.gemini\\antigravity\\mcp_config.json`

Exemplo recomendado:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

Fluxo manual na UI:

1. Abra o painel do agente.
2. Entre em `MCP Servers`.
3. Use `Manage MCP Servers`.
4. Abra `View raw config`.
5. Cole o JSON.
6. Salve e reinicie o cliente.

## 6. Cursor

Cursor costuma aceitar tanto servidores locais por `command` quanto remotos por `url`.

Possivel local no Linux:

```text
~/.config/cursor/mcp.json
```

Exemplo recomendado:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

## 7. Windsurf

Windsurf costuma usar `mcp_config.json` e aceita tanto `command` quanto `serverUrl`, dependendo do transporte.

Local comum:

```text
~/.codeium/windsurf/mcp_config.json
```

Exemplo para o MCP local:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

## 8. Cline / Roo / Clientes VS Code baseados em MCP

Varios clientes MCP em editores baseados em VS Code usam o padrao:

```json
{
  "mcpServers": {
    "nome": {
      "command": "...",
      "args": [],
      "env": {}
    }
  }
}
```

Exemplo generico:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

## 9. Hermes

Hermes usa arquivo YAML, normalmente em:

```text
~/.hermes/config.yaml
```

A secao relevante e:

```yaml
mcp_servers:
  <nome-do-servidor>:
    command: "..."
    args: []
    env: {}
```

Para o MCP local deste projeto, o exemplo recomendado e:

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
    enabled: true
    timeout: 300
    connect_timeout: 60
    supports_parallel_tool_calls: false
```

Se a sua versao do Hermes nao aceitar `cwd` nesse bloco, use o wrapper shell:

```yaml
mcp_servers:
  servicos-local:
    command: "<REPO>/mcp/run-local-mcp.sh"
    args: []
    env: {}
    enabled: true
    timeout: 300
    connect_timeout: 60
    supports_parallel_tool_calls: false
```

Exemplo de configuracao mais conservadora, com filtragem futura de tools:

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
    enabled: true
    timeout: 300
    connect_timeout: 60
    supports_parallel_tool_calls: false
    tools:
      resources: true
      prompts: true
```

Quando existir um MCP HTTP remoto neste projeto, o Hermes podera usar algo assim:

```yaml
mcp_servers:
  servicos-http:
    url: "http://SEU_HOST:SEU_PORTA/mcp"
    headers: {}
    enabled: true
    timeout: 300
    connect_timeout: 60
    supports_parallel_tool_calls: false
```

Observacoes:

- o MCP local atual continua sendo o mais adequado para Hermes no estado atual do repositorio;
- o servidor `app.mcp_server` nao depende da API HTTP;
- se voce quiser usar Hermes a partir de outra maquina apontando para um backend remoto, o ideal sera o MCP HTTP futuro.

## 10. Configuracao por Wrapper Shell

Se algum cliente falhar com `uv`, `cwd` ou com o modulo Python, o caminho mais robusto e usar um wrapper executavel.

Exemplo de configuracao:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "<REPO>/mcp/run-local-mcp.sh",
      "args": [],
      "env": {}
    }
  }
}
```

## 11. Modelo Futuro para MCP HTTP

Este projeto ainda nao possui o MCP HTTP remoto implementado. Quando esse servidor existir, os clientes que suportam URL poderao usar algo neste estilo:

```json
{
  "mcpServers": {
    "servicos-http": {
      "url": "http://SEU_HOST:SEU_PORTA/mcp"
    }
  }
}
```

Ou, em clientes que exigem chave explicita de transporte:

```json
{
  "mcpServers": {
    "servicos-http": {
      "type": "remote",
      "url": "http://SEU_HOST:SEU_PORTA/mcp",
      "headers": {}
    }
  }
}
```

Mas hoje isso e apenas um placeholder arquitetural.

## 12. Verificacao Rapida

Depois de configurar qualquer cliente:

1. Reinicie totalmente o cliente.
2. Verifique se o servidor `servicos-local` aparece como conectado.
3. Confira se as tools sao listadas.
4. Teste uma pergunta simples, por exemplo:

```text
Liste os servicos disponiveis no servidor MCP.
```

## 13. Troubleshooting

### `uv` nao encontrado

Use o caminho absoluto do binario:

```text
uv
```

Exemplo:

```json
{
  "mcpServers": {
    "servicos-local": {
      "command": "uv",
      "args": ["run", "python", "-m", "app.mcp_server"],
      "cwd": "<REPO>",
      "env": {}
    }
  }
}
```

### Cliente nao suporta `cwd`

Use o wrapper shell.

### Cliente nao suporta `command` e `args` separados

Use o formato especifico do cliente, como no OpenCode.

### Servidor nao sobe

Teste manualmente no terminal:

```bash
cd <REPO>
uv run python -m app.mcp_server
```

Se o banner do FastMCP aparecer e nao houver erro imediato, o entrypoint esta funcional.

### Ferramentas nao aparecem

- feche totalmente o cliente e abra de novo;
- valide se o JSON esta correto;
- valide se o YAML do Hermes esta correto;
- confira o caminho do projeto;
- confira se o cliente le o arquivo de configuracao esperado.

## 14. Resumo por Cliente

- Trae: `mcpServers` com `command`, `args`, `cwd`, `env`
- Claude Desktop: `mcpServers` stdio via `claude_desktop_config.json`
- Claude Code: semelhante ao fluxo stdio local acima
- OpenCode: `mcp` com `type`, `command` em array, `environment`
- Antigravity: `mcpServers` em `mcp_config.json`
- Cursor: `mcpServers` por comando local ou URL remota
- Windsurf: `mcpServers` por comando local ou `serverUrl`
- Hermes: `mcp_servers` em `config.yaml`

## 15. Recomendacao Final

Se voce quer a configuracao mais portavel entre clientes, use sempre uma destas duas estrategias:

### Estrategia A

```json
{
  "command": "uv",
  "args": ["run", "python", "-m", "app.mcp_server"],
  "cwd": "<REPO>"
}
```

### Estrategia B

```json
{
  "command": "<REPO>/mcp/run-local-mcp.sh",
  "args": []
}
```

Na pratica, a estrategia B tende a ser a mais robusta quando o cliente tem parser MCP mais restritivo.
