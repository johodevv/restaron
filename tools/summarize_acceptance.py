"""Summarize a completed isolated run; accounting and speed are separate gates."""
import argparse
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path


def percentile(values, fraction=.95):
    values=sorted(values)
    if not values:
        return None
    index=(len(values)-1)*fraction
    lower=int(index)
    return round(values[lower]+(values[min(lower+1,len(values)-1)]-values[lower])*(index-lower),3)


def kitchen_confirmation_time(state, jobs):
    """Both processes run locally and timestamp events with perf_counter()."""
    requests = state / 'requests.json'
    database = state / 'acceptance_test.db'
    if not requests.is_file() or not database.is_file():
        return None
    starts = {}
    for row in json.loads(requests.read_text(encoding='utf-8')):
        match = re.fullmatch(r'/orders/(\d+)/send-to-kitchen', row['path'].partition('?')[0])
        if match and row['status'] == 200 and 'started_monotonic_seconds' in row:
            starts[int(match[1])] = row['started_monotonic_seconds']
    if not starts:
        return None
    ends = {}
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        for identity, order in db.execute("SELECT id, order_id FROM print_jobs WHERE ticket_type IN ('kitchen','bar')"):
            timestamps = jobs.get(identity, {}).get('transport_end', [])
            if order in starts and len(timestamps) == 1:
                ends.setdefault(order, []).append(timestamps[0])
    # This load fixture routes each confirmed order to exactly three stations.
    durations = [(max(times) - starts[order]) * 1000 for order, times in ends.items() if len(times) == 3]
    return {'orders': len(durations), 'complete': len(durations) == len(starts),
            'p95_ms': percentile(durations), 'max_ms': round(max(durations), 3) if durations else None}


def summarize(state):
    result=json.loads((state/'results.json').read_text(encoding='utf-8'))
    metrics=json.loads((state/'print_lifecycle.json').read_text(encoding='utf-8'))
    jobs={}
    for event in metrics['events']:
        jobs.setdefault(event['job_id'],{}).setdefault(event['phase'],[]).append(event['monotonic_seconds'])
    stages=('enqueue_commit','claim_commit','transport_start','transport_end','completion_commit')
    complete=[{phase:values[phase][0] for phase in stages} for values in jobs.values()
              if all(len(values.get(phase,[]))==1 for phase in stages)]
    intervals={}
    for label,start,end in [('queue_wait','enqueue_commit','transport_start'),
            ('transport','transport_start','transport_end'),
            ('completion_wait','transport_end','completion_commit'),
            ('persisted_completion','enqueue_commit','completion_commit')]:
        values=[(job[end]-job[start])*1000 for job in complete]
        intervals[label]={'count':len(values),'p95_ms':percentile(values),'max_ms':round(max(values),3) if values else None}
    expected=result['expected_orders']*4
    rows=[]
    for run in result['rounds']:
        latency={name:run['phases'].get(name,{}).get('ms',{}).get('p95')
                 for name in ('create','add','send','screen_reads','checkout')}
        rows.append({'waiters':run['waiters'],'repeat':run['repeat'], 'p95_ms':latency,
                     'api_speed_pass':all(value is not None and value<=2000 for value in latency.values()),
                     'resources':run['peak']})
    thirty=[row for row in rows if row['waiters']==30]
    return {'accounting_and_transport_pass':result.get('verified',False),'rounds':rows,
            'thirty_user_api_gate_pass':bool(result.get('verified') and len(thirty)==3
                and all(row['api_speed_pass'] for row in thirty)),
            'printer_lifecycle':intervals,'printer_metrics_complete':len(complete)==expected and not metrics['discarded'],
            'discarded_events':metrics['discarded'],
            'printer_queue_provisional_10s_pass':len(complete)==expected and not metrics['discarded']
                and intervals['queue_wait']['p95_ms'] is not None and intervals['queue_wait']['p95_ms']<=10000,
            'kitchen_request_to_last_transport':kitchen_confirmation_time(state, jobs),
            'physical_printing_verified':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('state',type=Path)
    args=parser.parse_args()
    summary=summarize(args.state.resolve(strict=True))
    (args.state/'acceptance_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))
