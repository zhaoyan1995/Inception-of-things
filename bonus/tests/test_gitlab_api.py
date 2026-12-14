from unittest.mock import call, patch

import pytest
from iot_deploy.gitlab_api import (
    configure_gitlab_api,
    ensure_gitlab_group,
    ensure_gitlab_project,
    get_gitlab_group_id,
    gitlab_api_get_json,
    gitlab_api_request,
)


def test_gitlab_api_get():
    with (
        patch(
            "iot_deploy.gitlab_api.get_gitlab_token",
            return_value="test-token",
        ),
        patch(
            "iot_deploy.gitlab_api.run_command",
            return_value="200",
        ) as mock_run,
    ):
        status = gitlab_api_request("GET", "groups/iot")

    assert status == 200

    args, kwargs = mock_run.call_args
    assert args[0][0] == "curl"
    assert kwargs["sensitive"] is True
    assert "test-token" not in " ".join(args[0])


def test_gitlab_api_post():
    with (
        patch(
            "iot_deploy.gitlab_api.get_gitlab_token",
            return_value="test-token",
        ),
        patch(
            "iot_deploy.gitlab_api.run_command",
            return_value="201",
        ) as mock_run,
    ):
        status = gitlab_api_request(
            "POST",
            "groups",
            data={"name": "iot", "path": "iot"},
        )

    assert status == 201
    assert "--request" in mock_run.call_args.args[0]
    assert "--data-urlencode" in mock_run.call_args.args[0]


def test_ensure_gitlab_group_existing():
    with patch(
        "iot_deploy.gitlab_api.gitlab_api_get",
        return_value=200,
    ) as mock_get:
        ensure_gitlab_group()

    mock_get.assert_called_once_with("groups/iot")


def test_ensure_gitlab_group_creates_missing():
    with (
        patch(
            "iot_deploy.gitlab_api.gitlab_api_get",
            side_effect=[404, 200],
        ) as mock_get,
        patch(
            "iot_deploy.gitlab_api.gitlab_api_post",
            return_value=201,
        ) as mock_post,
    ):
        ensure_gitlab_group()

    assert mock_get.call_args_list == [
        call("groups/iot"),
        call("groups/iot"),
    ]

    mock_post.assert_called_once_with(
        "groups",
        {"name": "iot", "path": "iot"},
    )


@pytest.mark.parametrize("status", [401, 403, 500])
def test_ensure_gitlab_group_failure(status):
    with (
        patch(
            "iot_deploy.gitlab_api.gitlab_api_get",
            return_value=status,
        ),
        pytest.raises(RuntimeError),
    ):
        ensure_gitlab_group()


def test_ensure_gitlab_project_existing():
    with patch(
        "iot_deploy.gitlab_api.gitlab_api_get",
        return_value=200,
    ):
        ensure_gitlab_project()

def test_ensure_gitlab_project_creates_missing():
    with (
        patch(
            "iot_deploy.gitlab_api.gitlab_api_get",
            side_effect=[404, 200],
        ) as mock_get,
        patch(
            "iot_deploy.gitlab_api.get_gitlab_group_id",
            return_value=2,
        ),
        patch(
            "iot_deploy.gitlab_api.gitlab_api_post",
            return_value=201,
        ) as mock_post,
    ):
        ensure_gitlab_project()

    mock_post.assert_called_once_with(
        "projects",
        {
            "name": "gitops",
            "path": "gitops",
            "namespace_id": "2",
        },
    )

    assert mock_get.call_count == 2

def test_ensure_gitlab_project_creation_failure():
    with (
        patch(
            "iot_deploy.gitlab_api.gitlab_api_get",
            return_value=404,
        ),
        patch(
            "iot_deploy.gitlab_api.get_gitlab_group_id",
            return_value=2,
        ),
        patch(
            "iot_deploy.gitlab_api.gitlab_api_post",
            return_value=403,
        ),
        pytest.raises(
            RuntimeError,
            match="project creation returned HTTP 403",
        ),
    ):
        ensure_gitlab_project()

def test_configure_gitlab_api():
    with (
        patch("iot_deploy.gitlab_api.ensure_gitlab_group") as mock_group,
        patch("iot_deploy.gitlab_api.ensure_gitlab_project") as mock_project,
    ):
        configure_gitlab_api()

    mock_group.assert_called_once()
    mock_project.assert_called_once()

def test_gitlab_api_get_json_success():
    with (
        patch(
            "iot_deploy.gitlab_api.get_gitlab_token",
            return_value="fake-token",
        ),
        patch(
            "iot_deploy.gitlab_api.run_command",
            return_value='{"id": 2, "name": "iot", "path": "iot"}',
        ) as mock_run,
    ):
        result = gitlab_api_get_json("groups/iot")

    assert result == {
        "id": 2,
        "name": "iot",
        "path": "iot",
    }

    args, kwargs = mock_run.call_args

    assert "--fail-with-body" in args[0]
    assert kwargs["sensitive"] is True
    assert "fake-token" not in args[0]
    assert "fake-token" in kwargs["input_text"]

def test_gitlab_api_get_json_invalid_json():
    with (
        patch(
            "iot_deploy.gitlab_api.get_gitlab_token",
            return_value="fake-token",
        ),
        patch(
            "iot_deploy.gitlab_api.run_command",
            return_value="invalid json",
        ),
        pytest.raises(
            RuntimeError,
            match="Failed to fetch JSON",
        ),
    ):
        gitlab_api_get_json("groups/iot")

def test_get_gitlab_group_id_success():
    with patch(
        "iot_deploy.gitlab_api.gitlab_api_get_json",
        return_value={"id": 2, "name": "iot"},
    ):
        assert get_gitlab_group_id() == 2


@pytest.mark.parametrize("invalid_id", [None, "", 0, -1, True])
def test_get_gitlab_group_id_invalid(invalid_id):
    with (
        patch(
            "iot_deploy.gitlab_api.gitlab_api_get_json",
            return_value={"id": invalid_id},
        ),
        pytest.raises(ValueError, match="Invalid GitLab Group ID"),
    ):
        get_gitlab_group_id()


