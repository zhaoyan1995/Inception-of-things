from unittest.mock import patch

import pytest
from iot_deploy.gitlab_bootstrap import (
    create_gitlab_api_token,
    ensure_gitlab_api_token,
    verify_gitlab_api_token,
)


def test_existing_token_is_reused():
    with (
        patch("iot_deploy.gitlab_bootstrap.secret_exists", return_value=True),
        patch("iot_deploy.gitlab_bootstrap.get_secret_field", return_value="existing-token"),
        patch("iot_deploy.gitlab_bootstrap.create_gitlab_api_token") as create_token,
        patch("iot_deploy.gitlab_bootstrap.create_secret") as create_secret,
    ):
        ensure_gitlab_api_token()

    create_token.assert_not_called()
    create_secret.assert_not_called()


def test_missing_token_is_created():
    token = "a" * 64

    with (
        patch("iot_deploy.gitlab_bootstrap.secret_exists", return_value=False),
        patch("iot_deploy.gitlab_bootstrap.create_gitlab_api_token", return_value=token),
        patch("iot_deploy.gitlab_bootstrap.create_secret") as create_secret,
    ):
        ensure_gitlab_api_token()

    create_secret.assert_called_once_with(
        "gitlab-api-token",
        {"token": token},
        "gitlab",
    )


def test_invalid_runner_output():
    with patch(
        "iot_deploy.gitlab_bootstrap.run_command",
        return_value="invalid-token",
    ), pytest.raises(RuntimeError, match="invalid token"):
        create_gitlab_api_token()


def test_invalid_api_token():
    with patch(
        "iot_deploy.gitlab_api.gitlab_api_get",
        return_value=401,
    ), pytest.raises(RuntimeError, match="HTTP 401"):
        verify_gitlab_api_token()


