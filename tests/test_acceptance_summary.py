import json
from tools.summarize_acceptance import summarize


def write_run(tmp_path, verified=True, missing=False):
    phases={name:{'ms':{'p95':100}} for name in ('create','add','send','screen_reads','checkout')}
    if missing:
        phases.pop('checkout')
    rows=[{'waiters':30,'repeat':i,'peak':{},'phases':phases} for i in (1,2,3)]
    (tmp_path/'results.json').write_text(json.dumps({'verified':verified,'expected_orders':1,'rounds':rows}))
    events=[{'job_id':identity,'phase':phase,'monotonic_seconds':index}
        for identity in range(1,5) for index,phase in enumerate(
            ('enqueue_commit','claim_commit','transport_start','transport_end','completion_commit'))]
    (tmp_path/'print_lifecycle.json').write_text(json.dumps({'events':events,'discarded':0}))


def test_fast_error_responses_or_missing_checkout_cannot_pass_acceptance(tmp_path):
    write_run(tmp_path,verified=False)
    assert summarize(tmp_path)['thirty_user_api_gate_pass'] is False
    write_run(tmp_path,missing=True)
    assert summarize(tmp_path)['thirty_user_api_gate_pass'] is False


def test_missing_or_discarded_printer_samples_cannot_pass_queue_gate(tmp_path):
    write_run(tmp_path)
    assert summarize(tmp_path)['thirty_user_api_gate_pass'] is True
    metrics=tmp_path/'print_lifecycle.json'
    data=json.loads(metrics.read_text())
    data['events'].pop()
    metrics.write_text(json.dumps(data))
    result=summarize(tmp_path)
    assert not result['printer_metrics_complete'] and not result['printer_queue_provisional_10s_pass']
