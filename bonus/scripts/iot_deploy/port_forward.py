import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager

HOST = "127.0.0.1"
PORT = 8180


def is_port_open(host: str = HOST, port: int = PORT) -> bool:
    """Check whether a local TCP port accepts connections."""
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return True
    except OSError:
        return False


def wait_for_port(
    process: subprocess.Popen,
    timeout: float = 15.0,
) -> None:
    """Wait until kubectl port-forward becomes ready."""
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("kubectl port-forward exited unexpectedly.")

        if is_port_open():
            if process.poll() is None:
                return

            raise RuntimeError("kubectl port-forward exited unexpectedly.")

        time.sleep(0.1)

    raise TimeoutError(f"GitLab port-forward was not ready after {timeout}s.")


@contextmanager
def gitlab_port_forward() -> Iterator[None]:
    """Start and automatically clean up GitLab port-forward."""
    if is_port_open():
        raise RuntimeError(
            "Local port 8180 is already in use. Stop the existing port-forward first."
        )

    process = subprocess.Popen(
        [
            "kubectl",
            "port-forward",
            "-n",
            "gitlab",
            "svc/gitlab-webservice-default",
            "8180:8181",
            "--address",
            HOST,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_for_port(process)
        yield
    finally:
        if process.poll() is None:
            process.terminate()

            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        else:
            process.wait()
