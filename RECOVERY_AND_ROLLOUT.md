# Recovery and rollout

All improvement commits are on `codex/audit-improvements-20261101`. Updating Git
does not replace an already running backend or publish a new frontend build.

Before activating the new version, inspect the outstanding printer queue with
the kitchen/cashier. Unknown deliveries require paper inspection. The new FIFO
queue stops behind uncertain/paused work; never mass-mark old tickets printed or
retry them without checking. Use the existing administrator resolution dialog.

## Backups

Follow-up on 2026-11-01: the user confirmed that the original 52 outstanding
receipts were tests made with disconnected printers. Their immutable contents
were matched against the stage-1 snapshot and they were cancelled with audit
entries and a pre-change backup. Sales/payment tables were unchanged. No
in-flight send was force-cancelled. Future unknown deliveries still require
operator inspection; this confirmation applies only to those original IDs.

The private stage-1 bundle and its isolated restored copy are indexed by
`backups/audit_stage1/latest.json`. They contain credentials and customer data;
never commit or upload them to GitHub. Recovery manifests verify all file hashes
and every database table. `restore-isolated` refuses an existing directory.

After backend activation, maintenance runs hourly. It removes only expired
session/idempotency records and completed print jobs, and makes a SQLite backup.
Once per day it also snapshots uploads, receipt PDFs and available private
configuration files into a verified `full_*` bundle. Verified daily bundles
expire after 14 days; incomplete bundles are retained for inspection.

The user selected project-local storage. Defaults keep database and full backups
under `backend/zaxira`, inside the copied RestAron directory. No external folder
is configured. An optional `BACKUP_EXTRA_DIR` is supported if requested later.
A local backup does not protect against losing the computer's drive.
PostgreSQL deployments require a separately
configured pg_dump/restore schedule; this SQLite backup worker reports that
requirement instead of claiming a PostgreSQL backup succeeded.

## Supervision and health

Use supervisor `serve` mode for crash and hang recovery. It checks `/health/live`
after a 60-second startup grace period, and restarts its owned child after three
consecutive failed checks. Offline printers do not trigger backend restart.
Backend logs rotate at 2 MiB with three previous files.

`/health` separately reports database/disk readiness, unresolved printer counts,
oldest queued work and the current process's last scheduled-backup result.
`ready: true` with a printer warning means the application is available but
printer delivery needs action. Startup/update tools recognize that distinction.

## Activation

Use the project's existing Windows update/startup workflow after queue review;
it backs up data, rebuilds the frontend and scopes process control to this
checkout. Check readiness, payment totals, a new kitchen order, one additional
item and one cancellation with the actual printers. Preserve the pre-update
backup and verify an external recovery copy before retiring old backups.

Generated scratch directories and prior build backups from earlier work were
not mass-deleted: their ownership and recovery value must be checked individually.

## Boshqa Windows kompyuterga ko‘chirish

Qisqa amaliy yo‘riqnoma: `BOSHQA_KOMPYUTERGA_KOCHIRISH.md`. Yangi o‘rnatuvchi
Windows boot vazifasini qo‘shimcha 30 soniyalik kechikishsiz yaratadi va ish
stoliga kirganda sayt tayyor bo‘lishini kutib brauzerni ochadi. Lokal telefonlar
uchun 8000-port qoidasi Private/LocalSubnet bilan cheklangan.

1. Eski kompyuterda yangi buyurtmalarni to‘xtating, cheklarni tekshiring va
   `RESTARON_XIZMATNI_TOXTATISH.bat` bilan xizmatni to‘xtating. Keyin butun
   RestAron papkasini ko‘chiring: `backend/restaron.db`, `.env`, `uploads`,
   `receipts_archive`, `zaxira`, `backups` va tunnel sozlamalari ham birga bo‘lsin.
   GitHub’dan kodni yuklashning o‘zi restoran ma’lumotlarini ko‘chirmaydi.
2. Yangi kompyuterga Python 3.12 64-bit va Node.js o‘rnating. Kutubxonalarni
   birinchi o‘rnatish uchun internet kerak. `1_BIRINCHI_ORNATISH.bat`ni bajaring.
   Ko‘chirilgan Python muhiti ishlamasa, u RestAron ichidagi
   `backups/environments`ga saqlanadi va yangi muhit yaratiladi; baza o‘zgarmaydi.
3. `2_SERVERNI_ORNATISH.bat`ni administrator huquqi bilan bajaring. U Windows
   vazifasini yangi papka yo‘liga o‘rnatadi. Shundan keyin Windows yuklanganda
   server avtomatik ishga tushadi. Papkani ko‘chirishning o‘zi buni yoqmaydi.
4. USB printer drayverlarini o‘rnating; LAN printer IP manzillari va yangi
   kompyuterning tarmoq/firewall holatini tekshiring. Sinov buyurtmasi va cheki
   bilan qabul qiling. Bitta tunnelni ikki serverda bir vaqtda ishlatmang.

Hozirgi loyiha baza/media/zaxira uchun standart, loyiha ichidagi yo‘llardan
foydalanadi; boshqa kompyuterdagi `C:\RestAron` manzili majburiy emas. Agar
keyinchalik `.env`ga tashqi mutlaq yo‘l yozilsa, ko‘chirishda uni tekshirish kerak.
