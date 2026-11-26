#!/usr/bin/env bash
# Déploiement Vercel en une commande.
#   ./deploy.sh                 (session `vercel login` requise)
#   VERCEL_TOKEN=xxx ./deploy.sh (CI / non interactif)
set -euo pipefail
cd "$(dirname "$0")"

if [ -n "${VERCEL_TOKEN:-}" ]; then
  npx --yes vercel@latest deploy --prod --yes --token "$VERCEL_TOKEN"
else
  npx --yes vercel@latest deploy --prod
fi
