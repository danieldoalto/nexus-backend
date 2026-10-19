#!/usr/bin/env bash
# Script de exemplo: aparece como botao "Status detalhado" no detalhe do servico.
# Roda na pasta do servico, como o usuario que executa o backend.
set -u

echo "== systemctl status example_service"
systemctl status example_service --no-pager -l 2>&1 | sed -n '1,15p'

echo
echo "== ultimas linhas do journal"
journalctl -u example_service -n 10 --no-pager 2>&1
