from pathlib import Path
from unittest.mock import patch

import pytest
from iot_deploy.gitops import ensure_gitops_repository


def test_existing_branch_unchanged():
    with (
        patch("iot_deploy.gitops.gitlab_api_get", return_value=200),
        patch("iot_deploy.gitops.gitlab_api_post") as post,
    ):
        ensure_gitops_repository()
    post.assert_not_called()


def test_empty_repo_initialized(tmp_path: Path):
    (tmp_path / "deployment.yaml").write_text("kind: Deployment\n")
    (tmp_path / "service.yaml").write_text("kind: Service\n")
    with (
        patch("iot_deploy.gitops.gitlab_api_get", side_effect=[404, 200, 200]),
        patch("iot_deploy.gitops.gitlab_api_post", return_value=201) as post,
    ):
        ensure_gitops_repository(tmp_path)
    payload = post.call_args.args[1]
    assert payload["branch"] == "main"
    assert payload["actions[0][file_path]"] == "deployment.yaml"
    assert payload["actions[1][file_path]"] == "service.yaml"


def test_project_missing():
    with (
        patch("iot_deploy.gitops.gitlab_api_get", side_effect=[404, 404]),
        pytest.raises(RuntimeError, match="project unavailable"),
    ):
        ensure_gitops_repository()

