import subprocess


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
