"""Launch copied application code from a different path and working directory."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_copied_backend_uses_local_env_and_can_back_up_and_restore(tmp_path):
    root = tmp_path/'Destination PC folder !'
    backend = root/'backend'
    backend.mkdir(parents=True)
    for name in ('app','tools'):
        shutil.copytree(ROOT/'backend'/name, backend/name,
                        ignore=shutil.ignore_patterns('__pycache__'))
    (backend/'.env').write_text('SECRET_KEY=synthetic-portable-test-key-at-least-32-characters\n'
        'DATABASE_URL=sqlite+aiosqlite:///./data/sales.db\n'
        'SYNC_DATABASE_URL=sqlite:///./data/sales.db\n'
        'UPLOAD_DIR=media\nPDF_ARCHIVE_DIR=receipts/PDFs\n'
        'BACKUP_DIR=zaxira\nBACKUP_EXTRA_DIR=../second-copy\nAUTO_SEED=false\n')
    runner = root/'acceptance.py'
    runner.write_text('''
import asyncio,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'backend'))
from app.core.config import settings,BACKEND_DIR
from app.core.database import create_tables,AsyncSessionLocal,engine
from app.core.security import get_password_hash
from app.models import Restaurant,User
async def seed():
 await create_tables()
 async with AsyncSessionLocal() as db:
  db.add(Restaurant(id=1,name='TRANSFER TEST',slug='transfer-test'))
  await db.flush()
  db.add(User(id=1,restaurant_id=1,role='admin',username='transfer_admin',full_name='Test',
      hashed_password=get_password_hash('TransferOnly2026!'),is_active=True,is_approved=True))
  await db.commit()
 await engine.dispose()
asyncio.run(seed())
from app.main import app
from fastapi.testclient import TestClient
with TestClient(app) as client:
 login=client.post('/api/v1/auth/login',json={'username':'transfer_admin','password':'TransferOnly2026!'})
 assert login.status_code==200,login.text
 headers={'Authorization':'Bearer '+login.json()['access_token']}
 state=client.get('/api/v1/pos/state?restaurant_id=1',headers=headers)
 assert state.status_code==200,state.text
 assert state.json()['tables']==[]
 assert client.get('/health').json()['ready']
from app.core.maintenance import backup_cycle,backup_status
from tools.recovery_bundle import verify_bundle,restore_isolated
backup_cycle()
root=Path(BACKEND_DIR).parent
bundle=next((Path(settings.BACKUP_DIR)).glob('full_*'))
verified=verify_bundle(bundle)
assert verified['baseline']['tables']['users']['rows']==1
assert verify_bundle(root/'second-copy'/bundle.name)==verified
restore_isolated(bundle,root/'isolated-restored')
assert (root/'isolated-restored/database.db').is_file()
assert (Path(BACKEND_DIR)/'data/sales.db').is_file()
assert backup_status()['last_error'] is None
print('PORTABLE_RUNTIME_OK: login, POS, health, local/extra backups, isolated restore; no physical print')
''',encoding='utf-8')
    env = {key:value for key,value in os.environ.items() if key.upper() not in {
        'DATABASE_URL','SYNC_DATABASE_URL','SQLITE_DB_PATH','UPLOAD_DIR','PDF_ARCHIVE_DIR',
        'BACKUP_DIR','BACKUP_EXTRA_DIR','SECRET_KEY','AUTO_SEED','PYTHONPATH'}}
    result = subprocess.run([sys.executable,'-B',str(runner)],cwd=tmp_path,env=env,
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)
    assert result.returncode==0, result.stdout+'\n'+result.stderr
    assert 'PORTABLE_RUNTIME_OK' in result.stdout
    assert not (tmp_path/'restaron.db').exists()
