#!/usr/bin/env bash
# Setup GitHub token secret for AI Vault Git backend.
# Usage: ./setup-git-secret.sh [--kubeconfig PATH]
set -euo pipefail

KUBECONFIG="${1:-${HOME}/.kube/config}"
NAMESPACE="ai"
SECRET_NAME="vault-git-token"

echo "=== AI Vault Git Token Setup ==="
echo "Namespace: ${NAMESPACE}"
echo "Secret name: ${SECRET_NAME}"
echo ""

read -rsp "GitHub Personal Access Token (repo scope): " TOKEN
echo ""

if [ -z "${TOKEN}" ]; then
  echo "Error: token cannot be empty." >&2
  exit 1
fi

kubectl --kubeconfig "${KUBECONFIG}" -n "${NAMESPACE}" \
  create secret generic "${SECRET_NAME}" \
  --from-literal=token="${TOKEN}" \
  --dry-run=client -o yaml | \
  kubectl --kubeconfig "${KUBECONFIG}" apply -f -

echo ""
echo "Secret '${SECRET_NAME}' created in namespace '${NAMESPACE}'."
echo "Token is NOT echoed or logged."
echo ""
echo "Next: update the vault deployment to mount this secret as VAULT_GIT_TOKEN."