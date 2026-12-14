import json
from unittest.mock import call, patch

import pytest
from iot_deploy.argocd import deploy_argocd_application, get_application_status
from iot_deploy.config import CONFS_DIR

from iot_deploy.argocd import (
    deploy_argocd_application,
    ensure_argocd_repo_secret,
    get_application_status,
    wait_for_application_sync,
)
from iot_deploy.config import CONFS_DIR, GITLAB_NAMESPACE

def test_deploy_argocd_application_success():
    with (
        patch(
            "iot_deploy.argocd.run_command",
            side_effect=["namespace/argocd", "application/bonus-playground"],
        ) as mock_run,
        patch("iot_deploy.argocd.apply_manifest") as mock_apply,
    ):
        deploy_argocd_application()

    mock_apply.assert_called_once_with(CONFS_DIR / "application.yaml")
    assert mock_run.call_args_list == [
        call(["kubectl", "get", "namespace", "argocd"], timeout=30),
        call(
            ["kubectl", "get", "application", "bonus-playground", "-n", "argocd"],
            timeout=30,
        ),
    ]


def test_deploy_argocd_application_missing_namespace():
    with (
        patch(
            "iot_deploy.argocd.run_command",
            side_effect=RuntimeError("not found"),
        ),
        patch("iot_deploy.argocd.apply_manifest") as mock_apply,
        pytest.raises(RuntimeError, match="not accessible"),
    ):
        deploy_argocd_application()

    mock_apply.assert_not_called()


def test_get_application_status_synced_healthy():
    fake_json = json.dumps(
        {
            "status": {
                "sync": {"status": "Synced"},
                "health": {"status": "Healthy"},
            }
        }
    )

    with patch("iot_deploy.argocd.run_command", return_value=fake_json) as mock_run:
        sync_status, health_status = get_application_status()

    assert (sync_status, health_status) == ("Synced", "Healthy")
    mock_run.assert_called_once_with(
        ["kubectl", "get", "application", "bonus-playground", "-n", "argocd", "-o", "json"],
        timeout=30,
    )


def test_get_application_status_defaults_to_unknown():
    with patch("iot_deploy.argocd.run_command", return_value="{}"):
        sync_status, health_status = get_application_status()

    assert (sync_status, health_status) == ("Unknown", "Unknown")

def test_ensure_argocd_repo_secret_existing():
    with (
        patch("iot_deploy.argocd.secret_exists", return_value=True) as mock_exists,
        patch("iot_deploy.argocd.get_secret_field") as mock_get,
        patch("iot_deploy.argocd.create_secret") as mock_create,
    ):
        ensure_argocd_repo_secret()

    mock_exists.assert_called_once_with("argocd-gitlab-repo", "argocd")
    mock_get.assert_not_called()
    mock_create.assert_not_called()


def test_ensure_argocd_repo_secret_creates_when_missing():
    with (
        patch("iot_deploy.argocd.secret_exists", return_value=False),
        patch(
            "iot_deploy.argocd.get_secret_field",
            return_value="pat-token-123",
        ) as mock_get,
        patch("iot_deploy.argocd.create_secret") as mock_create,
    ):
        ensure_argocd_repo_secret()

    mock_get.assert_called_once_with("gitlab-api-token", "token", GITLAB_NAMESPACE)
    mock_create.assert_called_once_with(
        "argocd-gitlab-repo",
        {
            "type": "git",
            "url": "http://gitlab-webservice-default.gitlab.svc.cluster.local:8181/iot/gitops.git",
            "username": "oauth2",
            "password": "pat-token-123",
        },
        "argocd",
        labels={"argocd.argoproj.io/secret-type": "repository"},
    )


def test_wait_for_application_sync_becomes_ready():
    with (
        patch(
            "iot_deploy.argocd.get_application_status",
            side_effect=[("OutOfSync", "Progressing"), ("Synced", "Healthy")],
        ) as mock_status,
        patch("iot_deploy.argocd.time.sleep") as mock_sleep,
    ):
        result = wait_for_application_sync(timeout=60, interval=5)

    assert result == ("Synced", "Healthy")
    assert mock_status.call_count == 2
    mock_sleep.assert_called_once_with(5)


def test_wait_for_application_sync_timeout():
    with (
        patch(
            "iot_deploy.argocd.get_application_status",
            return_value=("OutOfSync", "Progressing"),
        ),
        patch(
            "iot_deploy.argocd.time.monotonic",
            side_effect=[0.0, 200.0],
        ),
        patch("iot_deploy.argocd.time.sleep") as mock_sleep,
        pytest.raises(TimeoutError, match="not ready after 180s"),
    ):
        wait_for_application_sync(timeout=180, interval=5)

    mock_sleep.assert_not_called()
