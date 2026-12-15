# Part 1 - K3s and Vagrant

## Overview

This part sets up a lightweight two-node Kubernetes cluster using K3s, Vagrant, and VirtualBox.

Vagrant provisions two Ubuntu virtual machines on a private network: one K3s Server (Control Plane) and one K3s Worker (Agent) joined automatically via a node token.

## Architecture

The diagram below shows how the host provisions and connects the two K3s nodes over a VirtualBox private network:

```mermaid
flowchart TD
    HOST["Host Machine (Vagrant / VirtualBox)"]

    subgraph vnet["VirtualBox Private Network (192.168.56.0/24)"]
        SERVER["helinS - K3s Server (192.168.56.110)"]
        WORKER["helinSW - K3s Worker (192.168.56.111)"]
        WORKER -- "Join via Node Token (:6443)" --> SERVER
    end

    HOST --> SERVER
    HOST --> WORKER

    classDef host fill:#f1f5f9,stroke:#64748b,stroke-width:1.5px,color:#0f172a
    classDef node fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a8a,font-weight:bold
    style vnet stroke:#94a3b8,stroke-width:1.5px,fill:transparent

    class HOST host
    class SERVER,WORKER node
```

| VM / Hostname | K3s Role | IP Address | OS | Resources |
|---------------|----------|------------|----|-----------|
| `helinS` | Server (Control Plane) | `192.168.56.110` | Ubuntu 24.04 | 1 CPU, 1024 MB RAM |
| `helinSW` | Worker (Agent) | `192.168.56.111` | Ubuntu 24.04 | 1 CPU, 1024 MB RAM |

## Requirements

- Host tools installed: `git`, `vagrant`, `virtualbox` (tested with Vagrant 2.4.9, VirtualBox 7.2.22).
- `x86_64` host with hardware virtualization enabled and sufficient RAM/disk space.
- Do not run Part 1 and Part 2 at the same time (both use `192.168.56.110`).

## Project Structure

```text
p1/
├── Vagrantfile
├── scripts/
│   ├── install_server.sh
│   └── install_worker.sh
└── README.md
```

- `Vagrantfile`: Defines `helinS` and `helinSW` VMs, private IPs, resources, and provisioning scripts.
- `scripts/install_server.sh`: Installs K3s Server, waits for the API, and writes the node token to `/vagrant/.secrets/node-token`.
- `scripts/install_worker.sh`: Waits for the shared token, installs K3s Agent, joins the server, and deletes the temporary token.

## Installation

From the `p1/` directory:

```bash
vagrant up --provider=virtualbox
```

Check VM status:

```bash
vagrant status
```

Expected output:

```text
helinS     running (virtualbox)
helinSW    running (virtualbox)
```

Connect to either VM with SSH:

```bash
vagrant ssh helinS
vagrant ssh helinSW
```

## Verification

### Kubernetes Nodes

On `helinS`:

```bash
sudo k3s kubectl get nodes -o wide
```

Expected output:

```text
NAME      STATUS   ROLES           INTERNAL-IP
helins    Ready    control-plane   192.168.56.110
helinsw   Ready    <none>          192.168.56.111
```

### Network and Services

Check private IP and connectivity on each VM:

```bash
ip -br addr
ping -c 3 192.168.56.111   # from helinS
ping -c 3 192.168.56.110   # from helinSW
```

Check K3s systemd services:

```bash
sudo systemctl status k3s        # on helinS
sudo systemctl status k3s-agent  # on helinSW
```

## Token Management

- K3s stores the cluster join token on `helinS` at `/var/lib/rancher/k3s/server/node-token`.
- During provisioning, `install_server.sh` temporarily copies it to `/vagrant/.secrets/node-token` so `helinSW` can authenticate against `https://192.168.56.110:6443`.
- Once `helinSW` joins, `install_worker.sh` removes the temporary file. Keep `.secrets/` in `.gitignore` and never commit the token.

## Cleanup

Stop both VMs without deleting data:

```bash
vagrant halt
```

Remove both VMs completely:

```bash
vagrant destroy
```
