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

def check_tools(tools: list[str]) -> None:
    """Check that all required CLI tools are installed in PATH"""
    missing = []
    for cmd in tools:
        if shutil.which(cmd) is None:
            missing.append(cmd)

        if len(missing) > 0:
            tools_str = ", ".join(missing)
            raise RuntimeError(f"Missing required tools: {tools_str}")
