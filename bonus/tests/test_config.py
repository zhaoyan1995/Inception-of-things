from iot_deploy.config import PROJECT_ROOT


def test_project_root():
    assert (PROJECT_ROOT / "confs").is_dir()
    assert (PROJECT_ROOT / "scripts").is_dir()
