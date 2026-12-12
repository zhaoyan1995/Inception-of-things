import subprocess
from unittest.mock import MagicMock, patch

import pytest
from iot_deploy.port_forward import (
    gitlab_port_forward,
    wait_for_port,
)


def test_wait_for_port_success():
    process = MagicMock()
    process.poll.return_value = None

    with patch(
        "iot_deploy.port_forward.is_port_open",
        return_value=True,
    ):
        wait_for_port(process)

    assert process.poll.called


def test_wait_for_port_process_exited():
    process = MagicMock()
    process.poll.return_value = 1

    with pytest.raises(RuntimeError, match="exited"):
        wait_for_port(process)


def test_wait_for_port_timeout():
    process = MagicMock()
    process.poll.return_value = None

    with (
        patch(
            "iot_deploy.port_forward.is_port_open",
            return_value=False,
        ),
        patch("iot_deploy.port_forward.time.sleep"),pytest.raises(TimeoutError)
    ):
        wait_for_port(process, timeout=0.01)


def test_port_forward_cleanup():
    process = MagicMock()
    process.poll.return_value = None

    with (
        patch(
            "iot_deploy.port_forward.is_port_open",
            return_value=False,
        ),
        patch(
            "iot_deploy.port_forward.subprocess.Popen",
            return_value=process,
        ),
        patch("iot_deploy.port_forward.wait_for_port"),gitlab_port_forward()
    ):
        pass

    process.terminate.assert_called_once()
    process.wait.assert_called_once_with(timeout=5)


def test_port_forward_cleanup_on_exception():
    process = MagicMock()
    process.poll.return_value = None

    with (
        patch(
            "iot_deploy.port_forward.is_port_open",
            return_value=False,
        ),
        patch(
            "iot_deploy.port_forward.subprocess.Popen",
            return_value=process,
        ),
        patch("iot_deploy.port_forward.wait_for_port"),
        pytest.raises(ValueError),
        gitlab_port_forward(),
    ):
        raise ValueError("API failed")

    process.terminate.assert_called_once()


def test_port_forward_rejects_busy_port():
    with (
        patch(
            "iot_deploy.port_forward.is_port_open",
            return_value=True,
        ),
        patch(
            "iot_deploy.port_forward.subprocess.Popen",
        ) as mock_popen,pytest.raises(RuntimeError, match="already in use"),
            gitlab_port_forward(),
    ):
        pass

    mock_popen.assert_not_called()


def test_port_forward_force_kill():
    process = MagicMock()
    process.poll.return_value = None
    process.wait.side_effect = [
        subprocess.TimeoutExpired(cmd="kubectl", timeout=5),
        0,
    ]

    with (
        patch(
            "iot_deploy.port_forward.is_port_open",
            return_value=False,
        ),
        patch(
            "iot_deploy.port_forward.subprocess.Popen",
            return_value=process,
        ),
        patch("iot_deploy.port_forward.wait_for_port"),
        gitlab_port_forward()
    ):
        pass

    process.terminate.assert_called_once()
    process.kill.assert_called_once()
    assert process.wait.call_count == 2
