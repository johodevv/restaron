from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import frontend_build as build
from test_frontend_build import project


def test_changed_bundle_content_is_detected_even_if_index_is_unchanged(project):
    root, frontend, staging = project
    build.publish_build(root, staging, build.source_fingerprint(frontend))
    (frontend/'dist/assets/new.js').write_text('corrupted asset')
    assert not build.build_is_current(frontend)


def test_recent_chunks_survive_but_verified_expired_chunks_are_bounded(project):
    root, frontend, staging = project
    start = datetime(2026,11,1,tzinfo=timezone.utc)
    for day in range(12):
        for f in (staging/'assets').iterdir(): f.unlink()
        name = f'chunk{day}.js'
        (staging/'assets'/name).write_text('bundle '+str(day))
        (staging/'index.html').write_text(f'<script src="/assets/{name}"></script>')
        build.publish_build(root, staging, build.source_fingerprint(frontend), now=start+timedelta(days=day))
    dist = frontend/'dist/assets'
    assert (dist/'chunk11.js').exists()
    assert (dist/'chunk5.js').exists()  # Retired less than seven days ago.
    assert not (dist/'chunk0.js').exists()
    assert not (dist/'chunk1.js').exists()
    assert len(list(dist.iterdir())) <= 10
    assert len(list((root/'backups').glob('frontend_before_update_*'))) <= 9


def test_modified_or_unknown_retired_file_is_never_removed(project):
    root, frontend, staging = project
    now = datetime(2026,11,1,tzinfo=timezone.utc)
    build.publish_build(root, staging, build.source_fingerprint(frontend), now=now)
    (frontend/'dist/assets/new.js').write_text('changed locally')
    (staging/'assets/new.js').unlink()
    (staging/'assets/next.js').write_text('next')
    (staging/'index.html').write_text('<script src="/assets/next.js"></script>')
    build.publish_build(root, staging, build.source_fingerprint(frontend), now=now+timedelta(days=1))
    build.publish_build(root, staging, build.source_fingerprint(frontend), now=now+timedelta(days=10))
    assert (frontend/'dist/assets/new.js').read_text() == 'changed locally'


@pytest.mark.parametrize('metadata', ['[]','null','{"files": {}}'])
def test_malformed_previous_manifest_does_not_block_safe_rebuild(project, metadata):
    root,frontend,staging = project
    (frontend/'dist'/build.MANIFEST).write_text(metadata)
    assert not build.build_is_current(frontend)
    build.publish_build(root,staging,build.source_fingerprint(frontend))
    assert build.build_is_current(frontend)


def test_staging_in_published_directory_is_rejected_before_changes(project):
    root,frontend,_ = project
    before = (frontend/'dist/index.html').read_bytes()
    with pytest.raises(ValueError,match='overlap'):
        build.publish_build(root,frontend/'dist',build.source_fingerprint(frontend))
    assert (frontend/'dist/index.html').read_bytes()==before
