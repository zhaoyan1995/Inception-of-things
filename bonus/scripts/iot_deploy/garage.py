import base64
import json

from iot_deploy.commands import run_command
from iot_deploy.config import GARAGE_BUCKETS, GARAGE_KEY_NAME, GITLAB_NAMESPACE


def has_bucket(output: str, bucket_name: str) -> bool:
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] == bucket_name:
            return True
    return False


def has_rwo_permission(output: str, bucket_name: str) -> bool:
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "RWO" and parts[2] == bucket_name:
            return True
    return False


def build_s3_config(creds: dict[str, str]) -> str:
    key_id = creds.get("access_key_id", "")
    secret_key = creds.get("secret_access_key", "")

    if key_id == "" or secret_key == "":
        raise RuntimeError("Garage S3 credentials are incomplete.")
    lines = [
        "provider: AWS",
        "region: garage",
        f"aws_access_key_id: {key_id}",
        f"aws_secret_access_key: {secret_key}",
        "endpoint: http://garage.gitlab.svc.cluster.local:3900",
        "path_style: true",
    ]
    return "\n".join(lines)


def parse_garage_credentials(output: str) -> dict[str, str]:
    access_key_id = ""
    secret_access_key = ""

    for line in output.splitlines():
        if line.startswith("Key ID:"):
            access_key_id = line.split(":", 1)[1].strip()
        elif line.startswith("Secret key:"):
            secret_access_key = line.split(":", 1)[1].strip()

    if access_key_id == "" or secret_access_key == "":
        raise RuntimeError("Garage S3 credentials are incomplete.")

    return {
        "access_key_id": access_key_id,
        "secret_access_key": secret_access_key,
    }


def garage_command(*args: str) -> list[str]:
    """Build a Garage CLI command executed inside the Kubernetes pod."""
    return [
        "kubectl",
        "exec",
        "-n",
        GITLAB_NAMESPACE,
        "-c",
        "garage",
        "garage-0",
        "--",
        "/garage",
        *args,
    ]


def ensure_bucket(bucket_name: str) -> None:
    """Ensure a Garage bucket exists, creating and verifying it if necessary."""
    print(f"Checking Garage Bucket: {bucket_name}")

    # 1. List existing buckets
    try:
        bucket_list = run_command(
            garage_command("bucket", "list"),
            timeout=60,
        )
    except RuntimeError as exc:
        raise RuntimeError("Failed to list Garage Buckets.") from exc

    # 2. Skip creation if the bucket already exists
    if has_bucket(bucket_list, bucket_name):
        print(f"Bucket already exists: {bucket_name}")
        return

    # 3. Create the missing bucket
    print(f"Creating Garage Bucket: {bucket_name}")

    run_command(
        garage_command("bucket", "create", bucket_name),
        timeout=60,
    )

    # 4. Verify the bucket was created successfully
    run_command(
        garage_command("bucket", "info", bucket_name),
        timeout=60,
    )

    print(f"Bucket created and verified: {bucket_name}")


def has_access_key(output: str, key_name: str) -> bool:
    """Check whether an access key exists in Garage CLI output."""
    for line in output.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] == key_name:
            return True
    return False


def ensure_access_key(key_name: str) -> None:
    """Ensure a Garage access key exists and can be retrieved."""
    print(f"Checking Garage Access Key: {key_name}")

    try:
        key_list = run_command(
            garage_command("key", "list"),
            timeout=60,
        )
    except (RuntimeError, TimeoutError) as exc:
        raise RuntimeError("Failed to list Garage Access Keys.") from exc

    if has_access_key(key_list, key_name):
        print(f"Key already exists: {key_name}")
    else:
        print(f"Creating Garage Key: {key_name}")
        run_command(
            garage_command("key", "create", key_name),
            timeout=60,
        )

    try:
        run_command(
            garage_command("key", "info", key_name),
            timeout=60,
        )
    except (RuntimeError, TimeoutError) as exc:
        raise RuntimeError(f"Failed to verify Garage Key: {key_name}") from exc


