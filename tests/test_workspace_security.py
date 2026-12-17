import pytest
from fastapi import HTTPException

from cortexx_core.workspaces import workspace_directory


def test_workspace_rejects_unknown_or_malformed_ids(tmp_path):
    with pytest.raises(HTTPException) as exc:
        workspace_directory(tmp_path, "../outside", {})
    assert exc.value.status_code == 404


def test_workspace_requires_known_session(tmp_path):
    with pytest.raises(HTTPException) as exc:
        workspace_directory(tmp_path, "c" * 32, {})
    assert exc.value.status_code == 404
