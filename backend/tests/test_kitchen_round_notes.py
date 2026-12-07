import pytest
from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models import Order, PrintJob, ReceiptArchive, RestaurantSettings
from app.core.printer_service import latin_to_cyrillic
from test_audit_regressions import env

pytestmark = pytest.mark.anyio


async def test_note_is_consumed_once_and_preserved_in_each_print_job_and_archive(env):
    rid, req, create = env
    order = await create([{'menu_item_id': rid, 'quantity': 1}, {'menu_item_id': rid+3, 'quantity': 1}])
    path = f"/orders/{order['id']}"
    note = 'FIRST-ROUND-ONLY'
    printed_note = latin_to_cyrillic(note)
    assert (await req('PATCH', path+'/notes', {'kitchen_note': note})).status_code == 200
    first = await req('POST', path+'/send-to-kitchen?pos=true', {}, key='first-round')
    assert first.status_code == 200, first.text
    assert first.json()['order']['kitchen_note'] is None
    async with AsyncSessionLocal() as db:
        saved = await db.get(Order, order['id'])
        assert saved.kitchen_note is None
        jobs = (await db.scalars(select(PrintJob).where(PrintJob.order_id == saved.id))).all()
        archives = (await db.scalars(select(ReceiptArchive).where(ReceiptArchive.order_id == saved.id))).all()
        assert len(jobs) == len(archives) == 2
        assert all(printed_note in job.raw_text for job in jobs)
        assert all(archive.notes == note and printed_note in archive.raw_text for archive in archives)
    replay = await req('POST', path+'/send-to-kitchen?pos=true', {}, key='first-round')
    assert replay.json() == first.json()
    await req('POST', path+'/add-items', {'items': [{'menu_item_id': rid+2, 'quantity': 1}]})
    second = await req('POST', path+'/send-to-kitchen', {}, key='second-round')
    assert second.status_code == 200, second.text
    assert second.json()['tickets']
    assert all(printed_note not in ticket['raw_text'] for ticket in second.json()['tickets'])
    # A newly entered note applies to the next round, including a later round
    # of the same dish; it must not restore the first note.
    await req('PATCH', path+'/notes', {'kitchen_note': 'NEW-ROUND-NOTE'})
    await req('POST', path+'/add-items', {'items': [{'menu_item_id': rid, 'quantity': 1}]})
    third = await req('POST', path+'/send-to-kitchen', {})
    assert third.status_code == 200
    assert latin_to_cyrillic('NEW-ROUND-NOTE') in third.json()['raw_text'] and printed_note not in third.json()['raw_text']
    assert (await req('GET', path)).json()['kitchen_note'] is None


async def test_failure_and_no_new_food_preserve_the_pending_note(env):
    rid, req, create = env
    order = await create()
    path = f"/orders/{order['id']}"
    await req('PATCH', path+'/notes', {'kitchen_note': 'DO-NOT-LOSE'})
    # A routing failure rolls back the sent quantities and leaves the note.
    async with AsyncSessionLocal() as db:
        settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rid))
        settings.auto_print_kitchen = False; settings.enable_chef_kds = False
        await db.commit()
    failed = await req('POST', path+'/send-to-kitchen', {})
    assert failed.status_code == 400, failed.text
    unchanged = (await req('GET', path)).json()
    assert unchanged['kitchen_note'] == 'DO-NOT-LOSE' and unchanged['items'][0]['sent_quantity'] == 0
    async with AsyncSessionLocal() as db:
        settings = await db.scalar(select(RestaurantSettings).where(RestaurantSettings.restaurant_id == rid))
        settings.enable_chef_kds = True
        await db.commit()
    # KDS-only delivery also consumes the note after it is accepted.
    displayed = await req('POST', path+'/send-to-kitchen?pos=true', {})
    assert displayed.status_code == 200, displayed.text
    assert displayed.json()['order']['kitchen_note'] is None
    await req('PATCH', path+'/notes', {'kitchen_note': 'WAIT-FOR-NEW-FOOD'})
    empty = await req('POST', path+'/send-to-kitchen', {})
    assert empty.json()['nothing_new']
    assert (await req('GET', path)).json()['kitchen_note'] == 'WAIT-FOR-NEW-FOOD'
