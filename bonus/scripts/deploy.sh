#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== IoT Bonus Deployment ==="

echo "Checking dependencies..."

for cmd in docker k3d kubectl helm jq openssl git awk curl base64; do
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

trap '
    rm -rf -- "$GARAGE_SOURCE_DIR"
    if [[ -n "${GITLAB_CHART_DIR:-}" ]]; then
        rm -rf -- "$GITLAB_CHART_DIR"
    fi
' EXIT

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

# Ensure GitLab Object Storage Secret exists without overwriting it.
ensure_object_storage_secret() {
    local secret_name="${1:-gitlab-object-storage}"
    local namespace="gitlab"
    local result
    local config_value

    echo "Checking Object Storage Secret: $secret_name"

    if ! result=$(kubectl get secret "$secret_name" \
        -n "$namespace" \
        --ignore-not-found \
        -o name); then

        echo "ERROR: Failed to query Secret: $secret_name" >&2
        return 1
    fi

    if [[ -n "$result" ]]; then
        echo "Object Storage Secret already exists: $secret_name"

        if ! config_value=$(kubectl get secret "$secret_name" \
            -n "$namespace" \
            -o jsonpath='{.data.config}'); then

            echo "ERROR: Failed to read Object Storage Secret." >&2
            return 1
        fi      

        if [[ -z "$config_value" ]]; then
            echo "ERROR: Secret is missing the config field." >&2
            return 1
        fi

        echo "Object Storage Secret config verified."
        return 0
    fi

    echo "Object Storage Secret is missing: $secret_name"

    # 下一步：生成连接配置并创建 Secret
    local garage_key_info
    local access_key_id
    local secret_access_key

    echo "Retrieving Garage S3 credentials..."

    if ! garage_key_info=$(kubectl exec -n gitlab -c garage garage-0 -- \
        /garage key info --show-secret gitlab-storage); then

        echo "ERROR: Failed to retrieve Garage credentials." >&2
        return 1
    fi

    access_key_id=$(printf '%s\n' "$garage_key_info" |
    awk -F ':' '/^Key ID:/ {
        sub(/^[[:space:]]*/, "", $2)
        print $2
    }')

    secret_access_key=$(printf '%s\n' "$garage_key_info" |
        awk -F ':' '/^Secret key:/ {
            sub(/^[[:space:]]*/, "", $2)
            print $2
        }')

    unset garage_key_info

    if [[ -z "$access_key_id" || -z "$secret_access_key" ]]; then
        echo "ERROR: Garage S3 credentials are incomplete." >&2
        return 1
    fi

    echo "Garage S3 credentials retrieved successfully."

    
    local s3_config

    printf -v s3_config \
        'provider: AWS\nregion: garage\naws_access_key_id: %s\naws_secret_access_key: %s\nendpoint: http://garage.gitlab.svc.cluster.local:3900\npath_style: true' \
        "$access_key_id" \
        "$secret_access_key"

    echo "Creating GitLab Object Storage Secret..."

    if ! kubectl create secret generic "$secret_name" \
        -n "$namespace" \
        --from-file=config=<(printf '%s\n' "$s3_config") \
        --dry-run=client -o yaml |
        kubectl create -f -; then

        echo "ERROR: Failed to create Object Storage Secret." >&2
        return 1
    fi

    # Clear sensitive shell variables once no longer needed.
    unset access_key_id secret_access_key s3_config

    echo "GitLab Object Storage Secret created."

    local created_config

    if ! created_config=$(kubectl get secret "$secret_name" \
       -n "$namespace" \
       -o jsonpath='{.data.config}'); then

       echo "ERROR: Failed to verify created Secret." >&2
       return 1
    fi

    if [[ -z "$created_config" ]]; then
       echo "ERROR: Created Secret has no config field." >&2
    return 1
    fi

    unset created_config
}

echo "=== Preparing GitLab Helm Chart ==="

helm repo add gitlab https://charts.gitlab.io/ --force-update
helm repo update gitlab

GITLAB_CHART_DIR="$(mktemp -d)"

helm pull gitlab/gitlab \
    --version 10.6.3 \
    --untar \
    --untardir "$GITLAB_CHART_DIR"

GITLAB_CHART="$GITLAB_CHART_DIR/gitlab"

echo "=== Validating GitLab Helm Chart ==="

helm lint "$GITLAB_CHART" \
    -f "$SCRIPT_DIR/../confs/gitlab-values.yaml"


echo "=== Deploying GitLab ==="

helm upgrade --install gitlab "$GITLAB_CHART" \
    --namespace gitlab \
    --values "$SCRIPT_DIR/../confs/gitlab-values.yaml" \
    --wait \
    --timeout 15m

