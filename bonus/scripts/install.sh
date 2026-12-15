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

echo "=== Verifying installations ==="
python3 --version
helm version --short
jq --version

echo "=== Bonus installation completed successfully ==="
