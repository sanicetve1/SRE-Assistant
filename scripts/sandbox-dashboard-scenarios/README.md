# Focused SRE dashboard scenarios

These manifests create one small Route -> Service -> Endpoints -> Pods application at a time. They complement the existing three-app flow suite in `../sandbox-app-flows/` and are intended for repeatable dashboard and diagnostic-engine tests.

All created resources carry `demo.ocp-agent.io/suite=dashboard-scenarios`; cleanup is limited to that label.

## Scenario matrix

| Scenario | Dashboard app | Create / wait for | Expected primary diagnosis |
|---|---|---|---|
| `selector-mismatch` | `sre-selector-mismatch` | Running pod, zero Service endpoints | `selector_mismatch` |
| `readiness-failing` | `sre-readiness-failing` | Running but `0/1` Ready pod, zero ready endpoints | `readiness_failing` |
| `crashloop` | `sre-crashloop` | `CrashLoopBackOff` after roughly 30 seconds | `crash_loop` |
| `image-pull` | `sre-image-pull` | `ErrImagePull` / `ImagePullBackOff` after roughly 30 seconds | `image_pull` |
| `scaled-zero` | `sre-scaled-zero` | Deployment `0/0`, no pods or endpoints | `scaled_to_zero` |

The existing `sandbox-app-flows` suite supplies these additional useful cards: `flow-healthy` (`healthy`), `flow-broken` (`config_key_missing`), and `flow-degraded` (traffic / NetworkPolicy behavior).

## Deploy one scenario

Use a disposable namespace if possible. The scripts default to `sanicetve1-dev` only for compatibility with the rest of this repository.

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-dashboard-scenarios\deploy.ps1" -Scenario selector-mismatch -Namespace <your-namespace>
```

Use `-Scenario all` only when the sandbox has sufficient quota. Refresh the dashboard after the workload reaches its expected state. Route HTTP probing is optional: the resource and pod/endpoints evidence is enough for the stated diagnoses.

## Verify the evidence

```powershell
& "D:\Program\OC\oc.exe" get deploy,svc,route,pods,endpoints -n <your-namespace> -l demo.ocp-agent.io/suite=dashboard-scenarios
& "D:\Program\OC\oc.exe" get events -n <your-namespace> --sort-by=.lastTimestamp
```

For each card, confirm that the first failing hop matches the row above, open **Investigate**, and check that the diagnosis and evidence are scoped to that app only.

## Cleanup

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-dashboard-scenarios\cleanup.ps1" -Namespace <your-namespace>
```
