#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== IoT Bonus Deployment ==="

echo "Checking dependencies..."

for cmd in docker k3d kubectl helm jq openssl git awk; do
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

echo "=== Deploying Valkey ==="

kubectl apply -f "$SCRIPT_DIR/../confs/valkey.yaml"

kubectl rollout status statefulset/gitlab-valkey \
    -n gitlab \
    --timeout=300s

echo "=== Verifying Valkey ==="

valkey_response=$(kubectl exec -n gitlab gitlab-valkey-0 -- \
    sh -c 'REDISCLI_AUTH="$VALKEY_PASSWORD" redis-cli PING')

if [[ "$valkey_response" == "PONG" ]]; then
    echo "Valkey connection verified."
else
    echo "ERROR: Valkey returned an unexpected response." >&2
    exit 1
fi

echo "=== Preparing Garage Helm Chart ==="

GARAGE_SOURCE_DIR="$(mktemp -d)"

trap 'rm -rf -- "$GARAGE_SOURCE_DIR"' EXIT

git clone --depth 1 --branch v2.4.1 \
    https://git.deuxfleurs.fr/Deuxfleurs/garage.git \
    "$GARAGE_SOURCE_DIR"

GARAGE_CHART="$GARAGE_SOURCE_DIR/script/helm/garage"

# Check the Chart version of Garage
CHART_VERSION=$(helm show chart "$GARAGE_CHART" \
    | awk '/^version:/ {print $2}')

if [[ "$CHART_VERSION" != "0.10.2" ]]; then
    echo "ERROR: Unexpected Garage Chart version: $CHART_VERSION" >&2
    exit 1
fi

echo "Garage Chart version verified: $CHART_VERSION"

echo "=== Validating Garage Chart ==="

helm lint "$GARAGE_CHART" \
    -f "$SCRIPT_DIR/../confs/garage-values.yaml"

echo "=== Deploying Garage ==="

helm upgrade --install garage "$GARAGE_CHART" \
    --namespace gitlab \
    --values "$SCRIPT_DIR/../confs/garage-values.yaml" \
    --wait \
    --timeout 5m

echo "=== Verifying Garage ==="

kubectl rollout status statefulset/garage \
    -n gitlab \
    --timeout=300s

# Ensure a Garage S3 Bucket exists without recreating it.
ensure_bucket() {
    local bucket_name="$1"
    local bucket_list

    echo "Checking Garage Bucket: $bucket_name"

    if ! bucket_list=$(kubectl exec -n gitlab -c garage garage-0 -- \
         /garage bucket list); then
         echo "ERROR: Failed to list Garage Buckets." >&2
         return 1
    fi
  
    if printf '%s\n' "$bucket_list" |
        awk -v name="$bucket_name" \
        '$3 == name { found=1 } END { exit !found }'; then

        echo "Bucket already exists: $bucket_name"

    else
        echo "Creating Garage Bucket: $bucket_name"
	kubectl exec -n gitlab -c garage garage-0 -- \
            /garage bucket create "$bucket_name"

        kubectl exec -n gitlab -c garage garage-0 -- \
        /garage bucket info "$bucket_name" >/dev/null

        echo "Bucket created and verified: $bucket_name"
    fi
}

echo "=== Ensuring Garage Buckets ==="

for bucket in \
    gitlab-artifacts \
    git-lfs \
    gitlab-uploads \
    gitlab-packages \
    gitlab-mr-diffs \
    gitlab-terraform-state \
    gitlab-ci-secure-files \
    gitlab-backups \
    tmp; do

    ensure_bucket "$bucket"

done

# Ensure acces key exists without recreating it.

ensure_access_key() {
    local key_name="$1"
    local key_list

    echo "Checking Garage Access Key: $key_name"

    if ! key_list=$(kubectl exec -n gitlab -c garage garage-0 -- \
        /garage key list); then
        echo "ERROR: Failed to list Garage Access Keys." >&2
        return 1
    fi

# Check whether the Access Key already exists.
    if printf '%s\n' "$key_list" |
        awk -v name="$key_name" \
        '$3 == name { found=1 } END { exit !found }'; then

        echo "Key already exists: $key_name"

    else
        echo "Creating Garage Key: $key_name"

	kubectl exec -n gitlab -c garage garage-0 -- \
            /garage key create "$key_name" >/dev/null
     fi

     if ! kubectl exec -n gitlab -c garage garage-0 -- \
        /garage key info "$key_name" >/dev/null; then
        echo "ERROR: Failed to verify Garage Key: $key_name" >&2
        return 1
     fi
}

echo "=== Ensuring Garage Access Key ==="

ensure_access_key "gitlab-storage"

# Ensure an Access Key has RWO permissions on a Garage Bucket.
ensure_bucket_permission() {
    local bucket_name="$1"
    local key_name="$2"
    local key_info

    echo "Checking permissions: $key_name -> $bucket_name"

    # 1. Retrieve Key information.
    if ! key_info=$(kubectl exec -n gitlab -c garage garage-0 -- \
        /garage key info "$key_name"); then

        echo "ERROR: Failed to get Key information: $key_name" >&2
        return 1
    fi

    # 2. Check whether RWO permissions already exist.
    if printf '%s\n' "$key_info" |
        awk -v name="$bucket_name" \
            '$3 == name && $1 == "RWO" { found=1 } END { exit !found }'; then

        echo "RWO permissions already exist: $bucket_name"

    else
        echo "Granting RWO permissions: $key_name -> $bucket_name"

        kubectl exec -n gitlab -c garage garage-0 -- \
            /garage bucket allow \
            --read --write --owner \
            "$bucket_name" \
            --key "$key_name"
    fi
}

echo "=== Ensuring Garage Buckets and Permissions ==="

for bucket in \
    gitlab-artifacts \
    git-lfs \
    gitlab-uploads \
    gitlab-packages \
    gitlab-mr-diffs \
    gitlab-terraform-state \
    gitlab-ci-secure-files \
    gitlab-backups \
    tmp; do

    ensure_bucket "$bucket"

    ensure_bucket_permission "$bucket" "gitlab-storage"

done





