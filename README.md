# Nexus Backend

Backend em Python para gerenciamento de servicos Linux, baseado em `FastAPI`, `Pydantic`, `PyYAML` e `FastMCP`.

O projeto foi desenhado para operar sobre uma pasta local `services_config/`, onde cada subpasta representa um servico gerenciavel descrito por um arquivo `service.yml`. A aplicacao expoe duas camadas principais:

- uma API REST para operacao via HTTP;
- um servidor MCP local para operacao via ferramentas compativeis com Model Context Protocol.

## Instalacao Rapida (outra maquina)

Pre-requisitos: **Linux**, **Python 3.11+** e **[uv](https://docs.astral.sh/uv/)**.

```bash
git clone https://github.com/danieldoalto/nexus-backend.git
cd nexus-backend

uv sync                                  # cria .venv e instala as dependencias

cp -n config.yml.example config.yml      # config.yml ja vem no repo; use isto se ele faltar
mkdir -p services_config                 # catalogo de servicos (vazio ou copiado de outra maquina)

uv run python -m app.api_server --host 127.0.0.1 --port 8001   # API REST
uv run python -m app.mcp_server                                # servidor MCP (stdio)
```

Verificacao: `curl -s http://127.0.0.1:8001/api/v1/services` (ou abra `/docs` para o Swagger).

Para gerenciar a API de forma interativa (start/stop/restart, escolha de porta e de host):

```bash
./manage_api_server.sh
```

Cada servico gerenciado e uma pasta em `services_config/` com um `service.yml`. Use
`services_config/example_service/` como modelo e copie/edite para os seus servicos.
O diretorio `.runtime/` (logs, pids, jobs) e criado automaticamente e nao vai para o git.

## Visao Geral

Este projeto resolve quatro necessidades principais:

- descobrir servicos dinamicamente a partir de arquivos YAML locais;
- consultar status e executar acoes principais como `start`, `stop` e `restart`;
- executar scripts customizados Bash ou Python como jobs assincronos;
- administrar com seguranca as pastas e arquivos dentro de `services_config/`.

O backend roda exclusivamente em Linux porque depende da execucao de comandos de sistema como `systemctl` e scripts locais.

## Configuracao Central

Os parametros operacionais do backend agora ficam em:

```text
config.yml
```

Entre eles:

- metadados da aplicacao;
- host e porta padrao da API;
- configuracao de CORS;
- nome/instrucoes do MCP;
- pasta `services_config/`;
- diretorio `.runtime`;
- timeout padrao do executor;
- defaults do `manage_api_server.sh`.

## Estado Atual

Atualmente o projeto possui:

- API REST funcional em `FastAPI`;
- documentacao OpenAPI e documentacao REST textual;
- camada de gerenciamento segura para `services_config/`;
- sistema simples de jobs em memoria;
- servidor MCP local em `FastMCP`;
- script Bash interativo para subir e parar a API.

Tambem ja existe a direcao arquitetural para um segundo MCP remoto via HTTP, mas ele ainda nao foi implementado. O MCP atual e local e opera diretamente sobre o host onde ele estiver rodando.

## Stack Tecnica

- Python `>=3.13`
- `fastapi`
- `uvicorn`
- `pydantic`
- `pyyaml`
- `fastmcp`
- `uv` para dependencias e execucao

Dependencias declaradas em `pyproject.toml`:

```toml
[project]
name = "nexus-backend"
version = "0.1.0"
requires-python = ">=3.13"
dependencies = [
    "fastapi>=0.139.0",
    "fastmcp>=3.4.4",
    "pydantic>=2.13.4",
    "pyyaml>=6.0.3",
    "uvicorn>=0.51.0",
]
```

## Estrutura do Projeto

```text
servicos/
|-- app/
|   |-- main.py
|   |-- mcp_server.py
|   |-- models.py
|   |-- runtime.py
|   `-- services/
|       |-- executor.py
|       |-- jobs.py
|       |-- manager.py
|       `-- workspace.py
|-- services_config/
|   `-- <service_id>/
|       |-- service.yml
|       `-- arquivos de texto suportados
|-- manage_api_server.sh
|-- openapi.yaml
|-- RESTFUL_API_DOCUMENTATION.md
|-- pyproject.toml
`-- README.md
```

## Conceitos Fundamentais

### 1. Service Registry

Os servicos sao carregados de:

```text
services_config/*/service.yml
```

Cada pasta de servico deve conter um `service.yml` valido. Durante a carga:

- a API percorre as subpastas de `services_config/`;
- le o YAML de cada `service.yml`;
- valida o conteudo com Pydantic;
- monta um cache em memoria chamado conceitualmente de `services_db`;
- ignora configuracoes invalidas sem derrubar a aplicacao.

### 2. Core Commands

Cada servico define quatro comandos principais:

- `status`
- `start`
- `stop`
- `restart`

Esses comandos sao executados no host onde a API ou o MCP local estiver rodando.

### 3. Custom Scripts

Cada servico pode declarar scripts customizados com:

- `id`
- `name`
- `type`
- `file`
- `timeout`

Scripts longos sao disparados como jobs em background, com status consultavel por `job_id`.

### 4. Workspace Seguro

O projeto nao permite manipulacao arbitraria do filesystem. Toda a administracao de conteudo e restrita a `services_config/` e protegida por regras de validacao.

## Formato do service.yml

Cada pasta de servico deve seguir este contrato:

```yaml
id: "example_service"
name: "Example Service"
description: "Servico ficticio para validar a carga de configuracoes YAML"
tags:
  - "web"
  - "database"
core_commands:
  status: "systemctl is-active example_service"
  start: "sudo systemctl start example_service"
  stop: "sudo systemctl stop example_service"
  restart: "sudo systemctl restart example_service"
links:
  - id: "app"
    name: "Abrir App"
    url: "http://localhost:3000"
    kind: "web"
    open_mode: "window"
custom_scripts:
  - id: "limpar_cache"
    name: "Limpar Cache"
    type: "bash"
    file: "limpar.sh"
    timeout: 60
```

Regras importantes:

- o nome da pasta deve ser igual ao campo `id`;
- `service.yml` precisa ser um mapping YAML valido;
- `links` pode ser lista vazia e aceita apenas URLs `http` ou `https`;
- `custom_scripts` pode ser lista vazia;
- o arquivo do script deve existir dentro da pasta do servico;
- o projeto assume texto UTF-8 para arquivos manipulados via API.

## Como Executar o Projeto

### 1. Instalar dependencias

Se o ambiente ainda nao estiver sincronizado:

```bash
uv sync
```

### 2. Rodar a API diretamente

```bash
uv run python -m app.api_server
```

Esse comando usa os valores definidos em `config.yml`.

Para expor na rede temporariamente com override:

```bash
uv run python -m app.api_server --host 0.0.0.0 --port 8001
```

### 3. Usar o gerenciador interativo da API

O projeto inclui um script Bash para subir, reiniciar, listar e encerrar instancias do servidor da API:

```bash
./manage_api_server.sh
```

Capacidades do script:

- listar servidores da API em execucao;
- iniciar em modo local `127.0.0.1`;
- iniciar em modo rede `0.0.0.0`;
- reiniciar em modo local ou rede;
- matar um servidor especifico;
- matar todos os servidores deste app;
- detectar porta ocupada e sugerir outra.

Os logs sao gravados em:

```text
.runtime/
```

### 4. Documentacao interativa

Com a API rodando:

- Swagger UI: `http://127.0.0.1:8001/docs`
- OpenAPI JSON: `http://127.0.0.1:8001/openapi.json`

## API REST

### Base URL

Exemplo local:

```text
http://127.0.0.1:8001
```

Todos os endpoints usam o prefixo:

```text
/api/v1
```

### Caracteristicas Gerais da API

- sem autenticacao no MVP atual;
- conteudo principal em `application/json`;
- recarga manual do cache de servicos sem reinicio do processo;
- validacao rica via Pydantic;
- respostas tipadas com `response_model`;
- mensagens de erro HTTP consistentes com `detail`.

### Endpoints Disponiveis

#### Services

- `GET /api/v1/services`
  - lista servicos carregados sem checagem ao vivo de status;
- `POST /api/v1/services/reload`
  - recarrega os `service.yml` do disco para o cache em memoria;
- `GET /api/v1/services/{service_id}`
  - retorna configuracao completa, executa o `core_commands.status` e informa a convencao do `info.md`;
- `POST /api/v1/services/{service_id}/action`
  - executa `start`, `stop` ou `restart`;
- `POST /api/v1/services/{service_id}/scripts/{script_id}/run`
  - dispara script customizado em background.

#### Jobs

- `GET /api/v1/jobs/{job_id}`
  - consulta o status de um job de script customizado; quando o job estiver em `completed` ou `failed`, a leitura consome o resultado e o `job_id` deixa de existir.

#### Content

- `GET /api/v1/service-folders`
  - lista pastas de servico detectadas em `services_config/`;
- `POST /api/v1/service-folders`
  - cria uma nova pasta de servico com `service.yml` inicial e `info.md`;
- `DELETE /api/v1/service-folders/{service_id}?confirm=true`
  - remove uma pasta de servico;
- `GET /api/v1/service-folders/{service_id}/files`
  - lista arquivos permitidos da pasta;
- `GET /api/v1/service-folders/{service_id}/files/content?path=...`
  - le o conteudo de um arquivo;
- `POST /api/v1/service-folders/{service_id}/files`
  - cria um arquivo novo;
- `PUT /api/v1/service-folders/{service_id}/files/content`
  - sobrescreve um arquivo existente;
- `DELETE /api/v1/service-folders/{service_id}/files?path=...`
  - apaga um arquivo permitido.

## Contratos Principais da API

### Resumo de servico

```json
{
  "id": "example_service",
  "name": "Example Service",
  "description": "Servico ficticio para validar a carga de configuracoes YAML",
  "tags": ["web", "database"]
}
```

### Detalhe de servico com status resolvido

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
  "custom_scripts": [
    {
      "id": "limpar_cache",
      "name": "Limpar Cache",
      "type": "bash",
      "file": "limpar.sh",
      "timeout": 60
    }
  ],
  "info_file_path": "info.md",
  "info_file_exists": true,
  "status": "stopped",
  "status_stdout": "inactive",
  "status_stderr": "",
  "status_exit_code": 4
}
```

### Acao principal do servico

Request:

```json
{
  "action": "restart"
}
```

Response:

```json
{
  "success": true,
  "stdout": "",
  "stderr": "",
  "exit_code": 0
}
```

### Criacao de pasta de servico

Request:

```json
{
  "id": "novo_servico",
  "name": "Novo Servico",
  "description": "Servico criado pela API",
  "tags": ["web"]
}
```

Response:

```json
{
  "message": "Service folder created successfully",
  "service_id": "novo_servico",
  "folder_path": "services_config/novo_servico",
  "info_file_path": "services_config/novo_servico/info.md",
  "reloaded": true
}
```

### Escrita de arquivo

Request:

```json
{
  "path": "notes/readme.md",
  "content": "# Meu Servico\n\nAnotacoes locais.\n"
}
```

Response:

```json
{
  "message": "File updated successfully",
  "service_id": "ttyd",
  "path": "notes/readme.md",
  "reloaded": false
}
```

### Job

Disparo:

```json
{
  "job_id": "829ae197-15d1-40b4-b6df-d9600f9c4569"
}
```

Consulta:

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

Estados possiveis:

- `running`
- `completed`
- `failed`

## Fluxos de Uso Tipicos da API

### Criar um novo servico

1. Chame `POST /api/v1/service-folders`.
2. A API cria `services_config/<id>/service.yml`.
3. A API tambem inicializa `services_config/<id>/info.md`.
4. Edite arquivos adicionais com os endpoints de `files`.
5. Confirme o carregamento com `GET /api/v1/services`.

### Convencao de info.md

- cada servico pode manter um arquivo opcional `info.md` na raiz da propria pasta;
- novos servicos criados pela API/MCP passam a receber um `info.md` inicial automaticamente;
- `GET /api/v1/services/{service_id}` informa `info_file_path` e `info_file_exists`;
- leitura: `GET /api/v1/service-folders/{service_id}/files/content?path=info.md`;
- criacao/edicao: `POST` ou `PUT` nos endpoints genericos de `files` com `path: "info.md"`;
- remocao: `DELETE /api/v1/service-folders/{service_id}/files?path=info.md`.

### Verificar um servico

1. Chame `GET /api/v1/services`.
2. Escolha um `service_id`.
3. Chame `GET /api/v1/services/{service_id}` para obter status ao vivo.

### Controlar um servico

1. Envie `POST /api/v1/services/{service_id}/action`.
2. Informe `start`, `stop` ou `restart`.
3. Analise `success`, `stdout`, `stderr` e `exit_code`.

### Rodar um script longo

1. Envie `POST /api/v1/services/{service_id}/scripts/{script_id}/run`.
2. Guarde o `job_id`.
3. Faca polling em `GET /api/v1/jobs/{job_id}`.

## Regras de Seguranca e Validacao

O projeto aplica protecoes importantes na manipulacao de filesystem.

### Restricao de extensoes

Arquivos editaveis pela API:

- `.md`
- `.sh`
- `.py`
- `.yml`
- `.yaml`
- `.txt`

### Restricao de conteudo

- apenas texto UTF-8;
- tamanho maximo no MVP de aproximadamente `1 MB` por arquivo;
- escrita atomica com arquivo temporario e rename.

### Restricao de caminhos

- caminhos absolutos sao rejeitados;
- `..`, `.`, partes vazias e traversal sao bloqueados;
- symlinks nao sao suportados;
- toda operacao fica restrita ao diretorio do servico dentro de `services_config/`.

### Validacao de service.yml

- o YAML precisa ser sintaticamente valido;
- precisa obedecer ao schema `ServiceConfig`;
- o campo `id` deve coincidir com o nome da pasta;
- se `service.yml` for criado, editado ou removido, o cache de servicos pode ser recarregado automaticamente.

### Exclusao de pasta

A exclusao de uma pasta de servico exige:

```text
confirm=true
```

## Limitacoes Atuais da API

- nao ha autenticacao;
- jobs sao mantidos apenas em memoria;
- o cache de servicos nao usa watcher de filesystem;
- comandos `sudo` podem falhar ou expirar se exigirem senha interativa;
- o backend foi pensado para Linux e nao para Windows.

## Servidor MCP Local

### O que ele e

O projeto inclui um servidor MCP local implementado com `FastMCP` em:

```text
app/mcp_server.py
```

Ele expoe ferramentas MCP sobre a mesma logica interna usada pela API, reaproveitando o runtime compartilhado.

### Como ele funciona

O MCP atual:

- nao consome a API HTTP;
- nao chama `localhost` via REST;
- opera diretamente sobre o runtime Python local;
- gerencia os servicos e arquivos do host onde ele estiver rodando;
- usa transporte STDIO.

Em outras palavras, se voce rodar o MCP em outro computador, ele vai operar sobre o ambiente daquele outro computador, nao sobre esta API remota.

### Como executar o MCP local

```bash
uv run python -m app.mcp_server
```

### Ferramentas MCP disponiveis

#### Servicos

- `list_services`
- `reload_services`
- `get_service`
- `run_service_action`

#### Scripts e jobs

- `run_service_script`
- `get_job_status`
  - quando o job estiver em estado terminal, a consulta consome o resultado.

#### Conteudo

- `list_service_folders`
- `create_service_folder`
- `delete_service_folder`
- `list_service_files`
- `read_service_file`
- `create_service_file`
- `update_service_file`
- `delete_service_file`

### O que o MCP retorna

As tools retornam objetos estruturados compativeis com os mesmos modelos da API, por exemplo:

- resumo de servico;
- detalhe de servico;
- resultado de execucao de comando;
- resposta de job;
- resposta de manipulacao de arquivo;
- resposta de criacao ou exclusao de pasta.

### Quando usar API REST e quando usar MCP

Use a API REST quando:

- voce quer integracao HTTP tradicional;
- quer usar `curl`, browser, frontend web ou automacao REST;
- precisa expor o backend numa rede local.

Use o MCP local quando:

- voce quer integrar um cliente MCP a esse backend;
- quer operar por tools de um agente;
- o processo MCP pode rodar na mesma maquina onde estao os servicos.

## Diferenca Entre API e MCP

### API REST

- protocolo HTTP;
- adequada para browser, frontend e integracoes comuns;
- pontos de entrada em `/api/v1/...`;
- documentada em `openapi.yaml` e `/docs`.

### MCP Local

- protocolo MCP por STDIO;
- pensado para clientes MCP e agentes;
- usa diretamente o runtime interno;
- nao depende da API HTTP estar no ar.

## MCP HTTP Futuro

Existe uma direcao definida para criar um segundo MCP separado, desta vez baseado em HTTP, que funcionaria como cliente da API REST remota.

Esse MCP futuro:

- poderia rodar em outra maquina;
- apontaria para uma `base_url`;
- consumiria os endpoints da API;
- seria adequado para uso remoto.

Importante:

- esse MCP HTTP ainda nao existe no codigo atual;
- o `README` documenta o estado real atual e essa possibilidade como proximo passo arquitetural.

## Componentes Internos

### `app/main.py`

Entry point da API FastAPI.

Responsabilidades:

- inicializar a aplicacao;
- definir `lifespan`;
- configurar CORS;
- expor endpoints REST;
- converter erros internos em respostas HTTP adequadas.

### `app/models.py`

Define os contratos Pydantic:

- modelos de configuracao YAML;
- requests e responses da API;
- exemplos e metadata para `/docs`.

### `app/runtime.py`

Centraliza estado compartilhado entre API e MCP local.

Responsabilidades:

- manter singletons de manager;
- garantir carga unica dos servicos;
- recarregar servicos sob demanda;
- construir comandos de scripts;
- resolver caminho seguro de script;
- agendar jobs de fundo para o MCP.

### `app/services/manager.py`

Responsavel por:

- descobrir subpastas de `services_config/`;
- ler `service.yml`;
- validar servicos com Pydantic;
- montar cache em memoria;
- ignorar YAML invalido com aviso.

### `app/services/workspace.py`

Camada de seguranca e operacao de filesystem.

Responsabilidades:

- listar pastas de servico;
- criar e apagar pastas;
- listar arquivos;
- ler arquivo;
- criar, editar e apagar arquivo;
- bloquear traversal e symlinks;
- validar `service.yml`;
- fazer escrita atomica.

### `app/services/executor.py`

Executa comandos shell de forma assincrona via `asyncio.create_subprocess_shell`, capturando:

- `stdout`
- `stderr`
- `exit_code`

Tambem aplica timeout para evitar bloqueios indefinidos.

### `app/services/jobs.py`

Sistema simples de jobs em memoria.

Responsabilidades:

- criar job;
- consultar job;
- atualizar status;
- executar script e preencher logs/resultados.

## Observacoes Operacionais

### Sobre `sudo`

Se os comandos do servico exigirem `sudo` interativo e a maquina nao tiver `NOPASSWD` configurado, podem ocorrer:

- timeout;
- `stderr` com falha;
- `exit_code` diferente de zero.

### Sobre novos servicos

Criar ou alterar `service.yml` pela API pode disparar recarga automatica do cache, mas a carga de servicos e sempre baseada nos arquivos locais em `services_config/`.

### Sobre persistencia

O cadastro dos servicos persiste porque os arquivos estao em disco. Ja o estado dos jobs e temporario, pois fica apenas em memoria.

## Documentacao Complementar

Este `README.md` e o documento principal. Documentos complementares:

- `RESTFUL_API_DOCUMENTATION.md`
- `openapi.yaml`

Uso sugerido:

- leia este `README` para visao geral, arquitetura, operacao e MCP;
- consulte `RESTFUL_API_DOCUMENTATION.md` para exemplos REST em formato mais direto;
- consulte `openapi.yaml` ou `/docs` para contrato HTTP formal.

## Roadmap Natural

Passos provaveis para a proxima fase:

- criar um segundo MCP remoto baseado na API HTTP;
- adicionar autenticacao;
- persistir jobs em armazenamento duravel;
- adicionar watcher de filesystem para recarga automatica;
- incluir testes automatizados focados nas regras de seguranca do workspace e nos fluxos MCP.
