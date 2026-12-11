import base64
from pathlib import Path
from iot_deploy.commands import run_command
from iot_deploy.config import GITLAB_NAMESPACE

def check_cluster()  -> None:
    """Verify that the Kubernetes cluster is accessible."""
    try:
        run_command(
            ["kubectl", "cluster-info"],
            timeout=30,
        )
    except RuntimeError as exc:
        raise RuntimeError("Kubernetes cluster is not accessible.") from exc

def ensure_namespace(namespace: str) -> None:
    """Ensure a Kubernetes namespace exists without failing if it already exists."""
    manifest = run_command(
        ["kubectl", "create", "namespace", namespace, "--dry-run=client", "-o", "yaml"],
        timeout=30,
    )

    run_command(
        ["kubectl", "apply", "-f", "-"],
        input_text=manifest,
        timeout=30,
    )

def apply_manifest(manifest_path: Path, timeout: int = 60) -> None:
    """Apply a Kubernetes YAML manifest file to the cluster."""
    if not manifest_path.is_file():
        raise FileNotFoundError("Incorrect file path!")
    path_str = str(manifest_path)
    run_command(
        ["kubectl", "apply", "-f", path_str],
        timeout=timeout,
    )

def wait_rollout(resource: str, namespace: str = GITLAB_NAMESPACE, timeout: int = 300) -> None:
    """Wait until a Deployment or Statefulset is ready"""
    run_command(
        ["kubectl", "rollout", "status", resource, "-n", namespace, f"--timeout={timeout}s"],
        timeout=timeout + 30,
    )

def exec_in_pod(
    pod: str,
    command: list[str],
    *,
    namespace: str = GITLAB_NAMESPACE,
    container: str | None = None,
    timeout: int = 60,
) -> str:
    """Run a command inside a Kubernetes Pod and return its stdout."""
    if not command:
        raise ValueError("Pod command cannot be empty.")

    args = ["kubectl", "exec", "-n", namespace]
    
    if container is not None:
        args.extend(["-c", container])

    args.extend([pod, "--", *command])
    return run_command(args, timeout=timeout)

def secret_exists(secret_name: str, namespace: str = GITLAB_NAMESPACE) -> bool:
    """Return True if the Secret exists, False if it is missing."""
    try:
        result = run_command(
            ["kubectl", "get", "secret", secret_name, "-n", namespace, "--ignore-not-found", "-o", "name"],
            timeout=30,
        )
    except RuntimeError as exc:
        raise RuntimeError(f"Could not query Secret: {secret_name}") from exc

    secret = result.strip()
    if secret == f"secret/{secret_name}":
        return True
    elif secret == "":
        return False
    else:
        raise RuntimeError(f"Unexpected Secret lookup result:{result}")

def get_secret_field(secret_name: str, field: str, namespace: str = GITLAB_NAMESPACE) -> str:
    """Read and base64-decode a field from a Kubernetes Secret."""
    try:
        result =  run_command(
            ["kubectl", "get", "secret", secret_name, "-n", namespace, "-o", f"jsonpath={{.data.{field}}}"],
            timeout=30,
            sensitive=True,
        )
        encoded = result.strip()
    except RuntimeError as exc:
        raise RuntimeError(f"Failed to read Secret '{secret_name}' field '{field}'."
        ) from exc

    if not encoded:
        raise RuntimeError(f"Secret '{secret_name}' has no '{field}' field.")

    decoded = base64.b64decode(encoded).decode("utf-8")

    if not decoded:
        raise RuntimeError("decoded content is empty!")
    return decoded
