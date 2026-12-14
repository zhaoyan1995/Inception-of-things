from iot_deploy.config import CONFS_DIR, GITLAB_NAMESPACE
from iot_deploy.k8s import apply_manifest, exec_in_pod, wait_rollout


def deploy_postgresql() -> None:
    """ Deploy and verify PostgreSQL. """
    manifest_path=CONFS_DIR / "postgresql.yaml"
    apply_manifest(manifest_path, timeout=60)
    wait_rollout("statefulset/gitlab-postgresql", namespace=GITLAB_NAMESPACE, timeout=300)
    exec_in_pod(
        "gitlab-postgresql-0",
        ["psql", "-U", "gitlab", "-d", "gitlabhq_production", "-c", "SELECT 1;"],
        namespace=GITLAB_NAMESPACE,
    )

def deploy_valkey() -> None:
    """ Deploy and verify Valkey. """
    manifest_path=CONFS_DIR / "valkey.yaml"
    apply_manifest(manifest_path, timeout=60)
    wait_rollout("statefulset/gitlab-valkey", namespace=GITLAB_NAMESPACE, timeout=300)
    result = exec_in_pod(
            "gitlab-valkey-0",
            ["sh", "-c", 'REDISCLI_AUTH="$VALKEY_PASSWORD" redis-cli PING'],
            namespace=GITLAB_NAMESPACE,
    ).strip()

    if result == "PONG":
        print("Valkey connection verified.")
    else:
        raise RuntimeError("Error: Valkey returned an unexpected response.")

def deploy_infra() -> None:
    """Deploy and verify core infra services."""
    deploy_postgresql()
    deploy_valkey()
