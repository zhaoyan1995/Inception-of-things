import sys

import pytest
from iot_deploy.commands import check_tools, run_command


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


def test_check_tools_success():
    check_tools(["sh", "python3"])


def test_check_tools_missing():
    with pytest.raises(RuntimeError, match="fake_tool_a, fake_tool_b"):
        check_tools(["sh", "fake_tool_a", "fake_tool_b"])


def test_run_command_with_input():
    output = run_command(
        [sys.executable, "-c", "import sys; print(sys.stdin.read())"],
        input_text="hello kubernetes",
    )
    assert output.strip() == "hello kubernetes"


def test_run_command_failure_message():
    with pytest.raises(RuntimeError, match="something went wrong"):
        run_command(
            [
                sys.executable,
                "-c",
                "import sys; sys.stderr.write('something went wrong'); sys.exit(1)",
            ]
        )


def test_run_command_sensitive_failure():
    with pytest.raises(RuntimeError) as exc_info:
        run_command(
            [
                sys.executable,
                "-c",
                "import sys; sys.stderr.write('SECRET_TOKEN'); sys.exit(1)",
            ],
            sensitive=True,
        )

    assert "SECRET_TOKEN" not in str(exc_info.value)
    assert "exit code 1" in str(exc_info.value)
