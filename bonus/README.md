# Bonus - K3d, GitLab, and Argo CD

## Overview

This part extends Part 3 by running a local GitLab inside the K3d cluster.

Argo CD watches the local GitLab repository (`iot/gitops`) and deploys `wil42/playground` into the `bonus-dev` namespace.

## Architecture

The diagram below shows how GitLab, Argo CD, and the playground app interact across three namespaces inside the Part 3 K3d cluster:

```mermaid
flowchart TD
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
        APP["wil42/playground (:8888)"]
    end

    GL -- "GitOps (main)" --> ARGO
    APP_CR -- "Auto Sync" --> APP

    classDef p3 fill:#dbeafe,stroke:#2563eb,stroke-width:2.5px,stroke-dasharray:6 4,color:#1e3a8a,font-weight:bold
    classDef bonus fill:#dcfce7,stroke:#16a34a,stroke-width:2.5px,color:#14532d,font-weight:bold
    classDef storage fill:#f0fdf4,stroke:#16a34a,stroke-width:1.5px,color:#14532d

    style ns_gitlab stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_argocd stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_dev stroke:#94a3b8,stroke-width:1.5px,fill:transparent

    class ARGO p3
    class GL,APP_CR,APP bonus
    class PG,VK,GR storage
```

> **Legend:** 
· **Blue dashed** = started by Part 3 (`p3/scripts/deploy.sh`) 
· **Green solid** = started by Bonus (`bonus/scripts/deploy.py`)

| Namespace | Component | Started By | Role |
|-----------|-----------|------------|------|
| `gitlab` | `PostgreSQL`, `Valkey`, `Garage S3` | Bonus | Database, cache, and S3 object storage for GitLab |
| `gitlab` | `GitLab (iot/gitops)` | Bonus | Local Git repository storing `deployment.yaml` and `service.yaml` on `main` |
| `argocd` | `Argo CD` | Part 3 | GitOps controller running in the `k3d-iot` cluster |
| `argocd` | `bonus-playground` | Bonus | Sync rule in Argo CD (polls GitLab every 3 min by default, watches Kubernetes resources in real time) |
| `bonus-dev` | `wil42/playground (:8888)` | Bonus (via Argo CD) | Web app deployed and kept in sync from `iot/gitops` |

## Requirements

- Ubuntu with Part 3 already running (`k3d-iot` cluster and `argocd` namespace).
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
  - `gitops/service.yaml`: `wil42/playground` Service (port `8888`).
- `scripts/install.sh`: Installs Bonus dependencies on Ubuntu.
- `scripts/deploy.py`: Runs the full setup.
- `scripts/iot_deploy/`: Internal deployment modules.
- `tests/`: Unit tests for `scripts/iot_deploy/`.

## Installation

From the `bonus/` directory, install the dependencies (Ubuntu):

```bash
bash scripts/install.sh
```

Then deploy Bonus:

```bash
python3 scripts/deploy.py
```

The first run takes several minutes while GitLab starts. Make sure local port `8180` is free. You can run the script again safely; existing resources are skipped.

## Verification

Check pods:

```bash
kubectl get pods -n gitlab
kubectl get pods -n bonus-dev
```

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

```bash
kubectl port-forward -n bonus-dev svc/wil-playground-service 8888:8888
```

In another terminal:

```bash
curl http://localhost:8888/
```

Expected response:

```json
{"status":"ok","message":"v2"}
```

### Local GitLab

```bash
kubectl port-forward -n gitlab svc/gitlab-webservice-default 8180:8181
```

Open `http://127.0.0.1:8180` in a browser (username: `root`).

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

To test automatic updates, edit `deployment.yaml` in `iot/gitops` on branch `main`:

```yaml
image: wil42/playground:v2
```

change it to:

```yaml
image: wil42/playground:v1
```

Commit the change. Argo CD detects it and updates `bonus-dev` automatically. No manual `kubectl apply` is required.

## Tests

```bash
PYTHONPATH=scripts pytest
```

## Cleanup

Remove only Bonus resources:

```bash
kubectl delete application bonus-playground -n argocd
kubectl delete secret argocd-gitlab-repo -n argocd
kubectl delete namespace bonus-dev gitlab
```

Or remove the entire cluster:

```bash
k3d cluster delete iot
```
