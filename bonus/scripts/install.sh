#!/usr/bin/env bash

set -euo pipefail

echo "=== IoT Bonus: Installing dependencies ==="

source /etc/os-release
if [[ "$ID" != "ubuntu" ]]; then
    echo "Error: This script requires Ubuntu." >&2
    exit 1
fi

echo "Installing required Ubuntu packages..."
sudo apt-get update
sudo apt-get install -y \
    curl \
    git \
    jq \
    openssl \
    python3 \
    python3-pytest

if ! command -v helm >/dev/null 2>&1; then
    echo "Installing Helm..."
    curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
else
    echo "Helm is already installed."
fi

if ! docker port k3d-iot-serverlb 2>/dev/null | grep -q "8889/tcp"; then
    echo "Adding port 8889 to k3d cluster 'iot'..."
    k3d cluster edit iot --port-add "8889:8889@loadbalancer"
    k3d kubeconfig merge iot --kubeconfig-switch-context
    echo "Port 8889 added and kubeconfig updated."
else
    echo "Port 8889 is already exposed on k3d-iot-serverlb."
fi

echo "=== Verifying installations ==="
python3 --version
helm version --short
jq --version

echo "=== Bonus installation completed successfully ==="
