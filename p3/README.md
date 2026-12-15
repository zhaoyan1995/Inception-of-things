# Part 3 - K3d and Argo CD

## Overview

This part demonstrates GitOps using K3d, Kubernetes, and Argo CD.

Argo CD watches a public GitHub repository (`helin_iot-gitops`) and deploys `wil42/playground` into the `dev` namespace.

## Architecture

The diagram below shows how GitHub, Argo CD, and the playground app interact inside the K3d cluster (`iot`):

```mermaid
flowchart TD
    GH["GitHub (helin_iot-gitops)"]

    subgraph cluster["K3d Cluster: iot"]
        subgraph ns_argocd["Namespace: argocd"]
            ARGO["Argo CD"]
            APP_CR["playground (Sync Rule)"]
            ARGO --- APP_CR
        end

        subgraph ns_dev["Namespace: dev"]
            APP["wil42/playground (:8888)"]
        end
    end

    GH -- "GitOps (HEAD)" --> ARGO
    APP_CR -- "Auto Sync" --> APP

    classDef ext fill:#f1f5f9,stroke:#64748b,stroke-width:1.5px,color:#0f172a,font-weight:bold
    classDef p3 fill:#dbeafe,stroke:#2563eb,stroke-width:2.5px,color:#1e3a8a,font-weight:bold

    style cluster stroke:#64748b,stroke-width:1.5px,stroke-dasharray:6 4,fill:transparent
    style ns_argocd stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_dev stroke:#94a3b8,stroke-width:1.5px,fill:transparent

    class GH ext
    class ARGO,APP_CR,APP p3
```

| Location / Namespace | Component | Role |
|----------------------|-----------|------|
| External | `GitHub (helin_iot-gitops)` | Public Git repository storing `deployment.yaml` and `service.yaml` |
| `argocd` | `Argo CD` | GitOps controller running in the `k3d-iot` cluster |
| `argocd` | `playground` | Sync rule in Argo CD (polls GitHub every 3 min by default, watches Kubernetes resources in real time) |
| `dev` | `wil42/playground (:8888)` | Web app deployed and kept in sync from GitHub |

## Requirements

- Ubuntu 24.04 virtual machine with `sudo` access.
- Tools: `docker`, `k3d`, `kubectl`, `jq`, `git`, `curl` (installed by `scripts/install.sh`).

## Project Structure

```text
p3/
├── confs/
│   └── application.yaml
├── scripts/
│   ├── deploy.sh
│   └── install.sh
└── README.md
```

- `confs/application.yaml`: Argo CD `Application` syncing `helin_iot-gitops` to `dev`.
- `scripts/install.sh`: Installs Docker, K3d, `kubectl`, and `jq` on Ubuntu.
- `scripts/deploy.sh`: Creates the K3d cluster, installs Argo CD, and deploys the application.

## Installation

From the `p3/` directory, install the dependencies (Ubuntu):

```bash
bash scripts/install.sh
```

If your user was added to the `docker` group, log out and log back in before continuing.

Then deploy the cluster, Argo CD, and playground app:

```bash
bash scripts/deploy.sh
```

## Verification

Check cluster and namespaces:

```bash
kubectl get nodes
kubectl get namespaces
```

Check Argo CD:

```bash
kubectl get applications -n argocd
```

Expected status:

```text
playground   Synced   Healthy
```

Check pods:

```bash
kubectl get pods -n dev
```

## Access the Services

Forward the application port:

```bash
kubectl port-forward -n dev svc/wil-playground-service 8888:8888
```

In another terminal:

```bash
curl http://localhost:8888/
```

Expected response:

```json
{"status":"ok","message":"v2"}
```

## GitOps

Argo CD syncs from:

```text
https://github.com/zhaoyan1995/helin_iot-gitops.git
```

To test automatic updates, edit `deployment.yaml` in the repository:

```yaml
image: wil42/playground:v1
```

change it to:

```yaml
image: wil42/playground:v2
```

Commit and push:

```bash
git add deployment.yaml
git commit -m "Upgrade playground to v2"
git push
```

Argo CD detects the change and updates `dev` automatically. No manual `kubectl apply` is required.

## Cleanup

Remove only the playground application and `dev` namespace:

```bash
kubectl delete application playground -n argocd
kubectl delete namespace dev
```

Or remove the entire cluster:

```bash
k3d cluster delete iot
```
