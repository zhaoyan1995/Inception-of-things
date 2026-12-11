from iot_deploy.commands import run_command
from iot_deploy.config import GITLAB_NAMESPACE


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
