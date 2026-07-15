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

echo "==> Using oc: ${OC}"
echo "==> Deleting test-playbook resources in ${NAMESPACE}..."
"${OC}" delete pod,job -n "${NAMESPACE}" -l app=test-playbook --ignore-not-found
echo "Done."
