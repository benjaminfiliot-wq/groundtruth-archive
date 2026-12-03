#!/usr/bin/env bash
# Affiche sur la sortie standard des secrets aléatoires pour le profil `langfuse`, au format .env.
# Rien n'est écrit sur disque : copier les lignes voulues dans infra/.env (ignoré par git).
#   bash infra/langfuse/generer-secrets.sh >> infra/.env
set -euo pipefail

command -v openssl >/dev/null 2>&1 || { echo "openssl est requis" >&2; exit 1; }

echo "# Secrets Langfuse générés le $(date +%F) (hexadécimal : sans caractère à échapper dans les URL)"
echo "NEXTAUTH_SECRET=$(openssl rand -hex 32)"
echo "LANGFUSE_SALT=$(openssl rand -hex 32)"
echo "LANGFUSE_ENCRYPTION_KEY=$(openssl rand -hex 32)"
echo "LANGFUSE_PUBLIC_KEY=pk-lf-$(openssl rand -hex 16)"
echo "LANGFUSE_SECRET_KEY=sk-lf-$(openssl rand -hex 16)"
echo "LANGFUSE_POSTGRES_PASSWORD=$(openssl rand -hex 16)"
echo "LANGFUSE_CLICKHOUSE_PASSWORD=$(openssl rand -hex 16)"
echo "LANGFUSE_REDIS_AUTH=$(openssl rand -hex 16)"
echo "LANGFUSE_MINIO_PASSWORD=$(openssl rand -hex 16)"
