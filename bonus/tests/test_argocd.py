import json
from unittest.mock import call, patch

import pytest
from iot_deploy.argocd import deploy_argocd_application, get_application_status
from iot_deploy.config import CONFS_DIR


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
