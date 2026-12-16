# Bonus - K3d, GitLab, and Argo CD

## Overview

This part extends Part 3 by running a local GitLab inside the K3d cluster.

Argo CD watches the local GitLab repository (`iot/gitops`) and deploys `wil42/playground` into the `bonus-dev` namespace.

## Architecture

The diagram below shows both the **GitOps sync flow** (GitLab → Argo CD → `bonus-dev`) and the **external traffic flow** (`localhost:8889` → K3d load balancer → `LoadBalancer` Service → Pod) inside the shared Part 3 K3d cluster (`iot`):

```mermaid
flowchart TD
    HOST["Host (curl localhost:8889)"]

    subgraph cluster["K3d Cluster: iot (Docker)"]
        LB["k3d-iot-serverlb (-p 8889:8889@loadbalancer)"]

        subgraph node["Node: k3d-iot-server-0 (K3s)"]
            subgraph ns_gitlab["Namespace: gitlab"]
                PG[("PostgreSQL")]
                VK[("Valkey")]
                GR[("Garage S3")]
                GL["GitLab (iot/gitops)"]
                PG --- GL
                VK --- GL
                GR --- GL
            end

            subgraph ns_argocd["Namespace: argocd"]
                ARGO["Argo CD"]
                APP_CR["bonus-playground (Sync Rule)"]
                ARGO --- APP_CR
            end

            subgraph ns_dev["Namespace: bonus-dev"]
                SVC["wil-playground-service (LoadBalancer :8889 -> :8888)"]
                APP["wil42/playground Pod (:8888)"]
                SVC -- "Endpoints" --> APP
            end
        end
    end

    GL -- "GitOps (main)" --> ARGO
    APP_CR -- "Auto Sync" --> ns_dev
    HOST -- "HTTP :8889" --> LB
    LB -- "Node :8889 (svclb)" --> SVC

    classDef ext fill:#f1f5f9,stroke:#64748b,stroke-width:1.5px,color:#0f172a,font-weight:bold
    classDef p3 fill:#dbeafe,stroke:#2563eb,stroke-width:2.5px,stroke-dasharray:6 4,color:#1e3a8a,font-weight:bold
    classDef bonus fill:#dcfce7,stroke:#16a34a,stroke-width:2.5px,color:#14532d,font-weight:bold
    classDef storage fill:#f0fdf4,stroke:#16a34a,stroke-width:1.5px,color:#14532d

    style cluster stroke:#64748b,stroke-width:1.5px,stroke-dasharray:6 4,fill:transparent
    style node stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_gitlab stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_argocd stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_dev stroke:#94a3b8,stroke-width:1.5px,fill:transparent

    class HOST ext
    class ARGO,LB p3
    class GL,APP_CR,SVC,APP bonus
    class PG,VK,GR storage
```

> **Legend:** 
· **Blue dashed** = started by Part 3 (`p3/scripts/deploy.sh`) 
· **Green solid** = started by Bonus (`bonus/scripts/deploy.py`)

