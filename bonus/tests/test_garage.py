import base64
import json
from unittest.mock import call, patch

import pytest
from iot_deploy.garage import (
    build_s3_config,
    ensure_access_key,
    ensure_bucket,
    ensure_bucket_permission,
    ensure_object_storage_secret,
    garage_command,
    get_garage_credentials,
    has_bucket,
    has_rwo_permission,
    parse_garage_credentials,
)


def test_has_bucket():
    sample = """
ID                 Created     Global aliases     Local aliases
a1b2c3d4e5f6       2026-12-06  gitlab-artifacts
f6e5d4c3b2a1       2026-12-06  git-lfs
"""
    assert has_bucket(sample, "git-lfs") is True
    assert has_bucket(sample, "not-exist") is False


def test_has_rwo_permission():
    sample = """
Permissions  Bucket ID     Global aliases
RWO          a1b2c3d4e5f6  gitlab-artifacts
R            f6e5d4c3b2a1  git-lfs
"""
    assert has_rwo_permission(sample, "gitlab-artifacts") is True
    assert has_rwo_permission(sample, "git-lfs") is False  # 只有 R，不是 RWO


def test_parse_garage_credentials():
    sample = """
==== ACCESS KEY INFORMATION ====
Key ID:        GK123456
Key name:      gitlab-storage
Secret key:    secret_abc_999
"""
    creds = parse_garage_credentials(sample)
    assert creds["access_key_id"] == "GK123456"
    assert creds["secret_access_key"] == "secret_abc_999"


def test_parse_garage_credentials_incomplete():
    with pytest.raises(RuntimeError, match="incomplete"):
        parse_garage_credentials("Key ID: GK123456\n")


def test_build_s3_config():
    creds = {
        "access_key_id": "GK123456",
        "secret_access_key": "secret_abc_999",
    }
    config = build_s3_config(creds)
    assert "provider: AWS" in config
    assert "aws_access_key_id: GK123456" in config
    assert "aws_secret_access_key: secret_abc_999" in config
    assert "path_style: true" in config


def test_ensure_bucket_existing():
    bucket_name = "gitlab-artifacts"
    bucket_list = f"some-id  2026-12-11  {bucket_name}"

    with patch(
        "iot_deploy.garage.run_command",
        return_value=bucket_list,
    ) as mock_run:
        ensure_bucket(bucket_name)

    mock_run.assert_called_once_with(
        garage_command("bucket", "list"),
        timeout=60,
    )


def test_ensure_bucket_creates_missing():
    bucket_name = "gitlab-artifacts"

    with patch(
        "iot_deploy.garage.run_command",
        side_effect=["", "", ""],
    ) as mock_run:
        ensure_bucket(bucket_name)

    assert mock_run.call_args_list == [
        call(garage_command("bucket", "list"), timeout=60),
        call(garage_command("bucket", "create", bucket_name), timeout=60),
        call(garage_command("bucket", "info", bucket_name), timeout=60),
    ]


def test_ensure_bucket_list_failure():
    with (
        patch(
            "iot_deploy.garage.run_command",
            side_effect=RuntimeError("Kubernetes unavailable"),
        ) as mock_run,
        pytest.raises(
            RuntimeError,
            match="Failed to list Garage Buckets",
        ),
    ):
        ensure_bucket("gitlab-artifacts")

    mock_run.assert_called_once()


def test_ensure_access_key_existing():
    key_name = "gitlab-storage"
    key_list = f"some-id  2026-12-11  {key_name}"

    with patch(
        "iot_deploy.garage.run_command",
        side_effect=[key_list, ""],
    ) as mock_run:
        ensure_access_key(key_name)

    assert mock_run.call_args_list == [
        call(garage_command("key", "list"), timeout=60),
        call(garage_command("key", "info", key_name), timeout=60),
    ]


def test_ensure_access_key_creates_missing():
    key_name = "gitlab-storage"

    with patch(
        "iot_deploy.garage.run_command",
        side_effect=["", "", ""],
    ) as mock_run:
        ensure_access_key(key_name)

    assert mock_run.call_args_list == [
        call(garage_command("key", "list"), timeout=60),
        call(garage_command("key", "create", key_name), timeout=60),
        call(garage_command("key", "info", key_name), timeout=60),
    ]


def test_ensure_access_key_list_failure():
    with (
        patch(
            "iot_deploy.garage.run_command",
            side_effect=RuntimeError("Garage unavailable"),
        ) as mock_run,
        pytest.raises(
            RuntimeError,
            match="Failed to list Garage Access Keys",
        ),
    ):
        ensure_access_key("gitlab-storage")

    mock_run.assert_called_once()


