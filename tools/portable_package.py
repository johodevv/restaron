"""Build a private Windows transfer ZIP from committed code and a verified snapshot.

No live database/WAL files, old virtual environments or runtime process files
are copied. A fresh Git checkout retains update support on the new computer.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import io
import re
from pathlib import PureWindowsPath
from urllib.parse import urlsplit, urlunsplit
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from tools.recovery_bundle import verify_bundle,sha256


def portable_settings(text):
    """The snapshot is installed at canonical paths, regardless of old PC paths."""
    from dotenv import dotenv_values
    values = dotenv_values(stream=io.StringIO(text))
    pdf_leaf = PureWindowsPath(values.get('PDF_ARCHIVE_DIR') or 'PDFs').name
    if pdf_leaf in ('', '.', '..'):
        raise ValueError('Invalid PDF archive directory in transfer settings')
    replacements = {'DATABASE_URL':'sqlite+aiosqlite:///./restaron.db',
                    'SYNC_DATABASE_URL':'sqlite:///./restaron.db',
                    'SQLITE_DB_PATH':'./restaron.db', 'UPLOAD_DIR':'uploads',
                    'PDF_ARCHIVE_DIR':'receipts_archive/'+pdf_leaf, 'BACKUP_DIR':'zaxira'}
    for key, value in replacements.items():
        pattern = r'(?m)^\s*(?:export\s+)?'+re.escape(key)+r'\s*=.*$'
        line = key+'='+value
        if re.search(pattern, text):
            text = re.sub(pattern, lambda match:line, text)
        else:
            text = text.rstrip('\r\n')+'\n'+line+'\n'
    return text


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],stderr=subprocess.PIPE,text=True).strip()


def build_package(root,bundle,output):
    root=Path(root).resolve(strict=True);bundle=Path(bundle).resolve(strict=True);output=Path(output).resolve()
    manifest=verify_bundle(bundle)
    if not output.is_relative_to(root/'backups'):
        raise ValueError('Private transfer packages must remain inside project/backups')
    subprocess.run(['git','-C',str(root),'diff','--quiet','HEAD'],check=True)
    branch=git(root,'branch','--show-current')
    if not branch:raise ValueError('A committed named branch is required')
    remote=urlsplit(git(root,'remote','get-url','origin'))
    if remote.scheme!='https' or remote.hostname!='github.com':
        raise ValueError('Expected a GitHub HTTPS origin')
    safe_remote=urlunsplit(('https','github.com',remote.path,'',''))
    output.mkdir(parents=True,exist_ok=False)
    project=output/'RestAron'
    subprocess.run(['git','clone','--no-hardlinks','--single-branch','--branch',branch,str(root),str(project)],
                   check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    git(project,'remote','set-url','origin',safe_remote)
    for name in manifest['files']:
        if name=='database.db':target=Path('backend/restaron.db')
        elif name=='settings':target=Path('backend/.env')
        elif name=='frontend_settings':target=Path('frontend/.env')
        elif name=='tunnel_settings':target=Path('tunnel_sozlama.txt')
        elif name.startswith('uploads/'):target=Path('backend')/name
        elif name.startswith('receipts_archive/'):target=Path('backend')/name
        else:raise ValueError('Unknown snapshot payload')
        destination=project/target
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(bundle/name,destination)
        if sha256(destination)!=manifest['files'][name]:raise ValueError('Transfer payload mismatch')
        if name == 'settings':
            destination.write_text(portable_settings(destination.read_text(encoding='utf-8-sig')), encoding='utf-8')
    cloudflared=root/'cloudflared.exe'
    if not cloudflared.is_file():raise ValueError('cloudflared.exe is required for the configured tunnel')
    shutil.copy2(cloudflared,project/'cloudflared.exe')
    shutil.copytree(bundle,project/'backups/transfer_initial')
    # Exclude any fresh-checkout runtime metadata accidentally tracked in old history.
    for name in ('server_pids.json','server_status.json','SERVER_ONLINE_URL.txt','server.log','uvicorn.log'):
        path=project/name
        if path.is_file():path.unlink()
    hashes={}
    for path in sorted(project.rglob('*')):
        if path.is_symlink():raise ValueError('Linked transfer files are not supported')
        if path.is_file():hashes[path.relative_to(project).as_posix()]=sha256(path)
    transfer={'version':1,'commit':git(project,'rev-parse','HEAD'),'branch':branch,'files':hashes}
    # Keep transfer metadata ignored so normal GitHub updates see a clean checkout.
    (project/'backups/TRANSFER_MANIFEST.json').write_text(json.dumps(transfer,indent=2),encoding='utf-8')
    archive=output/'RestAron_Windows.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zipped:
        for path in sorted(project.rglob('*')):
            if path.is_file():zipped.write(path,'RestAron/'+path.relative_to(project).as_posix())
    verify_package(archive)
    return archive


def verify_package(archive):
    with zipfile.ZipFile(archive) as zipped:
        data=json.loads(zipped.read('RestAron/backups/TRANSFER_MANIFEST.json'))
        actual=set(zipped.namelist())
        expected={'RestAron/'+name for name in data['files']}|{'RestAron/backups/TRANSFER_MANIFEST.json'}
        if actual!=expected or len(zipped.namelist())!=len(expected):raise ValueError('Transfer archive file list mismatch')
        for name,expected_hash in data['files'].items():
            path=Path(name)
            if path.is_absolute() or '..' in path.parts:raise ValueError('Unsafe transfer path')
            digest=hashlib.sha256()
            with zipped.open('RestAron/'+name) as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
            if digest.hexdigest()!=expected_hash:raise ValueError('Transfer archive checksum mismatch')
        return {'commit':data['commit'],'files':len(data['files']),'verified':True}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args()
    archive=build_package(Path(__file__).resolve().parents[1],args.bundle,args.output)
    print(json.dumps({'archive':str(archive),**verify_package(archive)}))


if __name__=='__main__':main()
