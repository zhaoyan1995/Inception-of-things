# Bonus - K3d, GitLab, and Argo CD

## Overview

This part extends Part 3 by running a local GitLab inside the K3d cluster.

Argo CD watches the local GitLab repository (`iot/gitops`) and deploys `wil42/playground` into the `bonus-dev` namespace.

## Architecture

All components run inside the K3d cluster (`k3d-iot`) created by **Part 3**:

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

| Part | Script | What It Starts |
|------|--------|----------------|
| **Part 3** | `p3/scripts/deploy.sh` | **K3d cluster (`k3d-iot`)** and **Argo CD** (`argocd` namespace) |
| **Bonus** | `bonus/scripts/deploy.py` | **`gitlab` namespace** (PostgreSQL, Valkey, Garage, GitLab, `iot/gitops`), **`bonus-playground` App** in `argocd`, and **`bonus-dev` namespace** (`wil42/playground`) |

- **Blue dashed** = started by Part 3; **green solid** = started by Bonus.
- **Cylinders** (`PostgreSQL`, `Valkey`, `Garage S3`) = database, cache, and object storage for GitLab.
- **`GitLab (iot/gitops)`** = local Git repository storing `deployment.yaml` and `service.yaml` on `main`.
- **`bonus-playground`** = sync rule in Argo CD (checks GitLab every 3 minutes by default, and watches Kubernetes resources in real time).
- **`wil42/playground (:8888)`** = the actual web app deployed into `bonus-dev`.

## Requirements

- Part 3 is already running (`k3d-iot` cluster and `argocd` namespace).
- Tools installed: `python3`, `docker`, `k3d`, `kubectl`, `helm`, `jq`, `openssl`, `git`, `awk`, `curl`, `base64`.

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
│   └── iot_deploy/
├── tests/
└── README.md
```

- `confs/`: Kubernetes manifests, Helm values, and initial GitOps files.
- `scripts/deploy.py`: Runs the full setup (namespaces, PostgreSQL, Valkey, Garage, GitLab, `iot/gitops` repo, and Argo CD app).
- `tests/`: Unit tests for `scripts/iot_deploy/`.

## Installation

From the `bonus/` directory:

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
