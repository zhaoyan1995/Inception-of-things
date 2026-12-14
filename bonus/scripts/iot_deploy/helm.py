import tempfile
from pathlib import Path

from iot_deploy.commands import run_command
from iot_deploy.config import CONFS_DIR, GITLAB_NAMESPACE
from iot_deploy.k8s import wait_rollout


def parse_chart_version(chart_output: str) -> str:
    """Extract the version field from 'helm show chart' output"""
    for line in chart_output.splitlines():
        if line.startswith("version:"):
            return line.split(":", 1)[1].strip()
    raise RuntimeError("Chart version not found.")

def helm_lint(chart_path: Path, values_path: Path) -> None:
    """Validate a Helm chart with the given values file."""
    run_command(
        ["helm", "lint", str(chart_path), "-f", str(values_path)],
        timeout=120,
    )

def helm_upgrade_install(
    release: str,
    chart_path: Path,
    values_path: Path,
    *,
    namespace: str = GITLAB_NAMESPACE,
    helm_timeout: str = "5m",
    command_timeout: int = 360,
) -> None:
    """Install or upgrade a Helm release."""
    run_command(
        [
            "helm",
            "upgrade",
            "--install",
            release,
            str(chart_path),
            "--namespace",
            namespace,
            "--values",
            str(values_path),
            "--wait",
            "--timeout",
            helm_timeout,
        ],
        timeout=command_timeout,
    )

def deploy_garage() -> None:
    """ Clone, validate and deploy the Garage Helm chart."""
    with tempfile.TemporaryDirectory() as tmpdir: 
        garage_source_dir = Path(tmpdir)

        run_command(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                "v2.4.1",
                "https://git.deuxfleurs.fr/Deuxfleurs/garage.git",
                str(garage_source_dir),
            ],
            timeout=120,
        )

        garage_chart = garage_source_dir / "script/helm/garage"

        chart_output = run_command(
                ["helm", "show", "chart", str(garage_chart)], timeout=60)
        chart_version = parse_chart_version(chart_output)

        if chart_version != "0.10.2":
            raise RuntimeError(f"Unexpected Garage Chart version: {chart_version}")
        
        values_path = CONFS_DIR / "garage-values.yaml"
        helm_lint(garage_chart, values_path)
        helm_upgrade_install(
            "garage",
            garage_chart,
            values_path,
            namespace=GITLAB_NAMESPACE,
            helm_timeout="5m",
            command_timeout=360,
        )
        wait_rollout("statefulset/garage", namespace=GITLAB_NAMESPACE, timeout=300)      

def deploy_gitlab() -> None:
    """Preparing GitLab Helm Chart"""
    run_command(["helm", "repo", "add", "gitlab", "https://charts.gitlab.io/", "--force-update"],
        timeout=120,
    )
    run_command(["helm", "repo", "update", "gitlab"], timeout=120)

    with tempfile.TemporaryDirectory() as tmpdir: 
        gitlab_chart_dir = Path(tmpdir)

        run_command(["helm", "pull", "gitlab/gitlab", "--version", "10.6.3", "--untar", "--untardir", str(gitlab_chart_dir)],
            timeout=180,
        )

        gitlab_chart = gitlab_chart_dir / "gitlab"

        value_path = CONFS_DIR / "gitlab-values.yaml"

        helm_lint(gitlab_chart, value_path)

        helm_upgrade_install(
            "gitlab",
            gitlab_chart,
            value_path,
            namespace=GITLAB_NAMESPACE,
            helm_timeout="15m",
            command_timeout=960,
        )

    workloads = (
        "deployment/gitlab-webservice-default",
        "deployment/gitlab-sidekiq-all-in-1-v2",
        "deployment/gitlab-gitlab-shell",
        "deployment/gitlab-kas",
        "statefulset/gitlab-gitaly",
        "deployment/gitlab-toolbox",
    )

    for workload in workloads:
        wait_rollout(workload, namespace=GITLAB_NAMESPACE, timeout=300)      


