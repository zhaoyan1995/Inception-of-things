from iot_deploy.commands import check_tools
from iot_deploy.config import REQUIRED_TOOLS, GITLAB_NAMESPACE 
from iot_deploy.k8s import check_cluster, ensure_namespace, ensure_password_secret
from iot_deploy.infra import deploy_infra
from iot_deploy.garage import configure_garage_storage
from iot_deploy.helm import deploy_garage, deploy_gitlab
from iot_deploy.gitlab_api import configure_gitlab_api
from iot_deploy.port_forward import gitlab_port_forward

def main() -> None:
    print("=== IoT Bonus Deployment ===")
    print("Step 1: ===Checking dependencies===")
    check_tools(REQUIRED_TOOLS)
    print("All required tools are installed.")

    print("Step 2:===Checking Kubernetes cluster===")
    check_cluster() 

    print("Step 3:===Creating namespaces===")
    for ns in ("gitlab", "bonus-dev"):
        ensure_namespace(ns) 

    print("Step 4:===Ensure a Kubernetes password Secret exists without overwriting it.===")
    ensure_password_secret("gitlab-postgresql-password", GITLAB_NAMESPACE)
    ensure_password_secret("gitlab-valkey-password", GITLAB_NAMESPACE)
 
    print("Step 5:===Deploying PostgreSQL & Valkey===")
    deploy_infra()

    print("Step 6:===Preparing Garage Helm Chart===")
    deploy_garage()

    print("Step 7:===Configure Garage buckets, access key, permissions, and S3 Secret.===")
    configure_garage_storage()

    print("Step 8:===Preparing GitLab Helm Chart===")
    deploy_gitlab()
    print("GitLab workloads are ready!")

    print("Step 9:===Ensuring GitLab Group and GitLab project exist===")
    with gitlab_port_forward():
        configure_gitlab_api()
 

if __name__ == "__main__":
    main()
