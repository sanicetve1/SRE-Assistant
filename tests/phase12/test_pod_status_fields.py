"""TC-138: kubernetes client snake_case pod status fields."""

from app.connection.client import pod_failure_reason


def test_image_pull_backoff_from_snake_case_container_statuses():
    pod = {
        "metadata": {"name": "test-imagepull", "namespace": "sanicetve1-dev"},
        "status": {
            "phase": "Pending",
            "container_statuses": [
                {
                    "name": "api",
                    "ready": False,
                    "state": {
                        "waiting": {
                            "reason": "ImagePullBackOff",
                            "message": "Back-off pulling image",
                        }
                    },
                }
            ],
        },
    }
    assert pod_failure_reason(pod) == "ImagePullBackOff"
