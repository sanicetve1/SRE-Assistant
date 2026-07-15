# Sandbox test workloads (Phase 9 playbook demos)

Deploy a **small, labeled set of pods** in `sanicetve1-dev` so the agent can exercise Tier 1 playbooks.

| Pod / job | Symptom | Playbook tested |
|-----------|---------|-----------------|
| `test-healthy` | Running 1/1 | `healthy_no_failure` |
| `test-crashloop` | CrashLoopBackOff | `crash_loop_backoff` |
| `test-imagepull` | ImagePullBackOff | `image_pull_backoff` |
| `test-quarkus-build` | Completed (build-like name) | `build_pod_completed` |

All resources use label `app=test-playbook` for one-command cleanup.

## Prerequisites

Log in once (use your full path to `oc.exe` if it is not on PATH):

```powershell
& "D:\Program\OC\oc.exe" login --token=<your-token> --server=<api-server>
& "D:\Program\OC\oc.exe" project sanicetve1-dev
```

Confirm context:

```powershell
& "D:\Program\OC\oc.exe" whoami
& "D:\Program\OC\oc.exe" project -q   # should print sanicetve1-dev
```

## Deploy (PowerShell) — run from **any** directory

Scripts resolve `oc` automatically:

1. `-OcPath` parameter (if you pass it)
2. `$env:OC_EXE`
3. Default: `D:\Program\OC\oc.exe`
4. `oc` on PATH (if added later)

```powershell
# From anywhere — no cd required:
& "D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\deploy.ps1"

# Explicit oc path (optional):
& "D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\deploy.ps1" -OcPath "D:\Program\OC\oc.exe"

# Or set once per session:
$env:OC_EXE = "D:\Program\OC\oc.exe"
& "D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\deploy.ps1"
```

## Deploy (Linux / macOS / Git Bash)

```bash
# From anywhere:
bash /d/Projects/OCP-Agent/scripts/sandbox-test-workloads/deploy.sh

# Or with explicit oc (Git Bash on Windows):
export OC_EXE='D:/Program/OC/oc.exe'
bash scripts/sandbox-test-workloads/deploy.sh
```

## Verify pods

```powershell
& "D:\Program\OC\oc.exe" get pods -n sanicetve1-dev -l app=test-playbook -o wide
```

Wait ~30–60 seconds for `test-crashloop` and `test-imagepull` to show failing reasons:

```bash
oc get pods -n sanicetve1-dev -l app=test-playbook
```

Expected rough state:

```
NAME                  READY   STATUS             RESTARTS   AGE
test-crashloop        0/1     CrashLoopBackOff   3+         1m
test-healthy          1/1     Running            0          1m
test-imagepull        0/1     ImagePullBackOff   0          1m
test-quarkus-build    0/1     Completed          0          1m
```

## Agent chat prompts to try

| Ask | Expected playbook |
|-----|-------------------|
| `list pods in sanicetve1-dev` | Multiple: crashloop, imagepull, build, healthy |
| `which pod is failing in sanicetve1-dev?` | `crash_loop_backoff` and/or `image_pull_backoff` |
| `what is wrong with test-crashloop?` | `crash_loop_backoff` |

Rebuild agent after deploy if it was already running:

```powershell
docker compose --profile ocp up -d --build --force-recreate agent
```

## Cleanup

```powershell
& "D:\Projects\OCP-Agent\scripts\sandbox-test-workloads\cleanup.ps1"
```

Or Git Bash:

```bash
bash scripts/sandbox-test-workloads/cleanup.sh
```

## Notes

- Images use `registry.redhat.io/ubi9/ubi-minimal` (works on Developer Sandbox when logged in).
- If image pull fails for UBI, swap to `busybox` in the YAML files.
- Sandbox quotas are small — this set is 4 pods; delete when done.
- `test-quarkus-build` mimics a Completed `*-build` pod name without running a full S2I build.
