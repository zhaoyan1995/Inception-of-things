import json
from iot_deploy.commands import run_command
from iot_deploy.k8s import apply_manifest
from iot_deploy.config import GITLAB_NAMESPACE, CONFS_DIR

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

