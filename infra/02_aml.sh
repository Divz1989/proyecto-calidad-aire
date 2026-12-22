#!/usr/bin/env bash
# Crea Azure Machine Learning y deja listo aml/pipeline.yml.
# Uso, después de 01_base.sh:  bash infra/02_aml.sh
set -euo pipefail
cd "$(dirname "$0")/.."
source infra/salida.env
AML=aml-calidad-aire

# AML exige que el proyecto sea un repositorio git para poder subir la carpeta src/
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || git init -q

az extension add -n ml --upgrade -y

echo "== 1/4 Workspace"
STORAGE_ID=$(az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" --query id -o tsv)
if ! az ml workspace show -n "$AML" -g "$RG" -o none 2>/dev/null; then
  az ml workspace create -n "$AML" -g "$RG" -l "$REGION" --storage-account "$STORAGE_ID" -o none
fi

echo "== 2/4 Clúster (se apaga solo)"
az ml compute create -f aml/cluster.yml -g "$RG" -w "$AML" -o none

echo "== 3/4 Permisos del clúster sobre el storage y el secreto"
IDENTIDAD=$(az ml compute show -n cluster-aire -g "$RG" -w "$AML" --query identity.principal_id -o tsv)
az role assignment create --assignee-object-id "$IDENTIDAD" --assignee-principal-type ServicePrincipal \
  --role "Storage Blob Data Contributor" --scope "$STORAGE_ID" -o none
az keyvault set-policy -n "$KEY_VAULT" -g "$RG" --object-id "$IDENTIDAD" --secret-permissions get -o none

echo "== 4/4 Entorno y pipeline"
az ml environment create -f aml/entorno.yml -g "$RG" -w "$AML" -o none
URL=$(az keyvault show -n "$KEY_VAULT" -g "$RG" --query properties.vaultUri -o tsv)
sed -e "s|__KEY_VAULT_URL__|$URL|" -e "s|__STORAGE_ACCOUNT__|$STORAGE_ACCOUNT|" \
  aml/pipeline.plantilla.yml > aml/pipeline.yml

echo
echo "Listo. Prueba el pipeline:"
echo "  az ml job create -f aml/pipeline.yml -g $RG -w $AML --web"
