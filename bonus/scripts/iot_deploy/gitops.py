"""Initialize an empty GitLab iot/gitops repository via the GitLab API.

Call inside gitlab_port_forward(), after configure_gitlab_api().
"""
from pathlib import Path

from iot_deploy.config import CONFS_DIR
from iot_deploy.gitlab_api import gitlab_api_get, gitlab_api_post_json

PROJECT = "iot%2Fgitops"
BRANCH = "main"
MANIFEST_DIR = CONFS_DIR / "gitops"
MANIFESTS = ("deployment.yaml", "service.yaml")


def ensure_gitops_repository(manifest_dir: Path = MANIFEST_DIR) -> None:
    """Initialize main once; never overwrite an existing branch."""
    branch_endpoint = f"projects/{PROJECT}/repository/branches/{BRANCH}"
    status = gitlab_api_get(branch_endpoint)
    if status == 200:
        print("GitOps main branch exists; no changes made.")
        return
    if status != 404:
        raise RuntimeError(f"GitOps branch lookup failed: HTTP {status}")
    project_status = gitlab_api_get(f"projects/{PROJECT}")
    if project_status != 200:
        raise RuntimeError(f"GitOps project unavailable: HTTP {project_status}")

    payload = {
    "branch": BRANCH,
    "commit_message": "Initialize GitOps manifests",
    "actions": [],
}

    for filename in MANIFESTS:
        path = manifest_dir / filename

        if not path.is_file():
            raise FileNotFoundError(f"Missing GitOps manifest: {path}")

        content = path.read_text(encoding="utf-8")

        if not content.strip():
            raise ValueError(f"Empty GitOps manifest: {path}")

        payload["actions"].append({
            "action": "create",
            "file_path": filename,
            "content": content,
        })

    status = gitlab_api_post_json(
        f"projects/{PROJECT}/repository/commits",
        payload,
    )
    if status != 201:
        raise RuntimeError(f"GitOps initialization failed: HTTP {status}")
    if gitlab_api_get(branch_endpoint) != 200:
        raise RuntimeError("GitOps main branch verification failed")
    print("GitOps main branch initialized.")


