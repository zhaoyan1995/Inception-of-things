import pytest
from iot_deploy.garage import (
    build_s3_config,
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
