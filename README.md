# Inception-of-Things (IoT)

## Overview

This repository contains the **Inception-of-Things** project. It introduces Kubernetes step by step, from setting up K3s on virtual machines to running a full local GitOps workflow with K3d, Argo CD, and GitLab.

## Project Guide

| Part | Main Tools | Description | README |
|------|------------|-------------|--------|
| **Part 1** | Vagrant, VirtualBox, K3s | Two Ubuntu VMs (`helinS` and `helinSW`) running a K3s Server + Worker cluster | [p1/README.md](./p1/README.md) |
| **Part 2** | Vagrant, K3s, Traefik | One K3s node running three web apps routed by hostname (`app1.com`, `app2.com`, default) | [p2/README.md](./p2/README.md) |
| **Part 3** | Docker, K3d, Argo CD | Local K3d cluster using Argo CD to sync `wil42/playground` from GitHub | [p3/README.md](./p3/README.md) |
| **Bonus** | K3d, GitLab, Argo CD, Python | Extends Part 3 by running GitLab inside the cluster for local GitOps | [bonus/README.md](./bonus/README.md) |

## Repository Structure

```text
.
├── p1/        # Part 1 - K3s and Vagrant
├── p2/        # Part 2 - K3s and Three Web Applications
├── p3/        # Part 3 - K3d and Argo CD
├── bonus/     # Bonus - K3d, GitLab, and Argo CD
└── README.md
```

## Notes

- **Part 1** and **Part 2** use the same private IP (`192.168.56.110`), so do not run them at the same time.
- **Part 3** sets up the `k3d-iot` cluster and Argo CD.
- **Bonus** builds on top of **Part 3** — run Part 3 first before deploying Bonus.
