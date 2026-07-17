"""TC-90/TC-91: playbook matching against session facts."""

from app.agent.playbooks import PLAYBOOKS, match_playbooks
from app.agent.state import Fact


def _fact(
    subject: str,
    key: str,
    value: str,
    *,
    subject_type: str = "pod",
) -> Fact:
    return Fact(
        subject=subject,
        subject_type=subject_type,
        key=key,
        value=value,
        source="test",
        turn=1,
    )


def test_matches_crash_loop_backoff():
    facts = [
        _fact("app-backend/redis-abc", "symptom", "CrashLoopBackOff"),
        _fact("app-backend/redis-abc", "severity", "high"),
        _fact("app-backend/redis-abc", "phase", "Running"),
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert "crash_loop_backoff" in ids


def test_matches_image_pull_backoff():
    facts = [
        _fact("app-backend/api-gateway", "symptom", "ImagePullBackOff"),
        _fact("app-backend/api-gateway", "severity", "high"),
        _fact("app-backend/api-gateway", "phase", "Pending"),
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert "image_pull_backoff" in ids


def test_matches_build_pod_completed():
    facts = [
        _fact("sanicetve1-dev/code-with-quarkus-1-build", "phase", "Completed"),
        _fact("sanicetve1-dev/code-with-quarkus-1-build", "severity", "info"),
        _fact(
            "sanicetve1-dev/code-with-quarkus-7fc9777bc7-vkdpp",
            "phase",
            "Running",
        ),
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert "build_pod_completed" in ids
    assert "healthy_no_failure" in ids


def test_matches_app_unreachable_all_running():
    facts = [
        _fact("ns/payment-service-xyz", "phase", "Running"),
        _fact("ns/code-with-quarkus-7fc9777bc7-vkdpp", "phase", "Running"),
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert "app_unreachable_all_running" in ids
    assert "healthy_no_failure" in ids


def test_matches_healthy_no_failure():
    facts = [
        _fact("sanicetve1-dev/code-with-quarkus-1-build", "phase", "Completed"),
        _fact("sanicetve1-dev/code-with-quarkus-1-build", "severity", "info"),
        _fact(
            "sanicetve1-dev/code-with-quarkus-7fc9777bc7-vkdpp",
            "phase",
            "Running",
        ),
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert "healthy_no_failure" in ids


def test_unknown_facts_return_empty():
    facts = [_fact("ns/unknown", "memory_limit", "1Gi")]
    assert match_playbooks(facts) == []


def test_matches_container_config_error():
    facts = [
        _fact("sanicetve1-dev/flow-broken-abc", "symptom", "CreateContainerConfigError"),
        _fact("sanicetve1-dev/flow-broken-abc", "severity", "high"),
        _fact("sanicetve1-dev/flow-broken-abc", "phase", "Pending"),
    ]
    ids = [p.id for p in match_playbooks(facts)]
    assert "container_config_error" in ids
    assert "healthy_no_failure" not in ids


def test_tier1_catalog_has_seven_entries():
    assert len(PLAYBOOKS) == 7