| Location / Namespace | Component | Started By | Role |
|----------------------|-----------|------------|------|
| Docker | `k3d-iot-serverlb` | Part 3 (+ port `8889` for Bonus) | K3d proxy container mapping host port `8889` to the cluster node (separate from Part 3's `8888` to avoid port conflict) |
| `gitlab` | `PostgreSQL`, `Valkey`, `Garage S3` | Bonus | Database, cache, and S3 object storage for GitLab |
| `gitlab` | `GitLab (iot/gitops)` | Bonus | Local Git repository storing `deployment.yaml` and `service.yaml` on `main` |
| `argocd` | `Argo CD` | Part 3 | GitOps controller running in the `k3d-iot` cluster |
| `argocd` | `bonus-playground` | Bonus | Sync rule in Argo CD (polls GitLab every 3 min by default, watches Kubernetes resources in real time) |
| `bonus-dev` | `wil-playground-service` | Bonus (via Argo CD) | `LoadBalancer` Service (`port: 8889` → `targetPort: 8888`) exposing the Bonus app without colliding with Part 3's `8888` |
| `bonus-dev` | `wil42/playground (:8888)` | Bonus (via Argo CD) | Web app deployed and kept in sync from `iot/gitops` |

## Requirements

- Ubuntu virtual machine with Part 3 already running (`k3d-iot` cluster and `argocd` namespace).
- Recommended VM resources: **4 vCPU**, **8 GB RAM** (plus 4 GB swap recommended), and **40 GB disk** (GitLab CE + dependencies require significantly more RAM/disk than Part 3 alone).
- Tools: `docker`, `k3d`, `kubectl` (from Part 3), plus `python3`, `helm`, `jq`, `openssl`, `git`, `curl`, `awk`, `base64` (Bonus dependencies can be installed via `scripts/install.sh`).

## Project Structure

```text
bonus/
├── confs/
│   ├── application.yaml
│   ├── garage-values.yaml
│   ├── gitlab-values.yaml
│   ├── postgresql.yaml
│   ├── valkey.yaml
│   └── gitops/
│       ├── deployment.yaml
│       └── service.yaml
├── scripts/
│   ├── deploy.py
│   ├── install.sh
│   └── iot_deploy/
├── tests/
└── README.md
```

- `confs/`: Kubernetes manifests, Helm values, and initial GitOps files.
  - `application.yaml`: Argo CD `Application` syncing `iot/gitops` to `bonus-dev`.
  - `garage-values.yaml`: Helm values for Garage S3 storage.
  - `gitlab-values.yaml`: Helm values for GitLab CE.
  - `postgresql.yaml`: PostgreSQL database for GitLab.
  - `valkey.yaml`: Valkey cache for GitLab.
  - `gitops/deployment.yaml`: `wil42/playground` Deployment (port `8888`).
  - `gitops/service.yaml`: `wil42/playground` `LoadBalancer` Service (`port: 8889` → `targetPort: 8888`).
- `scripts/install.sh`: Installs Bonus dependencies on Ubuntu.
- `scripts/deploy.py`: Runs the full setup.
- `scripts/iot_deploy/`: Internal deployment modules.
- `tests/`: Unit tests for `scripts/iot_deploy/`.

## Installation

From the `bonus/` directory, install the dependencies (Ubuntu):

```bash
bash scripts/install.sh
```

Expose port `8889` on the existing `k3d-iot` cluster for the Bonus application (since Part 3 already uses `8888`), and refresh `kubeconfig` in case recreating `k3d-iot-serverlb` changed the Kubernetes API port:

```bash
k3d cluster edit iot --port-add "8889:8889@loadbalancer"
k3d kubeconfig merge iot --kubeconfig-switch-context
```

Then deploy Bonus:

```bash
python3 scripts/deploy.py
```

The first run takes roughly 5–10 minutes while GitLab starts. Make sure local port `8180` is free. You can run the script again safely; existing resources are skipped.

## Verification

Check pods and service:

```bash
kubectl get pods -n gitlab
kubectl get pods,svc -n bonus-dev
```

`wil-playground-service` in `bonus-dev` should have `TYPE: LoadBalancer`, an assigned `EXTERNAL-IP`, and port `8889`.

Check Argo CD:

```bash
kubectl get applications -n argocd
```

Expected status:

```text
bonus-playground   Synced   Healthy
```

## Access the Services

### Playground App

Because `k3d-iot-serverlb` maps host port `8889` (`8889:8889@loadbalancer`) and `wil-playground-service` uses `type: LoadBalancer` (`port: 8889` → `targetPort: 8888`), you can access the Bonus app directly without `kubectl port-forward` (and without disconnecting during Argo CD rollouts):

```bash
curl http://localhost:8889/
```

Expected response:

```json
{"status":"ok", "message": "v2"}
```

*(Part 3 remains accessible simultaneously on `http://localhost:8888/`.)*

### Local GitLab

Forward GitLab inside the VM:

```bash
kubectl port-forward -n gitlab svc/gitlab-webservice-default 8180:8181
```

Open `http://127.0.0.1:8180` in a browser (username: `root`). If opening from the host machine's browser instead of inside the VM, forward port `8180` over SSH first:

```bash
ssh -N -p <ssh-port> -L 8180:127.0.0.1:8180 <user>@<vm-host>
```

Get the initial password:

```bash
kubectl get secret gitlab-gitlab-initial-root-password -n gitlab \
  -o jsonpath='{.data.password}' | base64 -d; echo
```

## GitOps

Argo CD syncs from:

```text
http://gitlab-webservice-default.gitlab.svc.cluster.local:8181/iot/gitops.git
```

To test automatic updates, edit `deployment.yaml` in `iot/gitops` on branch `main` (either in the GitLab Web UI or by cloning via CLI while the `8180:8181` port-forward is running):

```bash
TOKEN=$(kubectl get secret gitlab-api-token -n gitlab -o jsonpath='{.data.token}' | base64 -d)
git clone "http://oauth2:${TOKEN}@127.0.0.1:8180/iot/gitops.git" ~/gitlab-gitops
cd ~/gitlab-gitops
```

Change:

```yaml
image: wil42/playground:v2
```

to:

```yaml
image: wil42/playground:v1
```

Commit and push (`git add deployment.yaml && git commit -m "Switch to v1" && git push`). Argo CD detects the change and updates `bonus-dev` automatically (no manual `kubectl apply` is required). To trigger an immediate refresh instead of waiting for the 3-minute poll interval:

```bash
kubectl annotate application bonus-playground -n argocd argocd.argoproj.io/refresh=hard --overwrite
```

Verify the updated version:

```bash
curl http://localhost:8889/
```

## Tests

```bash
PYTHONPATH=scripts pytest
```

## Cleanup

Remove only Bonus resources:

```bash
kubectl delete application bonus-playground -n argocd --ignore-not-found
kubectl delete secret argocd-gitlab-repo -n argocd --ignore-not-found
kubectl delete namespace bonus-dev gitlab --ignore-not-found
```

Or remove the entire cluster:

```bash
k3d cluster delete iot
```
