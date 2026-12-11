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
