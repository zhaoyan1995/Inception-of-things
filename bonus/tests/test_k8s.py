import base64
import json
from pathlib import Path
from unittest.mock import call, patch

import pytest
from iot_deploy.k8s import (
    apply_manifest,
    check_cluster,
    create_secret,
    ensure_namespace,
    ensure_password_secret,
    exec_in_pod,
    get_secret_field,
    secret_exists,
    wait_rollout,
)


def test_check_cluster_success():
    with patch("iot_deploy.k8s.run_command", return_value="ok") as mock_run:
        check_cluster()

    mock_run.assert_called_once_with(["kubectl", "cluster-info"], timeout=30)


def test_check_cluster_failure():
    with (
        patch(
            "iot_deploy.k8s.run_command",
            side_effect=RuntimeError("connection refused"),
        ),
        pytest.raises(RuntimeError, match="not accessible"),
    ):
        check_cluster()


def test_ensure_namespace():
    fake_yaml = "apiVersion: v1\nkind: Namespace\nmetadata:\n  name: gitlab\n"

    with patch(
        "iot_deploy.k8s.run_command",
        side_effect=[fake_yaml, "namespace/gitlab unchanged"],
    ) as mock_run:
        ensure_namespace("gitlab")

    assert mock_run.call_args_list == [
        call(
            [
                "kubectl",
                "create",
                "namespace",
                "gitlab",
                "--dry-run=client",
                "-o",
                "yaml",
            ],
            timeout=30,
        ),
        call(
            ["kubectl", "apply", "-f", "-"],
            input_text=fake_yaml,
            timeout=30,
        ),
    ]


def test_apply_manifest_success(tmp_path: Path):
    manifest = tmp_path / "test.yaml"
    manifest.write_text("apiVersion: v1\nkind: ConfigMap\n")

    with patch("iot_deploy.k8s.run_command", return_value="") as mock_run:
        apply_manifest(manifest)

    mock_run.assert_called_once_with(
        ["kubectl", "apply", "-f", str(manifest)],
        timeout=60,
    )


