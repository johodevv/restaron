"""Cancel only operator-confirmed snapshot jobs, retaining receipts and sales.

Never cancels an in-flight send: waits for its known result to settle first.
New jobs and jobs whose immutable content changed are not eligible.
"""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import time

IDENTITY = ('id','restaurant_id','order_id','ticket_type','printer_name','raw_text','options','created_at')
OPEN_STATES = ('pending','printing','uncertain','paused')


def read_jobs(database, ids=None):
    path=Path(database).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.row_factory=sqlite3.Row
        if ids is None:
            return [dict(r) for r in db.execute("SELECT * FROM print_jobs WHERE status IN ('pending','printing','uncertain','paused') ORDER BY id")]
        return [dict(r) for r in db.execute('SELECT * FROM print_jobs WHERE id IN ('+','.join('?'*len(ids))+') ORDER BY id',ids)] if ids else []


def cancel_confirmed(database, snapshot, reason, *, apply=False, settle_seconds=30, backup_dir=None):
    database=Path(database).resolve(strict=True);snapshot=Path(snapshot).resolve(strict=True)
    if database==snapshot:raise ValueError('Reference snapshot must be separate from the working database')
    reference={r['id']:r for r in read_jobs(snapshot)}
    ids=sorted(reference)
    def validate(rows):
        if {r['id'] for r in rows}!=set(ids):raise ValueError('Snapshot job IDs no longer match')
        if any(any(r[key]!=reference[r['id']][key] for key in IDENTITY) for r in rows):
            raise ValueError('A confirmed job changed since the reference snapshot')
        if any(r['status'] not in OPEN_STATES+('cancelled',) for r in rows):
            raise ValueError('A job has completed; inspect its delivery before proceeding')
    rows=read_jobs(database,ids);validate(rows)
    if not apply:return {'eligible_ids':ids,'apply':False}
    if not reason or len(reason.strip())<10:raise ValueError('An explicit operator confirmation reason is required')
    backup=Path(backup_dir or database.parent/'zaxira')/('test_print_cleanup_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.db')
    backup.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)
        if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('Pre-change backup failed verification')
    deadline=time.monotonic()+settle_seconds
    while True:
        with closing(sqlite3.connect(database,timeout=30)) as db:
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON');db.execute('BEGIN IMMEDIATE')
            rows=[dict(r) for r in db.execute('SELECT * FROM print_jobs WHERE id IN ('+','.join('?'*len(ids))+')',ids)] if ids else []
            validate(rows)
            for row in rows:
                if row['status'] not in ('pending','uncertain','paused'):continue
                db.execute("UPDATE print_jobs SET status='cancelled',alerted=0,last_error=? WHERE id=?",
                    ("Foydalanuvchi tasdiqlagan sinov cheki: chop etish bekor qilindi",row['id']))
                db.execute('''INSERT INTO audit_logs(restaurant_id,user_name,user_role,action,entity_type,entity_id,details)
                    VALUES (?,'Operator confirmation','owner','confirmed_test_print_cancelled','print_job',?,?)''',
                    (row['restaurant_id'],str(row['id']),json.dumps({'reason':reason,'previous_status':row['status'],'attempts':row['attempts']},ensure_ascii=False)))
            db.commit()
        remaining=[r['id'] for r in read_jobs(database,ids) if r['status']!='cancelled']
        if not remaining or time.monotonic()>=deadline:
            return {'confirmed_count':len(ids),'cancelled_count':len(ids)-len(remaining),
                    'in_flight_ids':remaining,'backup':str(backup)}
        time.sleep(0.2)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True);parser.add_argument('--snapshot',required=True)
    parser.add_argument('--confirmed-reason',default='');parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    result=cancel_confirmed(args.database,args.snapshot,args.confirmed_reason,apply=args.apply)
    print(json.dumps(result,ensure_ascii=False))
    return 2 if result.get('in_flight_ids') else 0


if __name__=='__main__':raise SystemExit(main())
