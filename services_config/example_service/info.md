# Example Service

Servico de exemplo para servir de modelo. Cada subpasta de `services_config/`
e um servico gerenciado:

- `service.yml` — obrigatorio: id, nome, descricao, tags, comandos principais
  (`status`, `start`, `stop`, `restart`), links e scripts customizados.
- `info.md` — este arquivo, exibido na tela de detalhe do servico.
- arquivos de script referenciados em `custom_scripts` (ex.: `status.sh`).

## Como criar o seu

```bash
cp -r services_config/example_service services_config/meu_servico
$EDITOR services_config/meu_servico/service.yml   # troque o id e os comandos
curl -X POST http://127.0.0.1:8001/api/v1/services/reload
```

O `id` do YAML deve ser igual ao nome da pasta. Depois do reload o servico
aparece em `GET /api/v1/services`.
