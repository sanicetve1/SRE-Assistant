# SNO VM start/stop runbook

Use `scripts/sno-vm.ps1` from Windows PowerShell to manage the GCP-hosted
Single Node OpenShift lab. The script deliberately pairs node scheduling state
with VM power state so a restarted SNO node is never accidentally left
cordoned.

## Commands

From `D:\Projects\OCP-Agent`:

```powershell
# Inspect the VM and cluster without changing anything
.\scripts\sno-vm.ps1 status

# Gracefully drain/cordon OpenShift, then stop the VM
.\scripts\sno-vm.ps1 stop

# Start the VM, wait for OpenShift, uncordon, and verify workloads
.\scripts\sno-vm.ps1 start
```

The stop command asks you to type `STOP`. For unattended use after you have
tested the interactive workflow:

```powershell
.\scripts\sno-vm.ps1 stop -Yes
```

## What the script protects

The stop workflow:

1. Verifies API access, node state, and the master MachineConfigPool.
2. Drains and cordons the only node.
3. Stops the GCE instance.
4. Confirms that the instance reaches `TERMINATED`.
5. Uncordons automatically if VM shutdown fails while the VM remains running.

The start workflow:

1. Starts the GCE instance and waits for `RUNNING`.
2. Waits for certificate-based OpenShift admin access.
3. Uncordons the SNO node.
4. Waits for node readiness and a healthy master MachineConfigPool.
5. Waits for the ingress router and SRE Agent deployments.
6. If installed, waits for Elasticsearch, Kibana, and the RCA demo app/Vector
   sidecar.
7. Prints the console, SRE Agent, Kibana, external IP, and SSH details.

## Credential safety

The script contains paths only. It never reads or prints the private SSH key,
the kubeconfig, tokens, or passwords.

Credentials remain outside the repository:

- SSH private key: `/home/santosh/.ssh/id_ed25519`
- Admin kubeconfig:
  `/home/santosh/ocp-sno/sno-install-us-east1-b/auth/kubeconfig`

The repository `.gitignore` excludes private key and kubeconfig file patterns.
Keep the WSL private key permission at `0600`:

```bash
chmod 600 ~/.ssh/id_ed25519
```

## Notes

- The VM external IP is ephemeral and can change after every start.
- OpenShift application DNS uses the ingress load balancer, not the VM's
  ephemeral external IP.
- If `start` is rerun while the VM is already running, it still performs the
  uncordon and health-recovery steps.
- Use SSH only for node-level break-glass work. Normal application and cluster
  administration should use `oc`.
