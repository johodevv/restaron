"""Bounded, payload-free print lifecycle evidence; never changes delivery state."""
from collections import deque
from time import perf_counter
from sqlalchemy import event
from sqlalchemy.orm import Session

events = deque(maxlen=16384)
total_events = 0


def record(job_id, phase):
    global total_events
    events.append({'job_id':job_id, 'phase':phase, 'monotonic_seconds':perf_counter()})
    total_events += 1


@event.listens_for(Session, 'after_flush')
def remember_enqueued_jobs(session, flush_context):
    from app.models.print_job import PrintJob
    pending = session.info.setdefault('_print_telemetry_pending', {})
    for job in session.new:
        if isinstance(job, PrintJob) and job.id is not None:
            pending[job.id] = job


@event.listens_for(Session, 'after_commit')
def record_enqueue_commit(session):
    if session.in_nested_transaction():
        return  # A savepoint release is not a durable enqueue.
    for identity in session.info.pop('_print_telemetry_pending', {}):
        record(identity, 'enqueue_commit')


@event.listens_for(Session, 'after_rollback')
def discard_rolled_back_jobs(session):
    if not session.in_nested_transaction():
        session.info.pop('_print_telemetry_pending', None)


@event.listens_for(Session, 'after_soft_rollback')
def discard_savepoint_jobs(session, previous_transaction):
    from sqlalchemy import inspect
    if previous_transaction.nested:
        pending = session.info.get('_print_telemetry_pending', {})
        for identity, job in list(pending.items()):
            if not inspect(job).persistent:
                pending.pop(identity)
