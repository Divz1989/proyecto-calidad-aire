#!/usr/bin/env bash
# Borra TODO el proyecto de Azure, incluidos los datos. Úsalo solo después de tener la nota.
set -euo pipefail
cd "$(dirname "$0")/.."
source infra/salida.env
echo "Se borrará el grupo $RG completo. No se puede deshacer."
az group delete -n "$RG"      # Azure pide confirmar
