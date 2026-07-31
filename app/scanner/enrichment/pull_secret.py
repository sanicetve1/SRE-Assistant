"""Option C3 — pull-secret and private-registry helpers."""

from __future__ import annotations

import re

_DOCKERCONFIG = "kubernetes.io/dockerconfigjson"

_PUBLIC_REGISTRY_PREFIXES = (
    "docker.io/",
    "index.docker.io/",
    "registry-1.docker.io/",
    "quay.io/",
    "registry.redhat.io/",
    "gcr.io/",
    "ghcr.io/",
    "public.ecr.aws/",
)


def is_private_registry_image(image: str | None) -> bool:
    """Return True when the image likely requires a private-registry pull secret."""
    if not image or not str(image).strip():
        return False
    ref = str(image).strip()
    if ref.startswith("localhost/") or ref.startswith("127.0.0.1/"):
        return False
    # Bare name → docker.io/library (public)
    if "/" not in ref:
        return False
    first = ref.split("/")[0]
    if first in {"docker.io", "index.docker.io", "registry-1.docker.io"}:
        return False
    if ".dkr.ecr." in first or first.endswith(".amazonaws.com"):
        return True
    low = ref.lower()
    for prefix in _PUBLIC_REGISTRY_PREFIXES:
        if low.startswith(prefix):
            return False
    if re.match(r"^[a-z0-9.-]+\.[a-z]{2,}/", low):
        return True
    return False


def pull_secret_status(secret: dict | None) -> str:
    """Classify a pull secret object: ok | invalid | missing."""
    if secret is None:
        return "missing"
    typ = secret.get("type") or ""
    data = secret.get("data") or {}
    if typ != _DOCKERCONFIG:
        return "invalid"
    if not data.get(".dockerconfigjson") and not data.get("dockerconfigjson"):
        return "invalid"
    return "ok"


def pull_secret_detail(name: str, status: str) -> str:
    if status == "ok":
        return f"pull secret · dockerconfigjson"
    if status == "missing":
        return f"pull secret `{name}` MISSING (dockerconfigjson)"
    return f"pull secret `{name}` invalid (expected dockerconfigjson)"


def pods_use_private_registry(pods: list[dict]) -> bool:
    for pod in pods or []:
        spec = pod.get("spec", {}) or {}
        for container in list(spec.get("containers", []) or []) + list(
            spec.get("initContainers") or spec.get("init_containers") or []
        ):
            if is_private_registry_image(container.get("image")):
                return True
    return False
