import json, time

from iot_deploy.commands import run_command
from iot_deploy.config import CONFS_DIR, GITLAB_NAMESPACE
from iot_deploy.k8s import apply_manifest, create_secret, get_secret_field, secret_exists

def deploy_argocd_application() -> None:
    try:
        run_command(["kubectl", "get", "namespace", "argocd"], timeout=30)
    except RuntimeError as exc:
        raise RuntimeError("Argo CD namespace 'argocd' is not accessible.") from exc
    
    apply_manifest(CONFS_DIR / "application.yaml")
    
    run_command(["kubectl", "get", "application", "bonus-playground", "-n", "argocd"], timeout=30)
  
def get_application_status(app_name: str = "bonus-playground", namespace: str = "argocd") -> tuple[str, str]:
    result = run_command(["kubectl", "get", "application", app_name, "-n", namespace, "-o", "json"], timeout=30)
    
    app = json.loads(result)

    status = app.get("status", {})
    sync_status = status.get("sync", {}).get("status", "Unknown")
    health_status = status.get("health", {}).get("status", "Unknown")
    return sync_status, health_status

def ensure_argocd_repo_secret(
    secret_name: str = "argocd-gitlab-repo",
    namespace: str = "argocd",
    repo_url: str = "http://gitlab-webservice-default.gitlab.svc.cluster.local:8181/iot/gitops.git",
    username: str = "oauth2",
) -> None:
    if secret_exists("argocd-gitlab-repo", "argocd"):
        print(f"secret exists: {secret_name}")
    else:
        print(f"Creating Secret: {secret_name}")
        token = get_secret_field("gitlab-api-token", "token", GITLAB_NAMESPACE)
        create_secret(secret_name, {"type": "git", "url": repo_url, "username": username, "password": token}, namespace, labels={"argocd.argoproj.io/secret-type": "repository"})

def wait_for_application_sync(app_name: str = "bonus-playground", namespace: str = "argocd", timeout: int = 180, interval: int = 5) -> tuple[str, str]:
    deadline = time.monotonic() + timeout
    while True:
        sync_status, health_status = get_application_status(app_name, namespace)
        if sync_status == "Synced" and health_status == "Healthy":
            return sync_status, health_status
        if time.monotonic() >= deadline: 
            raise TimeoutError(f"Argo CD application '{app_name}' not ready after {timeout}s (sync= {sync_status}, health={health_status}),")
        else:
            time.sleep(interval)