def test_ensure_bucket_permission_existing():
    key_info = "RWO  some-id  gitlab-artifacts"

    with patch(
        "iot_deploy.garage.run_command",
        return_value=key_info,
    ) as mock_run:
        ensure_bucket_permission("gitlab-artifacts", "gitlab-storage")

    mock_run.assert_called_once_with(
        garage_command("key", "info", "gitlab-storage"),
        timeout=60,
    )


def test_ensure_bucket_permission_grants_missing():
    with patch(
        "iot_deploy.garage.run_command",
        side_effect=["", ""],
    ) as mock_run:
        ensure_bucket_permission("gitlab-artifacts", "gitlab-storage")

    assert mock_run.call_args_list == [
        call(garage_command("key", "info", "gitlab-storage"), timeout=60),
        call(
            garage_command(
                "bucket",
                "allow",
                "--read",
                "--write",
                "--owner",
                "gitlab-artifacts",
                "--key",
                "gitlab-storage",
            ),
            timeout=60,
        ),
    ]


def test_get_garage_credentials():
    output = "Key ID: GK123\nSecret key: SECRET456\n"

    with patch(
        "iot_deploy.garage.run_command",
        return_value=output,
    ) as mock_run:
        credentials = get_garage_credentials("gitlab-storage")

    assert credentials == {
        "access_key_id": "GK123",
        "secret_access_key": "SECRET456",
    }

    mock_run.assert_called_once_with(
        garage_command("key", "info", "--show-secret", "gitlab-storage"),
        timeout=60,
        sensitive=True,
    )


def test_object_storage_secret_existing():
    existing_secret = {"data": {"config": "c29tZS1jb25maWc="}}

    with patch(
        "iot_deploy.garage.run_command",
        return_value=json.dumps(existing_secret),
    ) as mock_run:
        ensure_object_storage_secret()

    mock_run.assert_called_once()


def test_object_storage_secret_missing_config():
    with (
        patch(
            "iot_deploy.garage.run_command",
            return_value=json.dumps({"data": {}}),
        ),
        pytest.raises(
            RuntimeError,
            match="Secret is missing the config field",
        ),
    ):
        ensure_object_storage_secret()


def test_object_storage_secret_creates_missing():
    credentials_output = "Key ID: GK123\nSecret key: SECRET456\n"

    with patch(
        "iot_deploy.garage.run_command",
        side_effect=["", credentials_output, "", "encoded-config"],
    ) as mock_run:
        ensure_object_storage_secret()

    assert mock_run.call_count == 4

    create_call = mock_run.call_args_list[2]
    args, kwargs = create_call

    assert args[0] == ["kubectl", "create", "-f", "-"]
    assert kwargs["sensitive"] is True

    manifest = json.loads(kwargs["input_text"])

    assert manifest["metadata"]["name"] == "gitlab-object-storage"
    assert manifest["metadata"]["namespace"] == "gitlab"

    decoded_config = base64.b64decode(manifest["data"]["config"]).decode("utf-8")

    assert "aws_access_key_id: GK123" in decoded_config
    assert "aws_secret_access_key: SECRET456" in decoded_config


from iot_deploy.config import GARAGE_BUCKETS, GARAGE_KEY_NAME
from iot_deploy.garage import configure_garage_storage


def test_configure_garage_storage():
    with (
        patch("iot_deploy.garage.ensure_bucket") as mock_bucket,
        patch("iot_deploy.garage.ensure_access_key") as mock_key,
        patch("iot_deploy.garage.ensure_bucket_permission") as mock_permission,
        patch("iot_deploy.garage.ensure_object_storage_secret") as mock_secret,
    ):
        configure_garage_storage()

    assert mock_bucket.call_count == len(GARAGE_BUCKETS) * 2

    assert mock_bucket.call_args_list == [call(bucket) for bucket in GARAGE_BUCKETS] * 2

    mock_key.assert_called_once_with(GARAGE_KEY_NAME)

    assert mock_permission.call_args_list == [
        call(bucket, GARAGE_KEY_NAME) for bucket in GARAGE_BUCKETS
    ]

    mock_secret.assert_called_once_with(
        key_name=GARAGE_KEY_NAME,
        secret_name="gitlab-object-storage",
    )



def test_object_storage_secret_verification_failure():
    credentials_output = (
        "Key ID: GK123\n"
        "Secret key: SECRET456\n"
    )

    with (
        patch(
            "iot_deploy.garage.run_command",
            side_effect=["", credentials_output, "", ""],
        ),
        pytest.raises(
            RuntimeError,
            match="Created Secret has no config field",
        ),
    ):
        ensure_object_storage_secret()

