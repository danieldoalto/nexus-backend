#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALLER_DIR="$PROJECT_ROOT/INSTALADOR"
BUNDLE_DIR="$INSTALLER_DIR/servicos-dashboard"

print_usage() {
    cat <<'EOF'
Uso:
  ./criar_pacote.sh

Cria o pacote de instalacao/upgrade do servicos-dashboard:

  1. Popula INSTALADOR/servicos-dashboard/ com os arquivos do projeto
     (excluindo .venv, .runtime, __pycache__, .git, etc.)
  2. Gera INSTALADOR.zip na raiz do projeto

O ZIP resultante pode ser levado para outra maquina Linux:
  Descompactar -> ./install.sh (instala ou faz upgrade)
EOF
}

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
    print_usage
    exit 0
fi

echo "=== Criando pacote de instalacao/upgrade ==="
echo "Projeto: $PROJECT_ROOT"
echo ""

# Validate dependencies
if ! command -v rsync >/dev/null 2>&1; then
    echo "Erro: rsync necessario. Instale com: apt install rsync (ou equivalente)" >&2
    exit 1
fi

# Clean and recreate bundle dir
echo "Preparando diretorio do bundle..."
rm -rf "$BUNDLE_DIR"
mkdir -p "$BUNDLE_DIR"

# Copy project files excluding undesired dirs
echo "Copiando arquivos do projeto..."
rsync -a --delete \
    --exclude='.venv' \
    --exclude='.runtime' \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='.git' \
    --exclude='.gitignore' \
    --exclude='CACHEDIR.TAG' \
    --exclude='.lock' \
    --exclude='INSTALADOR' \
    --exclude='INSTALADOR.zip' \
    --exclude='criar_pacote.sh' \
    "$PROJECT_ROOT/" "$BUNDLE_DIR/"

# Copy install.sh and README.md into the bundle too
# (so the installed target dir also has them for future reference)
cp "$INSTALLER_DIR/install.sh" "$BUNDLE_DIR/"
cp "$INSTALLER_DIR/README.md" "$BUNDLE_DIR/"

# Summary
echo ""
echo "Conteudo do bundle ($(find "$BUNDLE_DIR" -type f | wc -l) arquivos):"
find "$BUNDLE_DIR" -type f | sort
echo ""

# Generate zip from INSTALADOR/ directory
# The zip root will have: install.sh, README.md, servicos-dashboard/
echo "Gerando INSTALADOR.zip..."
rm -f "$PROJECT_ROOT/INSTALADOR.zip"

if command -v zip >/dev/null 2>&1; then
    cd "$INSTALLER_DIR"
    zip -r "$PROJECT_ROOT/INSTALADOR.zip" .
else
    echo "    (zip nao encontrado, usando Python)"
    python3 -c "
import zipfile, os
installer = '$INSTALLER_DIR'
output = '$PROJECT_ROOT/INSTALADOR.zip'
with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, files in os.walk(installer):
        for f in files:
            path = os.path.join(root, f)
            arcname = os.path.relpath(path, installer)
            zf.write(path, arcname)
"
fi
echo ""

ZIP_SIZE=$(du -h "$PROJECT_ROOT/INSTALADOR.zip" | cut -f1)
echo "=== Pacote criado com sucesso ==="
echo "  Bundle:  $BUNDLE_DIR ($(find "$BUNDLE_DIR" -type f | wc -l) arquivos)"
echo "  ZIP:     $PROJECT_ROOT/INSTALADOR.zip ($ZIP_SIZE)"
echo ""
echo "Estrutura do ZIP:"
if command -v unzip >/dev/null 2>&1; then
    unzip -l "$PROJECT_ROOT/INSTALADOR.zip" | head -60
else
    python3 -c "
import zipfile
with zipfile.ZipFile('$PROJECT_ROOT/INSTALADOR.zip', 'r') as zf:
    for info in zf.infolist():
        print(f'{info.file_size:>10}  {info.filename}')
"
fi
echo ""
echo "Para instalar em outra maquina, copie INSTALADOR.zip,"
echo "descompacte e execute ./install.sh"
