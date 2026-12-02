#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== IoT Bonus Deployment ==="

echo "Checking dependencies..."

for cmd in docker k3d kubectl helm jq openssl; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "Error: $cmd is not installed." >&2
        exit 1
    fi
done

echo "=== Checking Kubernetes cluster ==="

if ! kubectl cluster-info >/dev/null 2>&1; then
    echo "ERROR: Kubernetes cluster is not accessible." >&2
    exit 1
fi

# Ensure a Kubernetes password Secret exists without overwriting it.
ensure_secret() {
    local secret_name="$1"
    local namespace="gitlab"
    local password_value
    local password
    local error_message

    echo "Checking Secret: $secret_name"

    # Check that the Kubernetes API is accessible.
    kubectl get namespace "$namespace" >/dev/null

    if kubectl get secret "$secret_name" -n "$namespace" >/dev/null 2>&1; then
        echo "Secret exists: $secret_name"
    else
        # Check if the Secret is really missing.
        if kubectl get secret "$secret_name" -n "$namespace" \
            --ignore-not-found -o name | grep -Fxq "secret/$secret_name"; then
            echo "Secret exists: $secret_name"
        else
            # A separate query must succeed before we treat absence as NotFound.
            local result
            result=$(kubectl get secret "$secret_name" \
                -n "$namespace" --ignore-not-found -o name) || {
                echo "ERROR: Could not query Secret: $secret_name" >&2
                return 1
            }

            if [[ -z "$result" ]]; then
                echo "Creating Secret: $secret_name"

                password=$(openssl rand -hex 24)

                # Do not expose password through --from-literal arguments.
                kubectl create secret generic "$secret_name" \
                    -n "$namespace" \
                    --from-file=password=<(printf '%s' "$password") \
                    --dry-run=client -o yaml |
                    kubectl create -f -
            else
                echo "ERROR: Unexpected Secret lookup result." >&2
                return 1
            fi
        fi
    fi

    # Verify the password field after either finding or creating the Secret.
    password_value=$(kubectl get secret "$secret_name" \
        -n "$namespace" \
        -o jsonpath='{.data.password}')

    if [[ -z "$password_value" ]]; then
        echo "ERROR: Secret $secret_name has no password." >&2
        return 1
    fi

    echo "Secret password field verified: $secret_name"
}

echo "=== Creating namespaces ==="

for ns in gitlab bonus-dev; do
    kubectl create namespace "$ns" \
        --dry-run=client -o yaml |
        kubectl apply -f -
done

ensure_secret "gitlab-postgresql-password"

ensure_secret "gitlab-valkey-password"


echo "=== Deploying PostgreSQL ==="

kubectl apply -f "$SCRIPT_DIR/../confs/postgresql.yaml"

kubectl rollout status statefulset/gitlab-postgresql \
    -n gitlab \
    --timeout=300s

echo "=== Verifying PostgreSQL ==="

if kubectl exec -n gitlab gitlab-postgresql-0 -- \
    psql -U gitlab -d gitlabhq_production -c "SELECT 1;" \
    >/dev/null; then

    echo "PostgreSQL connection verified."

else
    echo "ERROR: PostgreSQL SQL verification failed." >&2
    exit 1
fi
