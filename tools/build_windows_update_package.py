"""Build the Windows 10 double-click update bootstrap, without venue data."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ('RESTARON_YANGILASH.bat', 'tools/windows_update.py', 'tools/windows_update.ps1', 'tools/windows_release_target.py',
         'tools/windows_autostart.py', 'tools/preupdate_backup.py', 'backend/tools/recovery_bundle.py',
         'RESTARON_TOLIQ_ORNATISH.bat', 'tools/windows_full_install.ps1', 'tools/windows_install_verify.py',
         'tools/build_windows_update_package.py', 'tools/windows_package_start.ps1')


def build(destination):
    payload = {f'payload/{name}': (ROOT / name).read_bytes() for name in FILES}
    revision = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], check=True,
                              capture_output=True, text=True).stdout.strip()
    payload['manifest.json'] = json.dumps({'minimum_commit': revision, 'files': {
        name: hashlib.sha256(payload[f'payload/{name}']).hexdigest() for name in FILES
    }}, indent=2).encode()
    payload['boshlash.ps1'] = (ROOT / 'tools/windows_package_start.ps1').read_bytes()
    for filename, option in [('1_YANGILASH.bat', ''), ('2_FAQAT_TEKSHIRISH.bat', ' -CheckOnly'),
                             ('3_POSTGRESQL_REDIS_GA_OTISH.bat', ' -DatabaseSetup')]:
        content = ('@echo off\nsetlocal DisableDelayedExpansion\n'
                   'echo RestAron - Windows 10 yangilash paketi\n'
                   'echo Yangilashni savdo tugagach bajaring. Internet kerak.\n'
                   '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" '
                   '-NoProfile -ExecutionPolicy Bypass -File "%~dp0boshlash.ps1"' + option + '\n'
                   'set "result=%errorlevel%"\necho.\necho Yakuniy kod: %result%\n'
                   'echo 0 - tugadi; 2 - lokal ishladi, domen tasdiqlanmadi; 1 - xato.\npause\nexit /b %result%\n')
        payload[filename] = content.replace('\n', '\r\n').encode('ascii')
    payload['0_AVVAL_OQING.txt'] = '''WINDOWS 10 PRO - MAVJUD RESTARONNI YANGILASH

1. Savdo tugagach barcha ochiq hisoblarni va printer navbatini tekshiring.
2. ZIP ustida sichqonchaning ong tugmasi -> Extract All / Izvlech vse.
   Alohida papkaga chiqaring. ZIP ichidan BAT ni bevosita ochmang.
3. Chiqarilgan papkadagi 1_YANGILASH.bat ni ikki marta bosing.
   Windows administrator ruxsatini sorasa, Yes / Da bosing.
4. C:\\RestAron avtomatik topiladi. U yerda bolmasa, ISHLAYOTGAN loyiha
   papkasini tanlang: uning ichida backend, frontend va .git bor.
5. Internet kerak. GitHub kirishni sorasa, loyihaga ruxsati bor hisobni
   tasdiqlang. Terminalga buyruq yozish kerak emas. Oynani yopmang.
6. YANGILASH TUGADI xabarini kuting. http://localhost:8000 ni oching.
   Ochilgan eski sahifada Ctrl+F5 bosing. Kod 2 bolsa, lokal server ishladi,
   lekin domen tekshiruvi otmadi. Kod 1 bolsa xato matnini yuboring.

Paket avval yordamchilarni tekshiradi, eski yordamchilar nusxasini saqlaydi,
song toliq ma'lumot zaxirasini olib tekshiradi. Keyin ornatilgan
origin/codex/audit-improvements-20261101 tarmogidan dasturni yuklaydi.
Local audit branch boshqa upstreamga boglangan bolsa, eski tracking alohida
zaxiralanadi va to'g'ri audit tarmogiga sozlanadi. Checkout/reset bajarilmaydi.
Menyu yangi kod bilan baza nusxasida solishtiriladi; xato chiqsa toxtaydi.
Taomlar, kategoriyalar, rasmlar, xodimlar, cheklar va sozlamalar eski
kompyuterdagi bazadan olinadi. Bu paketda dasturchining bazasi YOQ.
Cheklar arxivi Barcha kunlar filtri bilan ochiladi; eski cheklar saqlanadi.

Muvaffaqiyatli yangilash Windows yoqilganda serverni avtomatik boshlash
vazifasini ornatadi. Kompyuter uyqu rejimida yoki ochiq elektrsiz bolsa,
server ishlamaydi. Printer va Wi-Fi ni joyida tekshirish zarur.
Oldingi kutilayotgan cheklar qolda tekshirish uchun toxtatiladi. Faqat
oshxonaga yetmaganini tasdiqlagan chekni qayta yuboring.

Zaxiralar: ISHCHI RestAron\\backups\\yangilashdan_oldin_...
Paket jurnali: ISHCHI RestAron\\backups\\paket_...\\paket.log
Yangilash jurnali: ISHCHI RestAron\\backups\\updates\\...\\update.log
Zaxira papkalarini Telegram guruhiga yubormang: maxfiy sozlamalar bor.

2_FAQAT_TEKSHIRISH.bat faqat paket va loyiha papkasini tekshiradi.
Bu tugma GitHub kirishi, baza migratsiyasi yoki printerni sinamaydi.

3_POSTGRESQL_REDIS_GA_OTISH.bat FAQAT SAVDO TUGAGACH bajariladi.
Avval audit tarmogidan dasturni yangilaydi. Keyin Visual C++ x64 ni
tekshiradi; kerak bolsa Microsoft imzoli paketni ornatadi (avtomatik
qayta yoqmaydi). Restart kerak bolsa aniq xabar bilan shu yerda toxtaydi.
PostgreSQL/Redis alohida port va papkalarda ornatiladi. Eski fayllar
ochirilmaydi. Ornatish va tekshiruv tugagach, mavjud SQLite bazasi
PostgreSQL ga solishtirib kochiriladi. Xatoda kochirish davom etmaydi.
Oddiy 1_YANGILASH.bat bazani PostgreSQL ga almashtirmaydi.
Yangilashdan keyin loyiha papkasidagi RESTARON_TOLIQ_ORNATISH.bat ham
shu xavfsiz oqimdan foydalanadi: audit branch, alohida yangilash nusxasi,
keyin PostgreSQL/Redis va oxirida lokal serverning haqiqiy baza turi
tekshiriladi. Faqat .env yozuviga qarab TAYYOR deb chiqarmaydi.

Paket Windows PowerShell 5.1 uchun tayyorlangan; boshqa kompyuterdagi
haqiqiy Windows 10, printer va domen natijasi hali tekshirilmagan.
Bu mavjud ornatmani yangilash uchun; yangi/bosh kompyuter uchun emas.
'''.encode('utf-8-sig')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in payload.items():
            archive.writestr(name, data)
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == set(payload)
    print(destination)
    print('SHA256:', hashlib.sha256(destination.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    build(parser.parse_args().destination.resolve())
