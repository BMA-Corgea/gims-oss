"""A backup takes one project's folder, whatever name it is asked for."""
from __future__ import annotations

import pytest

import api.routers.backup.paths as paths
from api.routers.backup.models import BackupNowRequest
from api.routers.backup.routes_backups import backup_now, list_backups
from core.errors import AppError


def test_backup_refuses_a_name_that_leads_out_of_projects(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "_projects_root", lambda: tmp_path / "projects")
    monkeypatch.setattr(paths, "_backups_root", lambda: tmp_path / "backups")
    ordinary = "Café v1.2 (été)"
    (tmp_path / "projects" / ordinary).mkdir(parents=True)
    (tmp_path / "beside.txt").write_text("not part of any project")

    for name in ("..", ".", "", " ", "../projects", f"{ordinary}/..", str(tmp_path)):
        with pytest.raises(AppError) as refused:
            backup_now(BackupNowRequest(project=name, type="sqlite"))
        assert refused.value.code == "INVALID_PROJECT_NAME", name
        with pytest.raises(AppError):
            list_backups(name)
    assert not (tmp_path / "backups").exists()  # nothing was written

    made = backup_now(BackupNowRequest(project=ordinary, type="sqlite"))
    assert made["folder"].startswith((tmp_path / "backups" / ordinary).as_posix())
