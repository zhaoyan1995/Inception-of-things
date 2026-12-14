from pathlib import Path
from unittest.mock import call, patch

import pytest
from iot_deploy.config import CONFS_DIR, GITLAB_NAMESPACE
from iot_deploy.helm import (
    deploy_garage,
    deploy_gitlab,
    helm_lint,
    helm_upgrade_install,
    parse_chart_version,
)


def test_parse_chart_version_success():
    sample = """
apiVersion: v2
name: garage
version: 0.10.2
appVersion: v2.4.1
"""
    assert parse_chart_version(sample) == "0.10.2"


def test_parse_chart_version_missing():
    with pytest.raises(RuntimeError, match="Chart version not found"):
        parse_chart_version("apiVersion: v2\nname: garage\n")


def test_helm_lint():
    chart_path = Path("/tmp/garage-chart")
    values_path = CONFS_DIR / "garage-values.yaml"

    with patch("iot_deploy.helm.run_command", return_value="") as mock_run:
        helm_lint(chart_path, values_path)

    mock_run.assert_called_once_with(
        ["helm", "lint", str(chart_path), "-f", str(values_path)],
        timeout=120,
    )


def test_helm_upgrade_install():
    chart_path = Path("/tmp/garage-chart")
    values_path = CONFS_DIR / "garage-values.yaml"

    with patch("iot_deploy.helm.run_command", return_value="") as mock_run:
        helm_upgrade_install(
            "garage",
            chart_path,
            values_path,
            namespace=GITLAB_NAMESPACE,
            helm_timeout="5m",
            command_timeout=360,
        )

    mock_run.assert_called_once_with(
        [
            "helm",
            "upgrade",
            "--install",
            "garage",
            str(chart_path),
            "--namespace",
            GITLAB_NAMESPACE,
            "--values",
            str(values_path),
            "--wait",
            "--timeout",
            "5m",
        ],
        timeout=360,
    )


def test_deploy_garage_success(tmp_path: Path):
    fake_chart = tmp_path / "script/helm/garage"
    expected_values = CONFS_DIR / "garage-values.yaml"

    with (
        patch("iot_deploy.helm.tempfile.TemporaryDirectory") as mock_tmpdir,
        patch(
            "iot_deploy.helm.run_command",
            side_effect=["", "name: garage\nversion: 0.10.2\n"],
        ) as mock_run,
        patch("iot_deploy.helm.helm_lint") as mock_lint,
        patch("iot_deploy.helm.helm_upgrade_install") as mock_upgrade,
        patch("iot_deploy.helm.wait_rollout") as mock_wait,
    ):
        mock_tmpdir.return_value.__enter__.return_value = str(tmp_path)
        deploy_garage()

    assert mock_run.call_args_list == [
        call(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                "v2.4.1",
                "https://git.deuxfleurs.fr/Deuxfleurs/garage.git",
                str(tmp_path),
            ],
            timeout=120,
        ),
        call(["helm", "show", "chart", str(fake_chart)], timeout=60),
    ]
    mock_lint.assert_called_once_with(fake_chart, expected_values)
    mock_upgrade.assert_called_once_with(
        "garage",
        fake_chart,
        expected_values,
        namespace=GITLAB_NAMESPACE,
        helm_timeout="5m",
        command_timeout=360,
    )
    mock_wait.assert_called_once_with(
        "statefulset/garage",
        namespace=GITLAB_NAMESPACE,
        timeout=300,
    )


def test_deploy_garage_unexpected_version(tmp_path: Path):
    with (
        patch("iot_deploy.helm.tempfile.TemporaryDirectory") as mock_tmpdir,
        patch(
            "iot_deploy.helm.run_command",
            side_effect=["", "name: garage\nversion: 0.9.9\n"],
        ),
        patch("iot_deploy.helm.helm_lint") as mock_lint,
        patch("iot_deploy.helm.helm_upgrade_install") as mock_upgrade,
        patch("iot_deploy.helm.wait_rollout") as mock_wait,
        pytest.raises(RuntimeError, match="Unexpected Garage Chart version: 0.9.9"),
    ):
        mock_tmpdir.return_value.__enter__.return_value = str(tmp_path)
        deploy_garage()

    mock_lint.assert_not_called()
    mock_upgrade.assert_not_called()
    mock_wait.assert_not_called()

def test_deploy_gitlab_success(tmp_path: Path):
    fake_chart = tmp_path / "gitlab"
    expected_values = CONFS_DIR / "gitlab-values.yaml"

    with (
        patch("iot_deploy.helm.tempfile.TemporaryDirectory") as mock_tmpdir,
        patch("iot_deploy.helm.run_command", side_effect=["", "", ""]) as mock_run,
        patch("iot_deploy.helm.helm_lint") as mock_lint,
        patch("iot_deploy.helm.helm_upgrade_install") as mock_upgrade,
        patch("iot_deploy.helm.wait_rollout") as mock_wait,
    ):
        mock_tmpdir.return_value.__enter__.return_value = str(tmp_path)
        deploy_gitlab()

    assert mock_run.call_args_list == [
        call(
            [
                "helm",
                "repo",
                "add",
                "gitlab",
                "https://charts.gitlab.io/",
                "--force-update",
            ],
            timeout=120,
        ),
        call(["helm", "repo", "update", "gitlab"], timeout=120),
        call(
            [
                "helm",
                "pull",
                "gitlab/gitlab",
                "--version",
                "10.6.3",
                "--untar",
                "--untardir",
                str(tmp_path),
            ],
            timeout=180,
        ),
    ]
    mock_lint.assert_called_once_with(fake_chart, expected_values)
    mock_upgrade.assert_called_once_with(
        "gitlab",
        fake_chart,
        expected_values,
        namespace=GITLAB_NAMESPACE,
        helm_timeout="15m",
        command_timeout=960,
    )
    assert mock_wait.call_args_list == [
        call(
            "deployment/gitlab-webservice-default",
            namespace=GITLAB_NAMESPACE,
            timeout=300,
        ),
        call(
            "deployment/gitlab-sidekiq-all-in-1-v2",
            namespace=GITLAB_NAMESPACE,
            timeout=300,
        ),
        call(
            "deployment/gitlab-gitlab-shell",
            namespace=GITLAB_NAMESPACE,
            timeout=300,
        ),
        call(
            "deployment/gitlab-kas",
            namespace=GITLAB_NAMESPACE,
            timeout=300,
        ),
        call(
            "statefulset/gitlab-gitaly",
            namespace=GITLAB_NAMESPACE,
            timeout=300,
        ),
        call(
            "deployment/gitlab-toolbox",
            namespace=GITLAB_NAMESPACE,
            timeout=300,
        ),
    ]


def test_deploy_gitlab_lint_failure_stops_upgrade(tmp_path: Path):
    with (
        patch("iot_deploy.helm.tempfile.TemporaryDirectory") as mock_tmpdir,
        patch("iot_deploy.helm.run_command", side_effect=["", "", ""]),
        patch(
            "iot_deploy.helm.helm_lint",
            side_effect=RuntimeError("lint failed"),
        ),
        patch("iot_deploy.helm.helm_upgrade_install") as mock_upgrade,
        patch("iot_deploy.helm.wait_rollout") as mock_wait,
        pytest.raises(RuntimeError, match="lint failed"),
    ):
        mock_tmpdir.return_value.__enter__.return_value = str(tmp_path)
        deploy_gitlab()

    mock_upgrade.assert_not_called()
    mock_wait.assert_not_called()
