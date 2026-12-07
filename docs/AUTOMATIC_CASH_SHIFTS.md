# Automatic cash shifts

Cash shifts close after midnight in `Asia/Tashkent`. The singleton background worker
checks every five seconds. Any unpaid, non-cancelled table, takeaway or delivery
order delays closing. Once all such orders finish, the existing Z-report service
saves one closed shift, its receipt text and an audit event in the same transaction.
Automatic closing does not send a paper print job or invent a cash-count result.

`restaurants.cash_shift_opened_at` is a nullable, additive column. The anchor and
the Z report commit together, so a restart or another worker cannot close the same
shift again. PostgreSQL uses the same exclusive tenant lock as manual closing;
SQLite uses the shared writer queue and transaction. Failed saves roll back and
are retried. The next close is the midnight after the new anchor's local date.

On first enable, an existing closed Z report supplies the start. Without one, the
current calendar day's midnight is adopted. Historical Z reports are not generated
from guessed working hours. If the server was stopped over midnight, an already
persisted due shift is checked on startup and waits for any still-open orders.

Rollback: deploy the previous code and leave the nullable anchor column in place.
Existing shifts, receipts and paid orders need no data conversion or deletion.

Regression coverage: `backend/tests/test_automatic_shifts.py`,
`backend/tests/test_reports_o13.py`, and
`frontend/tests/reportShiftSelection.test.mjs`.
