# Part 3 - K3d and Argo CD

## Overview

This part demonstrates GitOps using K3d, Kubernetes, and Argo CD.

Argo CD watches a public GitHub repository (`helin_iot-gitops`) and deploys `wil42/playground` into the `dev` namespace.

## Architecture

The diagram below shows both the **GitOps sync flow** (GitHub → Argo CD → `dev`) and the **external traffic flow** (`localhost:8888` → K3d load balancer → Kubernetes `LoadBalancer` Service → Pod):

```mermaid
flowchart TD
    GH["GitHub (helin_iot-gitops)"]
    HOST["Host (curl localhost:8888)"]

    subgraph cluster["K3d Cluster: iot (Docker)"]
        LB["k3d-iot-serverlb (-p 8888:8888@loadbalancer)"]

        subgraph node["Node: k3d-iot-server-0 (K3s)"]
            subgraph ns_argocd["Namespace: argocd"]
                ARGO["Argo CD"]
                APP_CR["playground (Sync Rule)"]
                ARGO --- APP_CR
            end

            subgraph ns_dev["Namespace: dev"]
                SVC["wil-playground-service (LoadBalancer :8888)"]
                APP["wil42/playground Pod (:8888)"]
                SVC -- "Endpoints" --> APP
            end
        end
    end

    GH -- "GitOps (HEAD)" --> ARGO
    APP_CR -- "Auto Sync" --> ns_dev
    HOST -- "HTTP :8888" --> LB
    LB -- "Node :8888 (svclb)" --> SVC

    classDef ext fill:#f1f5f9,stroke:#64748b,stroke-width:1.5px,color:#0f172a,font-weight:bold
    classDef p3 fill:#dbeafe,stroke:#2563eb,stroke-width:2.5px,color:#1e3a8a,font-weight:bold
    classDef net fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d,font-weight:bold

    style cluster stroke:#64748b,stroke-width:1.5px,stroke-dasharray:6 4,fill:transparent
    style node stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_argocd stroke:#94a3b8,stroke-width:1.5px,fill:transparent
    style ns_dev stroke:#94a3b8,stroke-width:1.5px,fill:transparent

    class GH,HOST ext
    class ARGO,APP_CR,APP p3
    class LB,SVC net
```

| Location / Namespace | Component | Role |
|----------------------|-----------|------|
| External | `GitHub (helin_iot-gitops)` | Public Git repository storing `deployment.yaml` and `service.yaml` |
| Docker | `k3d-iot-serverlb` | K3d proxy container mapping host port `8888` to the cluster node (`-p "8888:8888@loadbalancer"`) |
| `argocd` | `Argo CD` | GitOps controller running in the `k3d-iot` cluster |
| `argocd` | `playground` | Sync rule in Argo CD (polls GitHub every 3 min by default, watches Kubernetes resources in real time) |
| `dev` | `wil-playground-service` | `LoadBalancer` Service on port `8888` exposing the app and automatically routing to healthy Pods across rollouts |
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
- `scripts/deploy.sh`: Creates the K3d cluster (mapping `8888:8888@loadbalancer`), installs Argo CD, and deploys the application.

## Installation

From the `p3/` directory, install the dependencies (Ubuntu):

```bash
bash scripts/install.sh
```

If your user was added to the `docker` group, activate it in the current shell before continuing (or log out and log back in):

```bash
newgrp docker
```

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

Check pods and service:

```bash
kubectl get pods,svc -n dev
```

`wil-playground-service` should have `TYPE: LoadBalancer` with an assigned `EXTERNAL-IP` on port `8888`.

## Access the Services

### Playground App

Because the K3d cluster maps host port `8888` to the load balancer (`-p "8888:8888@loadbalancer"`) and `wil-playground-service` uses `type: LoadBalancer`, you can access the application directly without `kubectl port-forward`:

```bash
curl http://localhost:8888/
```

Expected response:

```json
{"status":"ok", "message": "v2"}
```

> **Why `LoadBalancer` instead of `kubectl port-forward`?**
> `kubectl port-forward` attaches directly to a single Pod and disconnects whenever Argo CD rolls out a new version. Routing through K3d's load balancer and a Kubernetes `LoadBalancer` Service ensures traffic automatically follows new Pods with no manual reconnection.

### Argo CD UI

Forward the Argo CD server port from the K3d cluster to the VM:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
```

Open `https://localhost:8080` in a browser (username: `admin`, accept the self-signed certificate). If opening from the host machine's browser instead of inside the VM, forward port `8080` over SSH first:

```bash
ssh -N -p <ssh-port> -L 8080:127.0.0.1:8080 <user>@<vm-host>
```

Get the initial `admin` password:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath='{.data.password}' | base64 -d; echo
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
