"""Build an OCPClient from CONNECTION_MODE and environment configuration."""

from __future__ import annotations

import os
from pathlib import Path

from kubernetes import client as k8s_client
from kubernetes import config as k8s_config

from app import config as app_config
from app.connection.client import OCPClient
from app.connection.errors import ClusterUnavailableError


def build_client() -> OCPClient:
    """Create a Kubernetes API client for the configured connection mode."""
    mode = app_config.CONNECTION_MODE
    if mode == "in-cluster":
        return _build_in_cluster()
    if mode == "external":
        return _build_external()
    raise ClusterUnavailableError(f"Unknown CONNECTION_MODE '{mode}'")


def _build_in_cluster() -> OCPClient:
    try:
        k8s_config.load_incluster_config()
    except k8s_config.ConfigException as exc:
        raise ClusterUnavailableError(f"In-cluster config failed: {exc}") from exc
    return OCPClient(k8s_client.ApiClient(), mode="in-cluster")


def _build_external() -> OCPClient:
    if app_config.OCP_API_URL and app_config.OCP_TOKEN:
        configuration = k8s_client.Configuration()
        configuration.host = app_config.OCP_API_URL.rstrip("/")
        if not configuration.host.endswith("/api"):
            configuration.host = configuration.host + "/api"
        configuration.api_key = {"authorization": f"Bearer {app_config.OCP_TOKEN}"}
        configuration.verify_ssl = app_config.VERIFY_SSL
        api_client = k8s_client.ApiClient(configuration)
        return OCPClient(api_client, mode="external")

    kubeconfig = _resolve_kubeconfig()
    if kubeconfig:
        try:
            k8s_config.load_kube_config(config_file=kubeconfig)
        except k8s_config.ConfigException as exc:
            raise ClusterUnavailableError(f"Kubeconfig load failed: {exc}") from exc
        return OCPClient(k8s_client.ApiClient(), mode="external")

    raise ClusterUnavailableError(
        "External mode requires OCP_API_URL+OCP_TOKEN or a readable kubeconfig"
    )


def _resolve_kubeconfig() -> str | None:
    explicit = app_config.KUBECONFIG
    if explicit and Path(explicit).is_file():
        return explicit
    default = os.environ.get("KUBECONFIG") or str(Path.home() / ".kube" / "config")
    if Path(default).is_file():
        return default
    return None
