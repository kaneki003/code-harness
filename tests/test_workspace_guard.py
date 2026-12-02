from pathlib import Path

import pytest


@pytest.fixture
def settings_mod(tmp_path, monkeypatch):
    home = tmp_path / "userhome"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    from code_harness import settings
    monkeypatch.setattr(settings, "HOME", home / ".code-harness")
    return settings, home


def test_home_folder_is_refused(settings_mod):
    settings, home = settings_mod
    assert settings.workspace_problem(home)


def test_parent_of_home_and_root_are_refused(settings_mod):
    settings, home = settings_mod
    assert settings.workspace_problem(home.parent)
    assert settings.workspace_problem(Path("/"))


def test_settings_folder_is_refused(settings_mod):
    settings, home = settings_mod
    assert settings.workspace_problem(home / ".code-harness")
    assert settings.workspace_problem(home / ".code-harness" / "projects")


def test_normal_project_folder_is_fine(settings_mod):
    settings, home = settings_mod
    project = home / "projects" / "app"
    project.mkdir(parents=True)
    assert settings.workspace_problem(project) is None