def test_apply_manifest_missing_file(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        apply_manifest(tmp_path / "does-not-exist.yaml")


def test_wait_rollout():
    with patch("iot_deploy.k8s.run_command", return_value="") as mock_run:
        wait_rollout("statefulset/gitlab-postgresql", timeout=300)

    mock_run.assert_called_once_with(
        [
            "kubectl",
            "rollout",
            "status",
            "statefulset/gitlab-postgresql",
            "-n",
            "gitlab",
            "--timeout=300s",
        ],
        timeout=330,
    )


def test_exec_in_pod_without_container():
    with patch("iot_deploy.k8s.run_command", return_value="PONG\n") as mock_run:
        output = exec_in_pod("gitlab-valkey-0", ["redis-cli", "PING"])

    assert output == "PONG\n"
    mock_run.assert_called_once_with(
        [
            "kubectl",
            "exec",
            "-n",
            "gitlab",
            "gitlab-valkey-0",
            "--",
            "redis-cli",
            "PING",
        ],
        timeout=60,
    )


def test_exec_in_pod_with_container():
    with patch("iot_deploy.k8s.run_command", return_value="ok") as mock_run:
        exec_in_pod(
            "garage-0",
            ["/garage", "bucket", "list"],
            container="garage",
        )

    mock_run.assert_called_once_with(
        [
            "kubectl",
            "exec",
            "-n",
            "gitlab",
            "-c",
            "garage",
            "garage-0",
            "--",
            "/garage",
            "bucket",
            "list",
        ],
        timeout=60,
    )


def test_exec_in_pod_empty_command():
    with pytest.raises(ValueError, match="cannot be empty"):
        exec_in_pod("gitlab-valkey-0", [])


def test_secret_exists_true():
    with patch(
        "iot_deploy.k8s.run_command",
        return_value="secret/my-secret\n",
    ) as mock_run:
        assert secret_exists("my-secret", namespace="gitlab") is True

    mock_run.assert_called_once_with(
        [
            "kubectl",
            "get",
            "secret",
            "my-secret",
            "-n",
            "gitlab",
            "--ignore-not-found",
            "-o",
            "name",
        ],
        timeout=30,
    )


def test_secret_exists_false():
    with patch("iot_deploy.k8s.run_command", return_value=""):
        assert secret_exists("my-secret") is False


def test_secret_exists_unexpected_output():
    with (
        patch("iot_deploy.k8s.run_command", return_value="secret/other-name"),
        pytest.raises(RuntimeError, match="Unexpected Secret lookup"),
    ):
        secret_exists("my-secret")


def test_secret_exists_api_error():
    with (
        patch(
            "iot_deploy.k8s.run_command",
            side_effect=RuntimeError("API unreachable"),
        ),
        pytest.raises(RuntimeError, match="Could not query Secret"),
    ):
        secret_exists("my-secret")


def test_get_secret_field_success():
    encoded = base64.b64encode(b"my-super-secret").decode("ascii")

    with patch("iot_deploy.k8s.run_command", return_value=encoded) as mock_run:
        value = get_secret_field("gitlab-api-token", "token")

    assert value == "my-super-secret"
    mock_run.assert_called_once_with(
        [
            "kubectl",
            "get",
            "secret",
            "gitlab-api-token",
            "-n",
            "gitlab",
            "-o",
            "jsonpath={.data.token}",
        ],
        timeout=30,
        sensitive=True,
    )


def test_get_secret_field_missing():
    with (
        patch("iot_deploy.k8s.run_command", return_value=""),
        pytest.raises(RuntimeError, match="has no 'password' field"),
    ):
        get_secret_field("my-secret", "password")


def test_get_secret_field_command_error():
    with (
        patch(
            "iot_deploy.k8s.run_command",
            side_effect=RuntimeError("exit code 1"),
        ),
        pytest.raises(RuntimeError, match="Failed to read Secret"),
    ):
        get_secret_field("my-secret", "password")


def test_create_secret_success():
    with patch("iot_deploy.k8s.run_command", return_value="") as mock_run:
        create_secret(
            "gitlab-object-storage",
            {"config": "provider: AWS"},
            namespace="gitlab",
        )

    args, kwargs = mock_run.call_args
    assert args == (["kubectl", "create", "-f", "-"],)
    assert kwargs["timeout"] == 30
    assert kwargs["sensitive"] is True

    manifest = json.loads(kwargs["input_text"])
    assert manifest["kind"] == "Secret"
    assert manifest["metadata"] == {
        "name": "gitlab-object-storage",
        "namespace": "gitlab",
    }
    assert (
        base64.b64decode(manifest["data"]["config"]).decode("utf-8")
        == "provider: AWS"
    )


def test_create_secret_empty_data():
    with pytest.raises(ValueError, match="cannot be empty"):
        create_secret("my-secret", {})


def test_create_secret_command_error():
    with (
        patch(
            "iot_deploy.k8s.run_command",
            side_effect=RuntimeError("exit code 1"),
        ),
        pytest.raises(RuntimeError, match="Failed to create Secret"),
    ):
        create_secret("my-secret", {"password": "abc"})


def test_ensure_password_secret_existing():
    encoded_pw = base64.b64encode(b"existing-pw").decode("ascii")

    with patch(
        "iot_deploy.k8s.run_command",
        side_effect=["secret/gitlab-postgresql-password\n", encoded_pw],
    ) as mock_run:
        ensure_password_secret("gitlab-postgresql-password")

    assert mock_run.call_count == 2


def test_ensure_password_secret_creates_when_missing():
    encoded_pw = base64.b64encode(b"generated-pw").decode("ascii")

    with (
        patch(
            "iot_deploy.k8s.run_command",
            side_effect=["", "secret/gitlab-valkey-password created", encoded_pw],
        ) as mock_run,
        patch(
            "iot_deploy.k8s.secrets.token_hex",
            return_value="a" * 48,
        ),
    ):
        ensure_password_secret("gitlab-valkey-password")

    assert mock_run.call_count == 3
    create_call = mock_run.call_args_list[1]
    manifest = json.loads(create_call.kwargs["input_text"])
    assert (
        base64.b64decode(manifest["data"]["password"]).decode("utf-8")
        == "a" * 48
    )
