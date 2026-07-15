"""Phase 14 — workload change and failure timing context for app cards."""

from pydantic import BaseModel


class ChangeContext(BaseModel):
    workload_kind: str | None = None
    replicas_ready: int | None = None
    replicas_desired: int | None = None
    image: str | None = None
    change_cause: str | None = None
    rollout_revision: int | None = None
    last_rollout_at: str | None = None
    failing_since: str | None = None

    def summary_line(self) -> str | None:
        parts: list[str] = []
        if self.workload_kind and self.replicas_desired is not None:
            ready = self.replicas_ready if self.replicas_ready is not None else 0
            parts.append(f"{self.workload_kind} {ready}/{self.replicas_desired} ready")
        if self.image:
            parts.append(self._short_image(self.image))
        if self.change_cause:
            parts.append(self.change_cause[:80])
        if self.last_rollout_at:
            parts.append(f"rollout {self.last_rollout_at}")
        if self.failing_since:
            parts.append(f"failing {self.failing_since}")
        return " · ".join(parts) if parts else None

    @staticmethod
    def _short_image(image: str) -> str:
        if "@" in image:
            image = image.split("@", 1)[0]
        if "/" in image:
            image = image.rsplit("/", 1)[-1]
        if ":" in image:
            return image.split(":")[-1]
        return image[:48]
