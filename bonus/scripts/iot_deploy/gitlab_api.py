import base64
import json
import os
import tempfile

from iot_deploy.commands import run_command
from iot_deploy.config import GITLAB_NAMESPACE

GITLAB_API_URL = "http://127.0.0.1:8180/api/v4"


def get_gitlab_token() -> str:
    """Read the GitLab API token from a Kubernetes Secret."""
    try:
        encoded_token = run_command(
            [
                "kubectl",
                "get",
                "secret",
                "gitlab-api-token",
                "-n",
                GITLAB_NAMESPACE,
                "-o",
                "jsonpath={.data.token}",
            ],
            timeout=60,
            sensitive=True,
        )
        token = base64.b64decode(
            encoded_token.strip(),
            validate=True,
        ).decode("utf-8")
    except (RuntimeError, TimeoutError, ValueError, UnicodeError) as exc:
        raise RuntimeError("Failed to read GitLab API Token.") from exc

    if not token:
        raise RuntimeError("GitLab API Token is empty.")

    return token


def gitlab_api_request(
    method: str,
    endpoint: str,
    *,
    data: dict[str, str] | None = None,
) -> int:
    """Send an authenticated GitLab API request and return HTTP status."""
    if method not in ("GET", "POST"):
        raise ValueError(f"Unsupported HTTP method: {method}")

    token = get_gitlab_token()

    # Token is supplied through curl's stdin, not command-line arguments.
    curl_config = f'header = "PRIVATE-TOKEN: {token}"\n'

    args = [
        "curl",
        "--config",
        "-",
        "--silent",
        "--show-error",
        "--write-out",
        "\nHTTP_STATUS:%{http_code}",
    ]

    if method == "POST":
        args.extend(["--request", "POST"])

    if data:
        for key, value in data.items():
            args.extend(["--data-urlencode", f"{key}={value}"])

    args.append(f"{GITLAB_API_URL}/{endpoint.lstrip('/')}")

    try:
        output = run_command(
            args,
            input_text=curl_config,
            timeout=60,
            sensitive=True,
        )

        body, separator, status = output.rpartition("\nHTTP_STATUS:")

        if not separator:
            raise RuntimeError("Missing GitLab HTTP status")

        status_code = int(status.strip())

        if status_code >= 400:
            print(f"GitLab API error [{method} {endpoint}]: {body}")

        return status_code

    except (RuntimeError, TimeoutError, ValueError) as exc:
        raise RuntimeError("GitLab API request failed.") from exc

def gitlab_api_get(endpoint: str) -> int:
    """Perform an authenticated GET request."""
    return gitlab_api_request("GET", endpoint)

def gitlab_api_get_json(endpoint: str) -> dict:
    """Fetch and parse a JSON object from the GitLab API."""
    token = get_gitlab_token()

    # Pass the token through stdin, not command-line arguments.
    curl_config = f'header = "PRIVATE-TOKEN: {token}"\n'

    args = [
        "curl",
        "--config",
        "-",
        "--silent",
        "--show-error",
        "--fail-with-body",
        "--request",
        "GET",
        f"{GITLAB_API_URL}/{endpoint.lstrip('/')}",
    ]

    try:
        output = run_command(
            args,
            input_text=curl_config,
            timeout=60,
            sensitive=True,
        )

        response = json.loads(output)

    except (RuntimeError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            "Failed to fetch JSON from GitLab API."
        ) from exc

    if not isinstance(response, dict):
        raise TypeError(
            "GitLab API returned an unexpected JSON structure."
        )

    return response

def gitlab_api_post(
    endpoint: str,
    data: dict[str, str],
) -> int:
    """Perform an authenticated POST request."""
    return gitlab_api_request("POST", endpoint, data=data)


def ensure_gitlab_group() -> None:
    """Ensure the GitLab group 'iot' exists."""
    group_path = "iot"

    print(f"Checking GitLab Group: {group_path}")

    status = gitlab_api_get(f"groups/{group_path}")

    if status == 200:
        print(f"GitLab Group already exists: {group_path}")
        return

    if status == 404:
        print(f"Creating GitLab Group: {group_path}")

        create_status = gitlab_api_post(
            "groups",
            {
                "name": group_path,
                "path": group_path,
            },
        )

        if create_status != 201:
            raise RuntimeError(f"Group creation returned HTTP {create_status}")

        print(f"GitLab Group created: {group_path}")

        verify_status = gitlab_api_get(f"groups/{group_path}")

        if verify_status != 200:
            raise RuntimeError("Failed to verify newly created Group.")
        return

    if status in (401, 403):
        raise RuntimeError("GitLab Group access denied.")

    raise RuntimeError(f"Unexpected GitLab API status: {status}")

def ensure_gitlab_project() -> None:
    """Ensure the GitLab project 'iot/gitops' exists."""
    project_path = "iot%2Fgitops"

    print("Checking GitLab project: iot/gitops")

    status = gitlab_api_get(f"projects/{project_path}")

    if status == 200:
        print("GitLab project already exists: iot/gitops")
        return

    if status == 404:
        print("Creating GitLab project: iot/gitops")

        group_id = get_gitlab_group_id()

        create_status = gitlab_api_post(
            "projects",
            {
                "name": "gitops",
                "path": "gitops",
                "namespace_id": str(group_id),
            },
        )

        if create_status != 201:
            raise RuntimeError(
                f"GitLab project creation returned HTTP {create_status}"
            )

        verify_status = gitlab_api_get(f"projects/{project_path}")

        if verify_status != 200:
            raise RuntimeError(
                "Failed to verify newly created GitLab project."
            )

        print("GitLab project created successfully: iot/gitops")
        return

    if status in (401, 403):
        raise RuntimeError("GitLab API authentication or permission denied.")

    raise RuntimeError(f"Unexpected GitLab API status: {status}")

def configure_gitlab_api() -> None:
    """Ensure the GitLab group and verify the GitOps project."""
    print("=== Ensuring GitLab Group ===")
    ensure_gitlab_group()

    print("=== Ensuring GitLab GitOps Project ===")
    ensure_gitlab_project()

def get_gitlab_group_id() -> int:
    """Get the numeric ID of the GitLab 'iot' group."""
    group = gitlab_api_get_json("groups/iot")

    group_id = group.get("id")

    if type(group_id) is not int or group_id <= 0:
        raise ValueError("Invalid GitLab Group ID.")

    return group_id

def gitlab_api_post_json(endpoint: str, data: dict) -> int:
    """POST JSON payload to GitLab API."""
    token = get_gitlab_token()

    curl_config = (
        f'header = "PRIVATE-TOKEN: {token}"\n'
        'header = "Content-Type: application/json"\n'
    )

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            delete=False,
        ) as temp:
            json.dump(data, temp)
            temp_path = temp.name

        args = [
            "curl",
            "--config", "-",
            "--silent",
            "--show-error",
            "--request", "POST",
            "--data-binary", f"@{temp_path}",
            "--write-out", "\nHTTP_STATUS:%{http_code}",
            f"{GITLAB_API_URL}/{endpoint.lstrip('/')}",
        ]

        output = run_command(
            args,
            input_text=curl_config,
            timeout=60,
            sensitive=True,
        )

        body, separator, status = output.rpartition("\nHTTP_STATUS:")

        if not separator:
            raise RuntimeError("Missing GitLab HTTP status")

        status_code = int(status.strip())

        if status_code >= 400:
            print(f"GitLab API error [{endpoint}]: {body}")

        return status_code

    finally:
        if temp_path is not None:
            os.unlink(temp_path)