echo "=== Verifying GitLab ==="

kubectl rollout status deployment/gitlab-webservice-default \
    -n gitlab --timeout=300s

kubectl rollout status deployment/gitlab-sidekiq-all-in-1-v2 \
    -n gitlab --timeout=300s

kubectl rollout status deployment/gitlab-gitlab-shell \
    -n gitlab --timeout=300s

kubectl rollout status deployment/gitlab-kas \
    -n gitlab --timeout=300s

kubectl rollout status statefulset/gitlab-gitaly \
    -n gitlab --timeout=300s

echo "GitLab workloads are ready."

GITLAB_API_URL="http://127.0.0.1:8180/api/v4"

gitlab_api_get() {
    local endpoint="$1"
    local token

    if ! token=$(kubectl get secret gitlab-api-token \
        -n gitlab \
        -o jsonpath='{.data.token}' | base64 -d); then

        echo "ERROR: Failed to read GitLab API Token." >&2
        return 1
    fi

        local http_status

    if ! http_status=$(
        printf 'header = "PRIVATE-TOKEN: %s"\n' "$token" |
        curl --config - \
            --silent \
            --show-error \
            --output /dev/null \
            --write-out '%{http_code}' \
            "$GITLAB_API_URL/$endpoint"
    ); then
        unset token
        echo "ERROR: GitLab API request failed." >&2
        return 1
    fi

    unset token
    printf '%s\n' "$http_status" 
}

# Send an authenticated POST request to the GitLab API.
gitlab_api_post() {
    local endpoint="$1"
    shift

    local token
    local http_status

    if ! token=$(kubectl get secret gitlab-api-token -n gitlab \
        -o jsonpath='{.data.token}' | base64 -d); then
        echo "ERROR: Failed to read GitLab API Token." >&2
        return 1
    fi

    if [[ -z "$token" ]]; then
        echo "ERROR: GitLab API Token is empty." >&2
        return 1
    fi

    if ! http_status=$(
        printf 'header = "PRIVATE-TOKEN: %s"\n' "$token" |
        curl --config - \
            --silent \
            --show-error \
            --request POST \
            --output /dev/null \
            --write-out '%{http_code}' \
            "$@" \
            "$GITLAB_API_URL/$endpoint"
    ); then
        unset token
        echo "ERROR: GitLab API POST request failed." >&2
        return 1
    fi

    unset token
    printf '%s\n' "$http_status"
}

# Ensure the GitLab Group exists.
ensure_gitlab_group() {
    local group_path="iot"
    local status

    echo "Checking GitLab Group: $group_path"

    if ! status=$(gitlab_api_get "groups/$group_path"); then
        echo "ERROR: Failed to contact GitLab API." >&2
        return 1
    fi

    case "$status" in
        200)
            echo "GitLab Group already exists: $group_path"
            ;;
        404)
            echo "Creating GitLab Group: $group_path"

            local create_status

            if ! create_status=$(gitlab_api_post "groups" \
                --data-urlencode "name=iot" \
                --data-urlencode "path=iot"); then

                echo "ERROR: Failed to create GitLab Group." >&2
                return 1
            fi

            if [[ "$create_status" != "201" ]]; then
                echo "ERROR: Group creation returned HTTP $create_status" >&2
                return 1
            fi

            echo "GitLab Group created: $group_path"

            if ! status=$(gitlab_api_get "groups/$group_path") ||
                [[ "$status" != "200" ]]; then
                echo "ERROR: Failed to verify newly created Group." >&2
                return 1
            fi
            ;;
        401|403)
            echo "ERROR: GitLab Group access denied." >&2
            return 1
            ;;
        *)
            echo "ERROR: Unexpected GitLab API status: $status" >&2
            return 1
            ;;
    esac
}

# Ensure the GitLab GitOps project exists.
ensure_gitlab_project() {
    local project_path="iot%2Fgitops"
    local status

    echo "Checking GitLab project: iot/gitops"

    if ! status=$(gitlab_api_get "projects/$project_path"); then
        echo "ERROR: Failed to contact GitLab API." >&2
        return 1
    fi

    case "$status" in
        200)
            echo "GitLab project already exists: iot/gitops"
            ;;
        404)
            echo "GitLab project does not exist: iot/gitops"
            echo "Project creation is not implemented yet." >&2
            return 1
            ;;
        401|403)
            echo "ERROR: GitLab API authentication or permission denied." >&2
            return 1
            ;;
        *)
            echo "ERROR: Unexpected GitLab API status: $status" >&2
            return 1
            ;;
    esac
}

echo "=== Ensuring GitLab Group ==="
ensure_gitlab_group

echo "=== Ensuring GitLab GitOps Project ==="
ensure_gitlab_project
