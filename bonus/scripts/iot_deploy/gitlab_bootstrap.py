from __future__ import annotations

from iot_deploy.commands import run_command
from iot_deploy.config import GITLAB_NAMESPACE
from iot_deploy.k8s import create_secret, get_secret_field, secret_exists

TOKEN_SECRET = "gitlab-api-token"
TOOLBOX_DEPLOYMENT = "deployment/gitlab-toolbox"

# Ruby is passed to the container over stdin, not via a shell command string.
# Only the token is emitted on stdout. No user-provided strings are interpolated.
CREATE_TOKEN_RUBY = """
require 'securerandom'
user = User.find_by!(username: 'root')
raw_token = SecureRandom.hex(32)
pat = user.personal_access_tokens.build(
  name: 'iot-deploy',
  scopes: ['api'],
  expires_at: 30.days.from_now.to_date
)
pat.set_token(raw_token)
pat.save!
STDOUT.write(raw_token)
"""


def create_gitlab_api_token() -> str:
    """Create a root PAT using GitLab Rails runner inside Toolbox.

    Requires a functioning GitLab installation and an accessible Toolbox.
    """
    token = run_command(
        [
            "kubectl", "exec", "-i", "-n", GITLAB_NAMESPACE,
            TOOLBOX_DEPLOYMENT, "--",
            "gitlab-rails", "runner", "-",
        ],
        input_text=CREATE_TOKEN_RUBY,
        timeout=180,
        sensitive=True,
    ).strip()
    if len(token) != 64 or any(ch not in "0123456789abcdef" for ch in token):
        raise RuntimeError("GitLab Rails runner returned an invalid token.")
    return token


def ensure_gitlab_api_token() -> None:
    """Reuse an existing token Secret or create it once, without printing it.

    Existing tokens are checked for presence, not API validity. Verify API
    access separately after starting gitlab_port_forward().
    """
    if secret_exists(TOKEN_SECRET, GITLAB_NAMESPACE):
        get_secret_field(TOKEN_SECRET, "token", GITLAB_NAMESPACE)
        print("GitLab API token Secret already exists.")
        return

    token = create_gitlab_api_token()
    create_secret(TOKEN_SECRET, {"token": token}, GITLAB_NAMESPACE)
    print("GitLab API token Secret created.")


def verify_gitlab_api_token() -> None:
    """Verify the token against GitLab; requires active port-forward :8180."""
    from iot_deploy.gitlab_api import gitlab_api_get

    status = gitlab_api_get("user")
    if status != 200:
        raise RuntimeError(f"GitLab API token verification failed (HTTP {status}).")


