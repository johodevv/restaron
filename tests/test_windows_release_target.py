import importlib.util
import json
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_target', ROOT / 'tools/windows_release_target.py')
target = importlib.util.module_from_spec(spec)
spec.loader.exec_module(target)


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], capture_output=True,
                          text=True, check=True, timeout=20).stdout.strip()


@pytest.fixture
def venue(tmp_path):
    repo = tmp_path / 'venue with spaces'
    repo.mkdir()
    git(repo, 'init', '-q', '-b', target.BRANCH)
    git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'Installed')
    # Use Git's local URL rewrite so the real fetch runs without network/auth.
    remote = tmp_path / 'release.git'
    subprocess.run(['git', 'clone', '--bare', str(repo), str(remote)], check=True,
                   capture_output=True, timeout=20)
    url = 'https://github.com/johodevv/restaron.git'
    git(repo, 'remote', 'add', 'origin', url)
    git(repo, 'config', 'url.' + remote.as_posix() + '.insteadOf', url)
    git(repo, 'config', 'branch.' + target.BRANCH + '.remote', 'origin')
    git(repo, 'config', 'branch.' + target.BRANCH + '.merge', 'refs/heads/codex/pos-reporting-integration')
    return repo, remote


def test_inspection_is_read_only_with_wrong_old_upstream(venue):
    repo, _ = venue
    config = (repo / '.git/config').read_bytes()
    state = target.inspect(repo)
    assert state['merge'] == 'refs/heads/codex/pos-reporting-integration'
    assert (repo / '.git/config').read_bytes() == config
    assert not (repo / 'backups').exists()


def test_real_fetch_repairs_only_tracking_not_head_files_or_database(venue):
    repo, remote = venue
    old_head = git(repo, 'rev-parse', 'HEAD')
    git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'New release')
    new_head = git(repo, 'rev-parse', 'HEAD')
    git(repo, 'push', str(remote), target.BRANCH)
    # Restore only the fixture's branch pointer, without checkout/reset.
    git(repo, 'update-ref', 'refs/heads/' + target.BRANCH, old_head)
    (repo / 'backend').mkdir()
    for name in ('.env', 'restaron.db'):
        (repo / 'backend' / name).write_bytes(b'venue data must stay')
    result = target.repair(repo, repo / 'backups/target')
    assert result == new_head[:12]
    assert git(repo, 'rev-parse', 'HEAD') == old_head
    assert git(repo, 'rev-parse', '@{upstream}') == new_head
    assert target.inspect(repo)['merge'] == target.MERGE
    saved = json.loads((repo / 'backups/target/git_tracking_before.json').read_text())
    assert saved['merge'] == 'refs/heads/codex/pos-reporting-integration'
    for name in ('.env', 'restaron.db'):
        assert (repo / 'backend' / name).read_bytes() == b'venue data must stay'


def test_failed_fetch_does_not_change_tracking(venue):
    repo, remote = venue
    git(remote, 'update-ref', '-d', 'refs/heads/' + target.BRANCH)
    before = (repo / '.git/config').read_bytes()
    with pytest.raises(target.TargetError):
        target.repair(repo, repo / 'backups/failed')
    assert (repo / '.git/config').read_bytes() == before


@pytest.mark.parametrize('problem', ['wrong-repo', 'wrong-branch', 'detached', 'external-backup'])
def test_unsafe_target_is_rejected_without_config_changes(venue, tmp_path, problem):
    repo, _ = venue
    if problem == 'wrong-repo':
        git(repo, 'config', 'remote.origin.url', 'https://TOKEN_MUST_STAY_PRIVATE@example.invalid/repo')
    elif problem == 'wrong-branch':
        git(repo, 'branch', '-m', 'main')
    elif problem == 'detached':
        git(repo, 'checkout', '--detach')
    before = (repo / '.git/config').read_bytes()
    backup = tmp_path / 'outside' if problem == 'external-backup' else repo / 'backups/rejected'
    with pytest.raises(target.TargetError) as error:
        target.repair(repo, backup)
    assert 'TOKEN_MUST_STAY_PRIVATE' not in str(error.value)
    assert (repo / '.git/config').read_bytes() == before
    assert not backup.exists()


def test_missing_tracking_is_repaired(venue):
    repo, _ = venue
    git(repo, 'config', '--unset', 'branch.' + target.BRANCH + '.merge')
    target.repair(repo, repo / 'backups/missing')
    assert target.inspect(repo)['merge'] == target.MERGE


def test_package_minimum_commit_rejects_older_remote_before_tracking_change(venue):
    repo, _ = venue
    git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
        '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', 'Package release not yet on remote')
    minimum = git(repo, 'rev-parse', 'HEAD')
    before = (repo / '.git/config').read_bytes()
    with pytest.raises(target.TargetError):
        target.repair(repo, repo / 'backups/stale-release', minimum)
    assert (repo / '.git/config').read_bytes() == before


def test_package_minimum_commit_accepts_same_release(venue):
    repo, _ = venue
    minimum = git(repo, 'rev-parse', 'HEAD')
    assert target.repair(repo, repo / 'backups/current-release', minimum) == minimum[:12]
