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
