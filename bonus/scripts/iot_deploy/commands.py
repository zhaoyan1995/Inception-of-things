import subprocess
import shutil


def run_command(
    args: list[str],
    timeout: int = 60,
) -> str:
    """
     Execute a system command and return stdout.

    Raise RuntimeError if the command fails.
    Raise TimeoutError if the command times out.
    """
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("Command timed out") from exc

    if result.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {result.returncode}")

    return result.stdout


def check_tools(tools: list[str]) -> None:
    """Check that all required CLI tools are installed in PATH"""
    missing = []
    for cmd in tools:
        if shutil.which(cmd) is None:
            missing.append(cmd)

    if len(missing) > 0:
        tools_str = ", ".join(missing)
        raise RuntimeError(f"Missing required tools: {tools_str}")
