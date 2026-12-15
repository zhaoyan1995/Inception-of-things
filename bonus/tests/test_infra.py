from unittest.mock import patch

import pytest
from iot_deploy.config import CONFS_DIR, GITLAB_NAMESPACE
from iot_deploy.infra import deploy_infra, deploy_postgresql, deploy_valkey


def test_deploy_postgresql_success():
    with (
        patch("iot_deploy.infra.apply_manifest") as mock_apply,
        patch("iot_deploy.infra.wait_rollout") as mock_wait,
        patch("iot_deploy.infra.exec_in_pod", return_value="1\n") as mock_exec,
    ):
        deploy_postgresql()

    mock_apply.assert_called_once_with(
        CONFS_DIR / "postgresql.yaml",
        timeout=60,
    )
    mock_wait.assert_called_once_with(
        "statefulset/gitlab-postgresql",
        namespace=GITLAB_NAMESPACE,
        timeout=300,
    )
    mock_exec.assert_called_once_with(
        "gitlab-postgresql-0",
        ["psql", "-U", "gitlab", "-d", "gitlabhq_production", "-c", "SELECT 1;"],
        namespace=GITLAB_NAMESPACE,
    )


def test_deploy_postgresql_retries_until_ready():
    with (
        patch("iot_deploy.infra.apply_manifest"),
        patch("iot_deploy.infra.wait_rollout"),
        patch(
            "iot_deploy.infra.exec_in_pod",
            side_effect=[RuntimeError("starting up"), "1\n"],
        ) as mock_exec,
        patch("iot_deploy.infra.time.monotonic", side_effect=[0.0, 1.0]),
        patch("iot_deploy.infra.time.sleep") as mock_sleep,
    ):
        deploy_postgresql()

    assert mock_exec.call_count == 2
    mock_sleep.assert_called_once_with(3)


def test_deploy_postgresql_verification_failure():
    with (
        patch("iot_deploy.infra.apply_manifest"),
        patch("iot_deploy.infra.wait_rollout"),
        patch(
            "iot_deploy.infra.exec_in_pod",
            side_effect=RuntimeError("psql failed"),
        ),
        patch("iot_deploy.infra.time.monotonic", side_effect=[0.0, 70.0]),
        patch("iot_deploy.infra.time.sleep") as mock_sleep,
        pytest.raises(RuntimeError, match="PostgreSQL SQL verification failed"),
    ):
        deploy_postgresql()

    mock_sleep.assert_not_called()


def test_deploy_valkey_success():
    with (
        patch("iot_deploy.infra.apply_manifest") as mock_apply,
        patch("iot_deploy.infra.wait_rollout") as mock_wait,
        patch(
            "iot_deploy.infra.exec_in_pod",
            return_value="PONG\n",
        ) as mock_exec,
    ):
        deploy_valkey()

    mock_apply.assert_called_once_with(
        CONFS_DIR / "valkey.yaml",
        timeout=60,
    )
    mock_wait.assert_called_once_with(
        "statefulset/gitlab-valkey",
        namespace=GITLAB_NAMESPACE,
        timeout=300,
    )
    mock_exec.assert_called_once_with(
        "gitlab-valkey-0",
        ["sh", "-c", 'REDISCLI_AUTH="$VALKEY_PASSWORD" redis-cli PING'],
        namespace=GITLAB_NAMESPACE,
    )


def test_deploy_valkey_unexpected_response():
    with (
        patch("iot_deploy.infra.apply_manifest"),
        patch("iot_deploy.infra.wait_rollout"),
        patch("iot_deploy.infra.exec_in_pod", return_value="NOAUTH\n"),
        pytest.raises(RuntimeError, match="unexpected response"),
    ):
        deploy_valkey()


def test_deploy_infra_calls_both_in_order():
    call_order = []

    with (
        patch(
            "iot_deploy.infra.deploy_postgresql",
            side_effect=lambda: call_order.append("postgresql"),
        ),
        patch(
            "iot_deploy.infra.deploy_valkey",
            side_effect=lambda: call_order.append("valkey"),
        ),
    ):
        deploy_infra()

    assert call_order == ["postgresql", "valkey"]
