import shutil
import subprocess


def run_command(
    args: list[str],
    *,
    input_text: str | None = None,
    timeout: int = 60,
    sensitive: bool = False,
) -> str:
    """
    Execute a system command and return stdout.

    Args:
        args: Command and arguments as a list.
        input_text: Optional text passed to stdin.
        timeout: Maximum execution time in seconds.
        sensitive: Hide command output in error messages.

    Raises:
        RuntimeError: If the command fails or cannot be found.
        TimeoutError: If the command times out.
    """
    if not args:
        raise ValueError("Command arguments cannot be empty")

    try:
        result = subprocess.run(
            args,
            input=input_text,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"Command timed out after {timeout} seconds") from exc

    except FileNotFoundError as exc:
        raise RuntimeError(
            "Command executable not found"
            if sensitive
            else f"Command executable not found: {args[0]}"
        ) from exc

    if result.returncode != 0:
        message = f"Command failed with exit code {result.returncode}"

        if not sensitive:
            stderr = result.stderr.strip()
            if stderr:
                message += f": {stderr[:1000]}"

        raise RuntimeError(message)

    return result.stdout


def check_tools(tools: list[str]) -> None:
    """Check that all required CLI tools are installed in PATH."""
    missing = []

    for cmd in tools:
        if shutil.which(cmd) is None:
            missing.append(cmd)

    if missing:
        tools_str = ", ".join(missing)
        raise RuntimeError(f"Missing required tools: {tools_str}")
