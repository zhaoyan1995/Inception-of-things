# Part 2 - K3s and Three Web Applications

## Overview

This part deploys three Nginx web applications on a single K3s node managed by Vagrant and VirtualBox.

Traefik routes incoming HTTP requests to different applications based on the HTTP `Host` header (`app1.com`, `app2.com`, or any other hostname).

## Architecture

The diagram below shows how Traefik routes incoming HTTP requests to the three applications inside the K3s cluster on `helinS` (`192.168.56.110`):

```mermaid
flowchart TD
    REQ["HTTP Request (192.168.56.110)"]

    subgraph vm["VM: helinS (K3s Server - 192.168.56.110)"]
        ING["Traefik Ingress Controller"]
        SVC1["app1-service"]
        SVC2["app2-service"]
        SVC3["app3-service"]
        APP1["App 1 (1 Pod)"]
        APP2["App 2 (3 Pods)"]
        APP3["App 3 (1 Pod)"]

        ING -- "Host: app1.com" --> SVC1 --> APP1
        ING -- "Host: app2.com" --> SVC2 --> APP2
        ING -- "Default / Other Host" --> SVC3 --> APP3
    end

    REQ --> ING

    classDef req fill:#f1f5f9,stroke:#64748b,stroke-width:1.5px,color:#0f172a
    classDef ing fill:#e0e7ff,stroke:#4f46e5,stroke-width:2px,color:#312e81,font-weight:bold
    classDef app fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a,font-weight:bold
    classDef svc fill:#eff6ff,stroke:#3b82f6,stroke-width:1.5px,color:#1e3a8a
    style vm stroke:#94a3b8,stroke-width:1.5px,fill:transparent

    class REQ req
    class ING ing
    class SVC1,SVC2,SVC3 svc
    class APP1,APP2,APP3 app
```

| Hostname | Ingress | Service | Deployment | Replicas |
|----------|---------|---------|------------|----------|
| `app1.com` | `apps-ingress` | `app1-service` | `app1` | 1 |
| `app2.com` | `apps-ingress` | `app2-service` | `app2` | 3 |
| Any other hostname | `default-ingress` | `app3-service` | `app3` | 1 |

VM specs: `helinS` (`bento/ubuntu-24.04`, IP `192.168.56.110`, 1 CPU, 1024 MB RAM).

## Requirements

- Host tools installed: `git`, `vagrant`, `virtualbox` (tested with Vagrant 2.4.9, VirtualBox 7.2.22).
- `x86_64` host with hardware virtualization enabled and sufficient RAM/disk space.
- Do not run Part 1 and Part 2 at the same time (both use `192.168.56.110`).

## Project Structure

```text
p2/
├── Vagrantfile
├── confs/
│   ├── app1-configmap.yaml
│   ├── app1-deployment.yaml
│   ├── app1-service.yaml
│   ├── app2-configmap.yaml
│   ├── app2-deployment.yaml
│   ├── app2-service.yaml
│   ├── app3-configmap.yaml
│   ├── app3-deployment.yaml
│   ├── app3-service.yaml
│   ├── ingress.yaml
│   └── default-ingress.yaml
├── scripts/
│   ├── install_server.sh
│   └── deploy_apps.sh
└── README.md
```

- `Vagrantfile`: Defines the `helinS` VM (`192.168.56.110`) and runs the provisioning scripts.
- `confs/`: Kubernetes manifests for the three applications and Traefik Ingress routing.
  - `app{1,2,3}-configmap.yaml`: HTML content mounted into each Nginx container.
  - `app{1,2,3}-deployment.yaml`: Nginx Deployments (`app1`: 1 replica, `app2`: 3 replicas, `app3`: 1 replica).
  - `app{1,2,3}-service.yaml`: ClusterIP Services exposing each Deployment.
  - `ingress.yaml`: Routes `app1.com` and `app2.com` via `apps-ingress`.
  - `default-ingress.yaml`: Routes all other hostnames to `app3-service`.
- `scripts/install_server.sh`: Installs and starts K3s Server on `192.168.56.110`.
- `scripts/deploy_apps.sh`: Waits for Kubernetes API and applies all manifests in `confs/`.

## Installation

From the `p2/` directory:

```bash
vagrant up --provider=virtualbox
```

Check VM status and connect via SSH:

```bash
vagrant status
vagrant ssh helinS
```

Expected status:

```text
helinS    running (virtualbox)
```

## Verification

Run the following commands inside `helinS`:

Check node and workloads:

```bash
sudo k3s kubectl get nodes -o wide
sudo k3s kubectl get deployments,pods,services,ingress
```

Expected Deployments:

```text
NAME   READY
app1   1/1
app2   3/3
app3   1/1
```

Expected Ingress resources: `apps-ingress` and `default-ingress`.

## Access the Services

Test hostname-based routing from inside `helinS` (or from the host) using the HTTP `Host` header:

### App 1

```bash
curl -H "Host: app1.com" http://192.168.56.110
```

Expected response:

```html
<h1>Hello from App 1</h1>
```

### App 2

```bash
curl -H "Host: app2.com" http://192.168.56.110
```

Expected response:

```html
<h1>Hello from App 2</h1>
```

### Default Application (App 3)

```bash
curl -H "Host: unknown.com" http://192.168.56.110
```

Expected response:

```html
<h1>Hello from App 3</h1>
```

All three apps share IP `192.168.56.110`; Traefik inspects the `Host` header to forward each request to the matching Service without needing DNS changes.

## Cleanup

Stop the VM without deleting data:

```bash
vagrant halt
```

Remove the VM completely:

```bash
vagrant destroy helinS
```

To reapply manifest or script changes without recreating the VM:

```bash
vagrant provision
```
