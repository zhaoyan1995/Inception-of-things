import sys

from iot_deploy.argocd import (
        deploy_argocd_application, 
        get_application_status,
        ensure_argocd_repo_secret,
        wait_for_application_sync,
)    
from iot_deploy.commands import check_tools
from iot_deploy.config import GITLAB_NAMESPACE, REQUIRED_TOOLS
from iot_deploy.garage import configure_garage_storage
from iot_deploy.gitlab_api import configure_gitlab_api
from iot_deploy.gitlab_bootstrap import (
    ensure_gitlab_api_token,
    verify_gitlab_api_token,
)
from iot_deploy.gitops import ensure_gitops_repository
from iot_deploy.helm import deploy_garage, deploy_gitlab
from iot_deploy.infra import deploy_infra
from iot_deploy.k8s import (
    check_cluster,
    ensure_namespace,
    ensure_password_secret,
)
from iot_deploy.port_forward import gitlab_port_forward

USE_COLOR = sys.stdout.isatty()
CYAN = "\033[1;36m" if USE_COLOR else ""
BLUE = "\033[1;34m" if USE_COLOR else ""
GREEN = "\033[1;32m" if USE_COLOR else ""
YELLOW = "\033[1;33m" if USE_COLOR else ""
RED = "\033[1;31m" if USE_COLOR else ""
RESET = "\033[0m" if USE_COLOR else ""


def print_banner(title: str) -> None:
    print(f"{CYAN}=== {title} ==={RESET}")


def print_step(step: int, title: str) -> None:
    print(f"\n{BLUE}==> Step {step}: {title}{RESET}")


def print_ok(message: str) -> None:
    print(f"{GREEN}✓ {message}{RESET}")


def main() -> None:
    print_banner("IoT Bonus Deployment")

    print_step(1, "Checking dependencies")
    check_tools(REQUIRED_TOOLS)
    print_ok("All required tools are installed.")

    print_step(2, "Checking Kubernetes cluster")
    check_cluster()
    print_ok("Kubernetes cluster is accessible.")

    print_step(3, "Creating namespaces")
    for ns in ("gitlab", "bonus-dev"):
        ensure_namespace(ns)
    print_ok("Namespaces ready: gitlab, bonus-dev")

    print_step(4, "Ensuring PostgreSQL & Valkey password Secrets")
    ensure_password_secret("gitlab-postgresql-password", GITLAB_NAMESPACE)
    ensure_password_secret("gitlab-valkey-password", GITLAB_NAMESPACE)

    print_step(5, "Deploying PostgreSQL & Valkey")
    deploy_infra()
    print_ok("PostgreSQL & Valkey are ready.")

    print_step(6, "Deploying Garage Helm Chart")
    deploy_garage()
    print_ok("Garage is running.")

    print_step(7, "Configuring Garage buckets, access key, permissions & S3 Secret")
    configure_garage_storage()

    print_step(8, "Deploying GitLab Helm Chart")
    deploy_gitlab()
    print_ok("GitLab workloads are ready.")

    print_step(9, "Initializing GitLab API and GitOps repository")

    ensure_gitlab_api_token()

    with gitlab_port_forward():
        verify_gitlab_api_token()
        configure_gitlab_api()
        ensure_gitops_repository()
    
    print_step(10, "Deploying Argo CD Application")
    ensure_argocd_repo_secret()
    deploy_argocd_application()
    sync_status, health_status = wait_for_application_sync()
    color = GREEN if (sync_status == "Synced" and health_status == "Healthy") else YELLOW
    print(f"{color}Argo CD status: sync={sync_status}, health={health_status}{RESET}")

    print(f"\n{GREEN}=== Deployment completed successfully! ==={RESET}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, TimeoutError, OSError, ValueError) as exc:
        print(
            f"\n{RED}✗ Deployment failed: {exc}{RESET}",
            file=sys.stderr,
        )
        sys.exit(1)


