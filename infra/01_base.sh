#!/usr/bin/env bash
# Crea grupo de recursos, storage, PostgreSQL, Key Vault y Function App.
# Uso, desde Azure Cloud Shell (Bash):  bash infra/01_base.sh <region>
set -euo pipefail
cd "$(dirname "$0")/.."

REGION="${1:?Indica una región permitida en tu cuenta, por ejemplo: bash infra/01_base.sh eastus2}"
SALIDA=infra/salida.env
if [ -f "$SALIDA" ]; then
  source "$SALIDA"          # si el script se cortó, continúa con los mismos nombres
else
  SUFIJO=$(openssl rand -hex 3)
  RG=rg-calidad-aire
  STORAGE_ACCOUNT="staire$SUFIJO"
  PG_SERVER="pg-aire-$SUFIJO"
  KEY_VAULT="kv-aire-$SUFIJO"
  FUNCTION_APP="func-aire-$SUFIJO"
  PG_CLAVE="Aa1$(openssl rand -hex 12)"
  PG_CONN="postgresql://adminaire:$PG_CLAVE@$PG_SERVER.postgres.database.azure.com:5432/aire?sslmode=require"
  umask 077
  cat > "$SALIDA" <<FIN
export RG='$RG' REGION='$REGION' STORAGE_ACCOUNT='$STORAGE_ACCOUNT'
export PG_SERVER='$PG_SERVER' KEY_VAULT='$KEY_VAULT' FUNCTION_APP='$FUNCTION_APP'
export PG_CLAVE='$PG_CLAVE'
export PG_CONN='$PG_CONN'
FIN
fi

echo "== 1/6 Habilitar servicios en la suscripción"
for p in Storage DBforPostgreSQL KeyVault Web App Insights OperationalInsights MachineLearningServices ContainerRegistry; do
  az provider register --namespace "Microsoft.$p" --wait -o none
done

echo "== 2/6 Grupo de recursos"
az group create -n "$RG" -l "$REGION" -o none

echo "== 3/6 Storage Account con contenedores silver y gold"
az storage account create -n "$STORAGE_ACCOUNT" -g "$RG" -l "$REGION" --sku Standard_LRS \
  --kind StorageV2 --min-tls-version TLS1_2 --allow-blob-public-access false -o none
for c in silver gold; do
  az storage container-rm create --storage-account "$STORAGE_ACCOUNT" -g "$RG" -n "$c" -o none
done
YO=$(az ad signed-in-user show --query id -o tsv)
STORAGE_ID=$(az storage account show -n "$STORAGE_ACCOUNT" -g "$RG" --query id -o tsv)
az role assignment create --assignee-object-id "$YO" --assignee-principal-type User \
  --role "Storage Blob Data Contributor" --scope "$STORAGE_ID" -o none

echo "== 4/6 PostgreSQL Flexible (demora varios minutos)"
if ! az postgres flexible-server show -n "$PG_SERVER" -g "$RG" -o none 2>/dev/null; then
  # 0.0.0.0 = permite conexiones desde servicios de Azure (Function, AML, Cloud Shell)
  az postgres flexible-server create -n "$PG_SERVER" -g "$RG" -l "$REGION" \
    --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 16 \
    --admin-user adminaire --admin-password "$PG_CLAVE" --public-access 0.0.0.0 --yes -o none
fi
az postgres flexible-server db create -g "$RG" --server-name "$PG_SERVER" --name aire -o none
psql "$PG_CONN" -v ON_ERROR_STOP=1 -f sql/01_raw.sql

echo "== 5/6 Key Vault con la conexión a la base"
if ! az keyvault show -n "$KEY_VAULT" -g "$RG" -o none 2>/dev/null; then
  az keyvault create -n "$KEY_VAULT" -g "$RG" -l "$REGION" --enable-rbac-authorization false -o none
fi
az keyvault secret set --vault-name "$KEY_VAULT" -n pg-conn --value "$PG_CONN" -o none

echo "== 6/6 Function App"
if ! az functionapp show -n "$FUNCTION_APP" -g "$RG" -o none 2>/dev/null; then
  az functionapp create -n "$FUNCTION_APP" -g "$RG" --storage-account "$STORAGE_ACCOUNT" \
    --flexconsumption-location "$REGION" --runtime python --runtime-version 3.12 -o none
fi
az functionapp config appsettings set -n "$FUNCTION_APP" -g "$RG" --settings "PG_CONN=$PG_CONN" -o none

echo
echo "Listo. Nombres y clave guardados en $SALIDA (no lo subas a GitHub ni lo compartas)."
echo "Function App: $FUNCTION_APP"