def ensure_bucket_permission(bucket_name: str, key_name: str) -> None:
    """Ensure an access key has read, write, and owner permissions."""
    print(f"Checking permissions: {key_name} -> {bucket_name}")

    try:
        key_info = run_command(
            garage_command("key", "info", key_name),
            timeout=60,
        )
    except (RuntimeError, TimeoutError) as exc:
        raise RuntimeError(f"Failed to get Key information: {key_name}") from exc

    if has_rwo_permission(key_info, bucket_name):
        print(f"RWO permissions already exist: {bucket_name}")
        return

    print(f"Granting RWO permissions: {key_name} -> {bucket_name}")

    run_command(
        garage_command(
            "bucket",
            "allow",
            "--read",
            "--write",
            "--owner",
            bucket_name,
            "--key",
            key_name,
        ),
        timeout=60,
    )


def get_garage_credentials(key_name: str) -> dict[str, str]:
    """Retrieve Garage S3 credentials without logging secrets."""
    print("Retrieving Garage S3 credentials...")

    try:
        output = run_command(
            garage_command("key", "info", "--show-secret", key_name),
            timeout=60,
            sensitive=True,
        )
    except (RuntimeError, TimeoutError) as exc:
        raise RuntimeError("Failed to retrieve Garage credentials.") from exc

    credentials = parse_garage_credentials(output)

    print("Garage S3 credentials retrieved successfully.")
    return credentials


def ensure_object_storage_secret(
    key_name: str = "gitlab-storage",
    secret_name: str = "gitlab-object-storage",
) -> None:
    """Create the GitLab S3 Secret if missing; verify it if present."""

    # Query the Secret. JSON output lets us distinguish NotFound
    # from other Kubernetes errors without hiding failures.
    result = run_command(
        [
            "kubectl",
            "get",
            "secret",
            secret_name,
            "-n",
            GITLAB_NAMESPACE,
            "--ignore-not-found",
            "-o",
            "json",
        ],
        timeout=60,
    )

    if result.strip():
        secret = json.loads(result)
        config_value = secret.get("data", {}).get("config")

        if not config_value:
            raise RuntimeError("Secret is missing the config field.")

        print(f"Object Storage Secret already exists: {secret_name}")
        print("Object Storage Secret config verified.")
        return

    print(f"Object Storage Secret is missing: {secret_name}")

    credentials = get_garage_credentials(key_name)
    s3_config = build_s3_config(credentials) + "\n"

    # Kubernetes Secret.data requires base64-encoded values.
    encoded_config = base64.b64encode(s3_config.encode("utf-8")).decode("ascii")

    secret_manifest = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {
            "name": secret_name,
            "namespace": GITLAB_NAMESPACE,
        },
        "type": "Opaque",
        "data": {
            "config": encoded_config,
        },
    }

    print("Creating GitLab Object Storage Secret...")

    run_command(
        ["kubectl", "create", "-f", "-"],
        input_text=json.dumps(secret_manifest),
        timeout=60,
        sensitive=True,
    )
    
    # Verify that the newly created Secret contains config.
    try:
        created_config = run_command(
            [
                "kubectl",
                "get",
                "secret",
                secret_name,
                "-n",
                GITLAB_NAMESPACE,
                "-o",
                "jsonpath={.data.config}",
            ],
            timeout=60,
            sensitive=True,
        )
    except (RuntimeError, TimeoutError) as exc:
        raise RuntimeError(
            "Failed to verify created Secret."
        ) from exc

    if not created_config.strip():
        raise RuntimeError(
            "Created Secret has no config field."
        )

    print("GitLab Object Storage Secret created.")


def configure_garage_storage() -> None:
    """Configure Garage buckets, access key, permissions, and S3 Secret."""
    print("=== Ensuring Garage Buckets ===")

    # First pass: create all required buckets.
    for bucket_name in GARAGE_BUCKETS:
        ensure_bucket(bucket_name)

    print("=== Ensuring Garage Access Key ===")
    ensure_access_key(GARAGE_KEY_NAME)

    print("=== Ensuring Garage Buckets and Permissions ===")

    # Second pass: verify buckets and grant RWO permissions.
    for bucket_name in GARAGE_BUCKETS:
        ensure_bucket(bucket_name)
        ensure_bucket_permission(bucket_name, GARAGE_KEY_NAME)

    print("=== Ensuring GitLab Object Storage Secret ===")
    ensure_object_storage_secret(
        key_name=GARAGE_KEY_NAME,
        secret_name="gitlab-object-storage",
    )

    print("Garage storage configuration completed.")
