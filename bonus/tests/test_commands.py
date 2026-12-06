import sys

import pytest
from iot_deploy.commands import run_command


def test_run_command_success():
    output = run_command([sys.executable, "-c", "print('hello')"])

    assert output.strip() == "hello"


def test_run_command_failure():
    with pytest.raises(RuntimeError, match="exit code 1"):
        run_command([sys.executable, "-c", "import sys; sys.exit(1)"])


def test_run_command_timeout():
    with pytest.raises(TimeoutError, match="timed out"):
        run_command(
            [sys.executable, "-c", "import time; time.sleep(2)"],
            timeout=1,
        )
