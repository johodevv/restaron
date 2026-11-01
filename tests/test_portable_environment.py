from pathlib import Path
import sys
from unittest.mock import patch
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.prepare_python import prepare_environment,environment_works


def test_rebuild_in_a_new_folder_preserves_database_settings_and_old_environment(tmp_path):
    root=tmp_path/'New computer folder !';backend=root/'backend';backend.mkdir(parents=True)
    database=backend/'restaron.db';database.write_bytes(b'private database unchanged')
    settings=backend/'.env';settings.write_text('PRIVATE_SETTING=keep')
    old=backend/'.venv';old.mkdir();(old/'previous.txt').write_text('old runtime')
    result=prepare_environment(root)
    assert environment_works(backend/'.venv')
    assert (Path(result['previous_environment'])/'previous.txt').read_text()=='old runtime'
    assert database.read_bytes()==b'private database unchanged'
    assert settings.read_text()=='PRIVATE_SETTING=keep'
    assert prepare_environment(root)=={'environment':'ready'}


def test_check_only_never_moves_or_creates_files(tmp_path):
    (tmp_path/'backend/.venv').mkdir(parents=True)
    with pytest.raises(RuntimeError):prepare_environment(tmp_path,check_only=True)
    assert not (tmp_path/'backups').exists()
    assert (tmp_path/'backend/.venv').exists()
