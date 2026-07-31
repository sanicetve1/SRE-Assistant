"""AE4 — resolve which ConfigMaps/Secrets/PVCs an app's pods reference.

Pure. Walks pod specs (containers + initContainers + volumes) and collects the
names an app depends on, so the inventory lists only what the app actually uses.
Handles both ``to_dict()`` snake_case and camelCase.
"""

from __future__ import annotations

from typing import Any


def _get(d: Any, *keys: str, default: Any = None) -> Any:
    if not isinstance(d, dict):
        return default
    for key in keys:
        val = d.get(key)
        if val is not None:
            return val
    return default


def _containers(spec: dict) -> list[dict]:
    out: list[dict] = []
    out.extend(spec.get("containers", []) or [])
    out.extend(_get(spec, "initContainers", "init_containers", default=[]) or [])
    return out


def _collect_from_container(container: dict, cms: set[str], secrets: set[str]) -> None:
    for ef in _get(container, "envFrom", "env_from", default=[]) or []:
        cm_ref = _get(ef, "configMapRef", "config_map_ref")
        if cm_ref and cm_ref.get("name"):
            cms.add(cm_ref["name"])
        sec_ref = _get(ef, "secretRef", "secret_ref")
        if sec_ref and sec_ref.get("name"):
            secrets.add(sec_ref["name"])
    for env in container.get("env", []) or []:
        vf = _get(env, "valueFrom", "value_from")
        if not vf:
            continue
        cm_kr = _get(vf, "configMapKeyRef", "config_map_key_ref")
        if cm_kr and cm_kr.get("name"):
            cms.add(cm_kr["name"])
        sec_kr = _get(vf, "secretKeyRef", "secret_key_ref")
        if sec_kr and sec_kr.get("name"):
            secrets.add(sec_kr["name"])


def _collect_from_volume(vol: dict, cms: set[str], secrets: set[str], pvcs: set[str]) -> None:
    cm = vol.get("configMap") or vol.get("config_map")
    if cm and cm.get("name"):
        cms.add(cm["name"])
    sec = vol.get("secret")
    if sec:
        name = _get(sec, "secretName", "secret_name")
        if name:
            secrets.add(name)
    pvc = _get(vol, "persistentVolumeClaim", "persistent_volume_claim")
    if pvc:
        claim = _get(pvc, "claimName", "claim_name")
        if claim:
            pvcs.add(claim)
    projected = vol.get("projected") or {}
    for src in projected.get("sources", []) or []:
        cm = src.get("configMap") or src.get("config_map")
        if cm and cm.get("name"):
            cms.add(cm["name"])
        sec = src.get("secret")
        if sec and sec.get("name"):
            secrets.add(sec["name"])


def referenced_names(pods: list[dict]) -> dict[str, set[str]]:
    """Return ``{"configmaps", "secrets", "pvcs", "pull_secrets"}`` for the pods."""
    cms: set[str] = set()
    secrets: set[str] = set()
    pull_secrets: set[str] = set()
    pvcs: set[str] = set()

    for pod in pods or []:
        spec = pod.get("spec", {}) or {}
        for container in _containers(spec):
            _collect_from_container(container, cms, secrets)
        for vol in spec.get("volumes", []) or []:
            _collect_from_volume(vol, cms, secrets, pvcs)
        for ips in _get(spec, "imagePullSecrets", "image_pull_secrets", default=[]) or []:
            name = ips.get("name")
            if name:
                secrets.add(name)
                pull_secrets.add(name)

    return {"configmaps": cms, "secrets": secrets, "pvcs": pvcs, "pull_secrets": pull_secrets}
