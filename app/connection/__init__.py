"""OCP connection layer — direct Kubernetes API access for the health scanner."""

from app.connection.client import OCPClient
from app.connection.factory import build_client
from app.connection.validate import validate_connection

__all__ = ["OCPClient", "build_client", "validate_connection"]
