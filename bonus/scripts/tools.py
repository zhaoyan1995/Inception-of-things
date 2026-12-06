import shutil  # 标准库：里面有 which()，等价于 bash 的 command -v

REQUIRED_TOOLS = ["docker", "k3d", "kubectl", "helm"]

def check_tools(tools):
    missing = []
    for cmd in tools:
        if shutil.which(cmd) is None:
            missing.append(cmd)
    if missing:
        tools_str = ", ".join(missing)
        raise RuntimeError(f"Error: {tools_str} are not installed.")
