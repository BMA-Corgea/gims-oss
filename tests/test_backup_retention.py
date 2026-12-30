"""The backup clean-up deletes old backups of one project, and nothing else."""
from __future__ import annotations

import pytest

import api.routers.backup.paths as paths
import api.routers.backup.scheduling as scheduling
from core.errors import AppError


def test_clean_up_deletes_only_inside_the_projects_backups(tmp_path, monkeypatch):
    backups = tmp_path / "backups"
    monkeypatch.setattr(paths, "_backups_root", lambda: backups)
    monkeypatch.setattr(scheduling, "_backups_root", lambda: backups)
    for folder in ("neighbour/a", "neighbour/b", "elsewhere/c", "elsewhere/d",
                   "backups/Demo/2024-01-01/old", "backups/Demo/2024-01-02/new"):
        (tmp_path / folder).mkdir(parents=True)

    with pytest.raises(AppError) as refused:
        scheduling._apply_retention("..", 1)
    assert refused.value.code == "INVALID_PROJECT_NAME"

    (backups / "Demo" / "2023-01-01").symlink_to(tmp_path / "elsewhere", target_is_directory=True)
    (backups / "Linked").symlink_to(tmp_path, target_is_directory=True)
    scheduling._apply_retention("Demo", 1)
    scheduling._apply_retention("Linked", 1)

    left = {p.relative_to(tmp_path).as_posix() for p in tmp_path.glob("*/*")}
    assert {"neighbour/a", "neighbour/b", "elsewhere/c", "elsewhere/d"} <= left
    assert not (backups / "Demo/2024-01-01/old").exists()  # the ordinary clean-up still happens
    assert (backups / "Demo/2024-01-02/new").exists()
