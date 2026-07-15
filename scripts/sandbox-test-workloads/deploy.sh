#!/usr/bin/env bash
set -euo pipefail

resolve_oc() {
  if [[ -n "${OC_EXE:-}" && -x "${OC_EXE}" ]]; then
    echo "${OC_EXE}"
    return
  fi
  if [[ -f "/d/Program/OC/oc.exe" ]]; then
    echo "/d/Program/OC/oc.exe"
    return
  fi
  if [[ -f "D:/Program/OC/oc.exe" ]]; then
    echo "D:/Program/OC/oc.exe"
    return
  fi
  if command -v oc >/dev/null 2>&1; then
    command -v oc
    return
  fi
  echo "OpenShift CLI (oc) not found. Set OC_EXE, e.g.:" >&2
  echo "  export OC_EXE='D:/Program/OC/oc.exe'" >&2
  exit 1
}

OC="$(resolve_oc)"
NAMESPACE="${NAMESPACE:-sanicetve1-dev}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Using oc: ${OC}"
echo "==> Using namespace: ${NAMESPACE}"
"${OC}" project "${NAMESPACE}" >/dev/null

echo "==> Applying test workloads..."
"${OC}" apply -k "${SCRIPT_DIR}/manifests"

echo "==> Waiting for test-quarkus-build to complete (up to 90s)..."
"${OC}" wait --for=condition=Ready pod/test-quarkus-build -n "${NAMESPACE}" --timeout=90s 2>/dev/null \
  || "${OC}" wait --for=jsonpath='{.status.phase}'=Succeeded pod/test-quarkus-build -n "${NAMESPACE}" --timeout=90s 2>/dev/null \
  || true

echo ""
echo "==> Pod status (give crashloop/imagepull ~30s to show BackOff):"
"${OC}" get pods -n "${NAMESPACE}" -l app=test-playbook -o wide

echo ""
echo "Done. Try in the agent: list pods in ${NAMESPACE}"
