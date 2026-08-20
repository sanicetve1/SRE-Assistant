# UI checklist — ingress fault correlation

Prerequisites: agent running with `DASHBOARD_INGRESS_CORRELATION=true`,
`DASHBOARD_DIAGNOSIS=true`, `DIAGNOSTIC_PLATFORM_CAUSES=true`. Hard refresh the browser.

## Healthy cluster

1. Open **Apps** dashboard.
2. Above the app summary chips, look for a compact line:

   `Ingress: Healthy`  
   `N controllers · X/Y router pods · Z admitted routes`

3. No red “Shared ingress degradation” finding should appear.

## Degraded shared ingress

Reproduce on SNO/UAT only in a controlled way (example ideas):

- Scale a router deployment briefly, or
- Use a lab IngressController with unavailable replicas (do not break prod).

Then check:

1. Indicator expands to **Shared ingress degradation** with:
   - **Impact** — app / route / namespace counts
   - **Evidence** — operator / controller / router pod lines
   - **Likely cause**
   - **Recommended actions**
2. A banner **Shared ingress degradation** may also appear in the root-cause banner strip.
3. Failing apps that have healthy pods + traffic/route symptoms should show diagnosis
   root cause **`ingress_platform_degraded`** (What happened: shared ingress/router…).
4. Choosing a single namespace still scopes **app cards** to that NS; the ingress
   indicator remains cluster-scoped (shared platform).

## Flag off

With `DASHBOARD_INGRESS_CORRELATION=false` (or unset):

- No `#ingressPlatformPanel` content (panel hidden).
- No `ingress_platform` field required on `/api/apps/flows`.
- App diagnoses behave as before (no `ingress_platform_degraded`).
