"""Kitchen ticket destinations and delivery evidence needed after queue retention."""
from sqlalchemy import select, update, func
from sqlalchemy.orm import load_only
from app.core.portions import portion
from fastapi import HTTPException

from app.models.print_job import PrintJob
from app.models.receipt import ReceiptArchive


RETRY_HEADER = '*** TAKROR / QAYTA YUBORILDI ***\n'


async def archive_source(db, archive):
    dispatch = archive.kitchen_dispatch
    if dispatch:
        source = await db.get(PrintJob, dispatch.get('job_id')) if dispatch.get('job_id') else None
        if (source and source.order_id == archive.order_id and source.restaurant_id == archive.restaurant_id
                and (source.options or {}).get('archive_id') == archive.id
                and (source.options or {}).get('source_print_job_id') is None):
            return source
        if dispatch.get('delivered') and dispatch.get('printer'):
            options = {**dispatch['options'], 'archive_id': archive.id, 'station': dispatch['station'],
                       'station_title': dispatch['title'], 'print_document': archive.print_document}
            return PrintJob(id=dispatch['job_id'], restaurant_id=archive.restaurant_id, order_id=archive.order_id,
                            ticket_type='bar' if dispatch['station'] == 'bar' else 'kitchen',
                            printer_name=dispatch['printer'], raw_text=archive.raw_text, options=options, status='done')
        return None
    jobs = await db.scalars(select(PrintJob).where(
        PrintJob.order_id == archive.order_id, PrintJob.restaurant_id == archive.restaurant_id,
        PrintJob.ticket_type.in_(('kitchen', 'bar'))))
    candidates = []
    for job in jobs:
        raw = job.raw_text
        while raw.startswith(RETRY_HEADER):
            raw = raw[len(RETRY_HEADER):]
        if raw == archive.raw_text and not (job.options or {}).get('source_print_job_id'):
            candidates.append(job)
    return candidates[0] if len(candidates) == 1 else None


async def acknowledge_kitchen_archive(db, job_id, options):
    archive_id = (options or {}).get('archive_id')
    if archive_id and not options.get('source_print_job_id'):
        if db.get_bind().dialect.name == 'sqlite':
            dispatch = ReceiptArchive.kitchen_dispatch
            await db.execute(update(ReceiptArchive).where(
                ReceiptArchive.id == archive_id,
                func.json_extract(dispatch, '$.job_id') == job_id,
            ).values(kitchen_dispatch=func.json_set(dispatch, '$.delivered', func.json('true')))
              .execution_options(synchronize_session=False))
            return
        archive = await db.get(ReceiptArchive, archive_id, options=[load_only(ReceiptArchive.kitchen_dispatch)])
        if archive and (archive.kitchen_dispatch or {}).get('job_id') == job_id:
            archive.kitchen_dispatch = {**archive.kitchen_dispatch, 'delivered': True}


async def restore_legacy_routes(db, order, item, sent):
    """Only recover an older line if the archives establish its exact outstanding portions and destinations."""
    history = item.kitchen_dispatches or []
    missing = portion(sent - sum(batch['quantity'] for batch in history))
    if missing <= 0:
        return
    name = item.name_snapshot or getattr(item.menu_item, 'name', None)
    matches = [line for line in order.items if (line.name_snapshot or getattr(line.menu_item, 'name', None)) == name]
    if len(matches) == 1:
        archives = await db.scalars(select(ReceiptArchive).where(
            ReceiptArchive.restaurant_id == order.restaurant_id, ReceiptArchive.order_id == order.id,
            ReceiptArchive.receipt_type == 'kitchen').order_by(ReceiptArchive.id))
        routes = {}
        for archive in archives:
            if archive.kitchen_dispatch or 'ТАКРОР' in (archive.raw_text or '') or 'TAKROR' in (archive.raw_text or ''):
                continue
            quantities = [float(line['quantity']) for line in (archive.items_json or []) if line.get('name') == name]
            if not quantities:
                continue
            station = {'KITCHEN1': 'hot_kitchen', 'KITCHEN2': 'cold_kitchen', 'BAR': 'bar', 'KASSA': 'kassa'}.get(
                archive.receipt_number.split('-', 1)[0])
            source = await archive_source(db, archive)
            if source is None or station is None or not source.printer_name:
                break
            route = (station, source.printer_name)
            routes[route] = portion(routes.get(route, 0) + sum(quantities))
        else:
            # Identical portions at both stations may represent a dual ticket. Without old
            # batch IDs, different combinations are ambiguous; recover a single route only.
            if len(routes) == 1:
                (station, printer), quantity = next(iter(routes.items()))
                if quantity == missing:
                    item.kitchen_dispatches = [{'quantity': quantity, 'targets': [
                        {'station': station, 'title': archive_station_title(station), 'printer': printer}]}] + history
                    return
    raise HTTPException(409, 'Eski chekda taomning asl printeri aniq topilmadi. Oshxona va chek arxivini tekshiring')


def archive_station_title(station):
    return {'hot_kitchen': '1-Oshxona', 'cold_kitchen': '2-Oshxona', 'bar': 'Bar', 'kassa': 'Kassa'}[station]
