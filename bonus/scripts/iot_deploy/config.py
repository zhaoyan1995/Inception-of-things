from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SCRIPTS_DIR = PROJECT_ROOT / "scripts"
CONFS_DIR = PROJECT_ROOT / "confs"

REQUIRED_TOOLS = [
    "docker",
    "k3d",
    "kubectl",
    "helm",
    "jq",
    "openssl",
    "git",
    "awk",
    "curl",
    "base64",
]

GITLAB_NAMESPACE = "gitlab"


GARAGE_KEY_NAME = "gitlab-storage"
GARAGE_SECRET_NAME = "gitlab-object-storage"

GARAGE_BUCKETS = (
    "gitlab-artifacts",
    "git-lfs",
    "gitlab-uploads",
    "gitlab-packages",
    "gitlab-mr-diffs",
    "gitlab-terraform-state",
    "gitlab-ci-secure-files",
    "gitlab-backups",
    "tmp",
)
