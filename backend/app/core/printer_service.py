"""
Xprinter Termal Chek Xizmati (58mm va 80mm)
Oshxona begunogi (Kitchen runner), Mijoz hisob cheki (Bill / Pre-check)
va Kassa smena hisoboti (X/Z Report) generatsiya qilish
"""
import asyncio
from datetime import datetime
from app.core.timeutil import to_uz, uz_now
from typing import List, Dict, Any, Optional


def _pad_line(left: str, right: str, width: int = 42) -> str:
    """Ikki tomonlama tekislangan qator yaratish (chap va o'ng)"""
    left = str(left)
    right = str(right)
    space_needed = width - len(left) - len(right)
    if space_needed < 1:
        return f"{left[:width - len(right) - 1]} {right}"
    return f"{left}{' ' * space_needed}{right}"


def _wrap_words(text: str, width: int, indent: str = "") -> List[str]:
    """Matnni so'zlar bo'yicha bir nechta qatorga bo'ladi.

    Katta shriftda qator 24 (yoki 16) belgiga tushadi, uzun taom nomi
    esa kesilib qolardi: "Шашлик (қўй гўш". Endi nom to'liq chiqadi.
    """
    text = str(text).strip()
    width = max(4, int(width))
    if indent:
        indent = indent[:max(0, width - 4)]
        parts = _wrap_words(text, width - len(indent))
        return [parts[0]] + [indent + part for part in parts[1:]]

    # Narx "120 000" ko'rinishida yoziladi — minglik ajratgich BO'SH JOY.
    # Shuning uchun oddiy so'z bo'yicha bo'lish raqamni ikkiga uzib
    # qo'yardi ("120" va "000 204 000" — mijoz chalkashadi). Raqam
    # guruhlarini bitta bo'linmas so'z qilib yig'amiz.
    words: List[str] = []
    for word in text.split():
        if (words and len(word) == 3 and word.isdigit()
                and words[-1] and words[-1][-1].isdigit()):
            words[-1] = f"{words[-1]} {word}"
        else:
            words.append(word)

    out: List[str] = []
    cur = ""
    for word in words or [""]:
        cand = word if not cur else f"{cur} {word}"
        if len(cand) <= width:
            cur = cand
            continue
        if cur:
            out.append(cur)
        # Bitta so'zning o'zi sig'masa — bo'laklab tashlaymiz.
        while len(word) > width:
            out.append(word[:width])
            word = word[width:]
        cur = word
    if cur or not out:
        out.append(cur)
    return out


def _name_amount_block(name: str, right: str, width: int) -> List[str]:
    """Taom nomi + o'ngdagi qiymat (soni / summasi).

    Bir qatorga sig'sa — bitta qator. Sig'masa nom so'zlar bo'yicha
    bo'linadi va qiymat oxirgi qatorning o'ng chetiga tekislanadi
    (joy bo'lmasa alohida qatorga tushadi). Hech narsa kesilmaydi.
    """
    name = str(name).strip()
    right = str(right).strip()
    if len(name) + 1 + len(right) <= width:
        return [_pad_line(name, right, width)]

    parts = _wrap_words(name, width)
    last = parts[-1]
    if len(last) + 1 + len(right) <= width:
        parts[-1] = _pad_line(last, right, width)
    else:
        parts.append(right.rjust(width))
    return parts


# ─── Jadval (ramka) chizish ───────────────────────────────────────────
#
# Chek raqamlari ustun bo'lib, chiziqlar bilan ajratilgan holda chiqadi —
# mijoz qaysi taom qancha turganini bir qarashda ko'radi.
#
# Ramka belgilari CP866 (DOS) kodlar jadvalida bor, shuning uchun
# Xprinter ularni to'g'ri chop etadi.
# Ramkali jadval shuncha belgidan tor chekka sig'maydi — undan
# torida oddiy ro'yxat ko'rinishi ishlatiladi (eng katta shrift).
TABLE_MIN_COLS = 20

BOX = {
    "tl": "\u250c", "tm": "\u252c", "tr": "\u2510",
    "ml": "\u251c", "mm": "\u253c", "mr": "\u2524",
    "bl": "\u2514", "bm": "\u2534", "br": "\u2518",
    "h": "\u2500", "v": "\u2502",
}


def _fit(text: str, width: int, align: str = "left") -> str:
    """Matnni ustun kengligiga joylash (kesmasdan — chaqiruvchi bo'ladi)."""
    t = str(text)[:width]
    if align == "right":
        return t.rjust(width)
    if align == "center":
        return t.center(width)
    return t.ljust(width)


def draw_table(columns: List[Dict[str, Any]], rows: List[List[str]],
               col_width: int, row_sep: bool = True) -> List[str]:
    """Ramkali jadval chizadi.

    columns: [{"title": "НОМИ", "w": 14, "align": "left", "wrap": True}, ...]
    rows:    [["Қўй кабоб", "2", "32 000", "64 000"], ...]

    Birinchi (wrap=True) ustundagi uzun nom bir nechta qatorga bo'linadi,
    qolgan ustunlar faqat birinchi qatorda to'ldiriladi.

    `row_sep` — har taom orasiga ajratuvchi chiziq chiziladi, shunda
    qaysi narx qaysi taomniki ekani aniq ko'rinadi. Nomi ikki qatorga
    bo'linsa ham chiziq faqat TAOMLAR orasida turadi.
    """
    widths = [c["w"] for c in columns]
    total = sum(widths) + len(widths) + 1
    # Qog'ozdan chiqib ketmasin — oxirgi ustunni toraytiramiz.
    if total > col_width:
        over = total - col_width
        for i in range(len(widths) - 1, -1, -1):
            take = min(over, max(0, widths[i] - 2))
            widths[i] -= take
            over -= take
            if over <= 0:
                break

    def line(left, mid, right):
        return left + mid.join(BOX["h"] * w for w in widths) + right

    out = [line(BOX["tl"], BOX["tm"], BOX["tr"])]
    out.append(BOX["v"] + BOX["v"].join(
        _fit(c["title"], w, c.get("align", "left"))
        for c, w in zip(columns, widths)) + BOX["v"])
    out.append(line(BOX["ml"], BOX["mm"], BOX["mr"]))

    for r_no, row in enumerate(rows):
        if row_sep and r_no > 0:
            out.append(line(BOX["ml"], BOX["mm"], BOX["mr"]))
        cells = list(row) + [""] * (len(widths) - len(row))
        parts = [_wrap_words(str(value), width) for value, width in zip(cells, widths)]
        for n in range(max(map(len, parts))):
            vals = [_fit(values[n] if n < len(values) else "", width, columns[i].get("align", "left"))
                    for i, (values, width) in enumerate(zip(parts, widths))]
            out.append(BOX["v"] + BOX["v"].join(vals) + BOX["v"])

    out.append(line(BOX["bl"], BOX["bm"], BOX["br"]))
    return out


def shorten_amount(text: str, width: int) -> str:
    """Son/og'irlikni ustunga sig'dirish — KESMASDAN.

    "1.925 кг" tor ustunga sig'masa "1.93кг" ga qisqaradi. Ilgari u
    shunchaki kesilib, oshxonaga "1.925 к" bo'lib chiqardi.
    """
    t = str(text)
    if len(t) <= width:
        return t

    # Bo'sh joyni olib tashlaymiz: "1.925 кг" -> "1.925кг"
    packed = t.replace(" ", "")
    if len(packed) <= width:
        return packed

    # Kasr xonalarni kamaytiramiz
    import re
    m = re.match(r"^(\d+)\.(\d+)(.*)$", packed)
    if m:
        whole, frac, tail = m.groups()
        for keep in (2, 1, 0):
            cand = f"{whole}.{frac[:keep]}{tail}" if keep else f"{whole}{tail}"
            if len(cand) <= width:
                return cand
    return packed[:width]


def quantity_text(value) -> str:
    """2 and 2.0 both print as "2" (PostgreSQL returns a float); 0.5 stays "0.5"."""
    if value is None:
        return "1"
    text = f"{float(value):.3f}".rstrip("0").rstrip(".")
    return text or "0"


def _num_width(values: List[str], minimum: int, title: str = "") -> int:
    """Raqam ustuni kengligi — eng uzun qiymatga qarab."""
    longest = max([len(str(v)) for v in values] + [len(title), minimum])
    return longest


def fmt_percent(value: float) -> str:
    """Foizni chekda chiroyli yozish: 12 -> "12", 7.5 -> "7.5".

    Ilgari ".0f" ishlatilgandi va 7.5% chekda "8%" bo'lib chiqardi —
    mijoz 8% deb o'qib, aslida 7.5% to'lardi.
    """
    v = float(value or 0)
    if abs(v - round(v)) < 0.005:
        return f"{round(v):d}"
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _amount_line(label: str, amount: str, width: int = 42) -> str:
    """Nomi va summasini bir qatorga joylashtiradi.

    Katta shriftda qator tor bo'ladi (24 yoki 16 belgi) va nom bilan
    summa bir-biriga tiqilib, nom yarmida kesilib ketadi. Sig'masa
    nomni alohida qatorga chiqaramiz, summani esa o'ng chetga
    tekislaymiz — hech qanday raqam yo'qolmaydi.
    """
    label = str(label)
    amount = str(amount)
    if len(amount) > width and len(amount.replace(" ", "")) <= width:
        amount = amount.replace(" ", "")
    if len(label) + 1 + len(amount) <= width:
        return _pad_line(label, amount, width)

    # Sig'masa: nomni so'zlar bo'yicha bo'lamiz va summani o'ng chetga
    # chiqaramiz. Summa HECH QACHON kesilmaydi — chekda pul miqdori
    # yarmida uzilib qolsa mijoz bilan janjal chiqadi.
    indent = label[:len(label) - len(label.lstrip())]
    inner = max(4, width - len(indent))
    parts = [f"{indent}{ln}" for ln in _wrap_words(label.strip(), inner)]
    last = parts[-1]
    if len(last) + 1 + len(amount) <= width:
        parts[-1] = _pad_line(last, amount, width)
    else:
        parts.append(amount.rjust(width) if len(amount) <= width else amount)
    return "\n".join(parts)


def _center_line(text: str, width: int = 42) -> str:
    """Matnni markazga joylashtirish.

    Sig'masa — so'zlar bo'yicha bir nechta qatorga bo'linadi. Ilgari
    matn shunchaki KESILARDI: katta shriftda (24 ustun) oshxona nomi
    "1-ОШХОНА (ҚОЗОН ТАОМ" bo'lib yarmida uzilib qolardi.
    """
    text = str(text).strip()
    if len(text) <= width:
        pad = (width - len(text)) // 2
        return f"{' ' * pad}{text}"

    return "\n".join(line.center(width) for line in _wrap_words(text, width))


def latin_to_cyrillic(text: Optional[str]) -> str:
    """O'zbek lotin yozuvidagi matnni krill harflariga o'girish (termal cheklar uchun)"""
    if not text:
        return ""
    s = str(text)

    # 2-harfli birikmalar (katta-kichik harflar bilan)
    multi_pairs = [
        ("sh", "ш"), ("Sh", "Ш"), ("SH", "Ш"),
        ("ch", "ч"), ("Ch", "Ч"), ("CH", "Ч"),
        ("yo", "ё"), ("Yo", "Ё"), ("YO", "Ё"),
        ("yu", "ю"), ("Yu", "Ю"), ("YU", "Ю"),
        ("ya", "я"), ("Ya", "Я"), ("YA", "Я"),
        ("ye", "е"), ("Ye", "Е"), ("YE", "Е"),
        ("o'", "ў"), ("O'", "Ў"), ("o‘", "ў"), ("O‘", "Ў"), ("o’", "ў"), ("O’", "Ў"), ("o`", "ў"), ("O`", "Ў"),
        ("g'", "ғ"), ("G'", "Ғ"), ("g‘", "ғ"), ("G‘", "Ғ"), ("g’", "ғ"), ("G’", "Ғ"), ("g`", "ғ"), ("G`", "Ғ"),
    ]
    for lat, cyr in multi_pairs:
        s = s.replace(lat, cyr)

    # 1-harfli harflar
    single_map = {
        'a': 'а', 'A': 'А',
        'b': 'б', 'B': 'Б',
        'd': 'д', 'D': 'Д',
        'e': 'е', 'E': 'Е',
        'f': 'ф', 'F': 'Ф',
        'g': 'г', 'G': 'Г',
        'h': 'ҳ', 'H': 'Ҳ',
        'i': 'и', 'I': 'И',
        'j': 'ж', 'J': 'Ж',
        'k': 'к', 'K': 'К',
        'l': 'л', 'L': 'Л',
        'm': 'м', 'M': 'М',
        'n': 'н', 'N': 'Н',
        'o': 'о', 'O': 'О',
        'p': 'п', 'P': 'П',
        'q': 'қ', 'Q': 'Қ',
        'r': 'р', 'R': 'Р',
        's': 'с', 'S': 'С',
        't': 'т', 'T': 'Т',
        'u': 'у', 'U': 'У',
        'v': 'в', 'V': 'В',
        'x': 'х', 'X': 'Х',
        'y': 'й', 'Y': 'Й',
        'z': 'з', 'Z': 'З',
    }
    return "".join(single_map.get(ch, ch) for ch in s)


def clean_for_cp866(text: str) -> str:
    """
    CP866 (DOS Russian) kodirovkasida xatolik '???' chiqmasligi uchun
    maxsus o'zbek kirill harflarini standart rus kirill harflariga normallashtirish.
    Xprinter termal printerlari buni 100% tiniq va xatosiz chop etadi!
    """
    if not text:
        return ""
    t = str(text)
    cp_map = {
        'Ў': 'У', 'ў': 'у',
        'Қ': 'К', 'қ': 'к',
        'Ғ': 'Г', 'ғ': 'г',
        'Ҳ': 'Х', 'ҳ': 'х',
        '’': "'", '‘': "'", '`': "'", '“': '"', '”': '"',
    }
    for k, v in cp_map.items():
        t = t.replace(k, v)
    return t


# ─── ESC/POS buyruqlari ────────────────────────────────────────────────
ESC_INIT = b"\x1b\x40"          # ESC @   -- printerni boshlang'ich holatga keltirish
FS_KANJI_OFF = b"\x1c\x2e"      # FS .    -- IEROGLIF (Kanji) rejimini O'CHIRISH
FS_KANJI_OFF2 = b"\x1c\x43\x00"  # FS C 0 -- ko'p baytli belgilar rejimini o'chirish
ESC_FONT_A = b"\x1b\x21\x00"    # ESC ! 0 -- Font A, oddiy o'lcham (48 belgi / 80mm)
ESC_CUT = b"\n\n\n\n\x1d\x56\x42\x00"  # qog'ozni kesish

# PC866 (kirill) kod sahifasining raqami. Epson standartida 17, lekin
# ba'zi Xprinter modellarida boshqacha bo'lishi mumkin -- shuning uchun
# sozlamalardan o'zgartirish mumkin.
DEFAULT_CODEPAGE = 17

# ─── Chek shrifti o'lchami ─────────────────────────────────────────────
#
# GS ! n : yuqori 4 bit = KENGLIK ko'paytirgichi, quyi 4 bit = BALANDLIK
# (0 = 1x, 1 = 2x, 2 = 3x ...).
#
# MUHIM — nega "faqat bo'yi 2 barobar" (eski "katta") XIRA chiqadi:
# termal printer harfni bo'yiga cho'zganda har nuqta qatorini ikki marta
# bosadi, lekin harf chiziqlarining ENI o'sha-o'sha 1 nuqta qolib ketadi.
# Natijada harflar cho'zilgan, ingichka va xira ko'rinadi. Shuning uchun
# harf eni ham, bo'yi ham BIRGA kattalashtiriladi: chiziqlar ham 2 nuqta
# bo'ladi va yozuv to'q, qalin, aniq chiqadi.
#
#   normal      — 1x1  (80mm da 48 belgi)  — eng kichik
#   baland      — 1x2  (48 belgi)          — eski "katta" (xira chiqishi mumkin)
#   keng        — 2x1  (24 belgi)          — eni 2x, bo'yi o'sha-o'sha: eng TO'Q
#   katta       — 2x2  (24 belgi)          — SUKUT: katta va to'q
#   juda_katta  — 3x3  (16 belgi)          — eng katta
FONT_SIZES = {
    "normal":     {"gs": 0x00, "w": 1, "h": 1, "label": "1x1"},
    "baland":     {"gs": 0x01, "w": 1, "h": 2, "label": "1x2"},
    "keng":       {"gs": 0x10, "w": 2, "h": 1, "label": "2x1"},
    "katta":      {"gs": 0x11, "w": 2, "h": 2, "label": "2x2"},
    "juda_katta": {"gs": 0x22, "w": 3, "h": 3, "label": "3x3"},
}
DEFAULT_FONT_SIZE = "katta"

# Eski sozlamalar bilan moslik: ilgari "katta" faqat bo'yi 2x degani edi.
FONT_SIZE_ALIASES = {
    "kichik": "normal",
    "oddiy": "normal",
    "standart": "normal",
    "balandroq": "baland",
    "katta_baland": "baland",
    "eng_katta": "juda_katta",
}


def _font_spec(font_size: Optional[str]) -> dict:
    key = (font_size or "").strip().lower()
    key = FONT_SIZE_ALIASES.get(key, key)
    return FONT_SIZES.get(key, FONT_SIZES[DEFAULT_FONT_SIZE])


# ─── Harflar orasidagi masofa (ESC SP n) ──────────────────────────────
#
# Termal printerda harflar bir-biriga yopishib chiqadi va qari odamga
# o'qish qiyin bo'ladi. `ESC SP n` har harfning O'NG tomoniga n nuqta
# bo'sh joy qo'shadi (standart ESC/POS buyrug'i).
#
# MUHIM: bo'sh joy qo'shilsa bir qatorga sig'adigan belgilar soni
# kamayadi, shuning uchun `receipt_columns` buni hisobga oladi.
DEFAULT_CHAR_SPACING = 1      # nuqta (0 = yopishib turadi)
MAX_CHAR_SPACING = 6

# ─── Qatorlar orasidagi masofa (ESC 3 n) ──────────────────────────────
#
# "zich" — printer o'zi hal qiladi (hech narsa yuborilmaydi)
# "oddiy" / "keng" / "juda_keng" — harf balandligiga qarab hisoblanadi
LINE_SPACINGS = {
    "zich": None,
    "oddiy": 6,
    "keng": 14,
    "juda_keng": 24,
}
DEFAULT_LINE_SPACING = "oddiy"

# Font A balandligi va kengligi (nuqtada), 203 dpi li printerlarda
FONT_A_W = 12
FONT_A_H = 24

# 80mm qog'ozda bosiladigan maydon 72mm = 576 nuqta, 58mm da 48mm = 384
PRINT_DOTS_80 = 576
PRINT_DOTS_58 = 384


def _clamp_char_spacing(value: Optional[int]) -> int:
    try:
        n = int(value if value is not None else DEFAULT_CHAR_SPACING)
    except (TypeError, ValueError):
        n = DEFAULT_CHAR_SPACING
    return max(0, min(MAX_CHAR_SPACING, n))


def _line_spacing_dots(line_spacing: Optional[str], height_mult: int) -> Optional[int]:
    """ESC 3 n uchun nuqta soni. None — printer o'zi hal qiladi."""
    key = (line_spacing or DEFAULT_LINE_SPACING).strip().lower()
    extra = LINE_SPACINGS.get(key, LINE_SPACINGS[DEFAULT_LINE_SPACING])
    if extra is None:
        return None
    return max(1, min(255, FONT_A_H * max(1, height_mult) + extra))


def build_escpos_payload(raw_text: str, cut_paper: bool = True,
                         codepage: int = DEFAULT_CODEPAGE,
                         font_size: str = DEFAULT_FONT_SIZE,
                         char_spacing: Optional[int] = None,
                         line_spacing: Optional[str] = None,
                         print_document: Optional[dict] = None) -> bytes:
    """
    Matnni termal printer tushunadigan baytlarga aylantiradi.

    MUHIM: matnni CP866 ga kodlashning o'zi YETARLI EMAS. Printer sukut
    bo'yicha CP437 (lotin) kod sahifasida o'qiydi, shuning uchun kirill
    harflar tushunarsiz belgilarga aylanib chiqadi. Avval `ESC t 17`
    buyrug'i bilan printerga PC866 kod sahifasini ishlatishini aytamiz.

    Shuningdek `ESC @` bilan printerni tozalaymiz va `ESC ! 0` bilan
    Font A (oddiy o'lcham) ni o'rnatamiz -- aks holda oldingi ishdan
    qolgan kichik shrift (Font B) bilan chop etilishi mumkin.
    """
    if print_document:
        from app.core.receipt_styles import raster_payload
        return raster_payload(print_document, cut_paper=cut_paper)
    clean_text = clean_for_cp866(raw_text or "")

    # MUHIM: Xitoyda ishlab chiqarilgan printerlarda ko'pincha IEROGLIF
    # (Kanji/GB) rejimi yoqilgan bo'ladi -- har IKKI bayt bitta ieroglif
    # deb o'qiladi va kirill matn YAPONCHA/XITOYCHA bo'lib chiqadi.
    # Shuning uchun avval shu rejimni o'chiramiz, keyin kod sahifasini
    # tanlaymiz.
    esc_codepage = b"\x1b\x74" + bytes([max(0, min(255, int(codepage)))])

    # GS ! n — belgi o'lchami. Sozlamadan "katta" tanlansa harflar
    # bo'yiga 2 barobar kattayadi, qator kengligi esa o'zgarmaydi.
    gs_size = b"\x1d\x21" + bytes([_font_spec(font_size)["gs"]])

    # ESC E 1 — qalin (bold) matn, ESC G 1 — ikki marta bosish
    # (double-strike). Ikkisi birga chekni ancha TO'Q qiladi: termal chek
    # vaqt o'tishi bilan xiralashadi, qalin yozuvni esa keksa odamlar ham
    # bemalol o'qiydi. Ikkisi ham standart ESC/POS buyrug'i, shuning uchun
    # qo'llab-quvvatlanmasa ham printer ularni shunchaki e'tiborsiz
    # qoldiradi (qog'ozga begona belgi chiqmaydi).
    esc_bold = b"\x1b\x45\x01" + b"\x1b\x47\x01"

    # ESC SP n — har harfning o'ng tomoniga n nuqta bo'sh joy.
    # Harflar bir-biriga yopishib chiqmasin, keksa odam ham ajrata olsin.
    spacing = _clamp_char_spacing(char_spacing)
    esc_char_sp = b"\x1b\x20" + bytes([spacing])

    # ESC 3 n — qatorlar orasidagi masofa. "zich" tanlansa printer
    # o'zining sukutdagi oralig'ini ishlatadi.
    spec = _font_spec(font_size)
    ls_dots = _line_spacing_dots(line_spacing, spec.get("h", 1))
    esc_line_sp = b"\x1b\x33" + bytes([ls_dots]) if ls_dots is not None else b""

    payload = (ESC_INIT + FS_KANJI_OFF + FS_KANJI_OFF2
               + esc_codepage + ESC_FONT_A + gs_size + esc_bold
               + esc_char_sp + esc_line_sp + _encode_receipt_lines(clean_text, spec, spacing, ls_dots))
    if cut_paper:
        payload += ESC_CUT
    return payload


def receipt_line_roles(text: str) -> List[tuple]:
    """Plain-text roles shared by the encoder and receipt verification."""
    result = []
    amount_next = False
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        total = stripped.startswith(("ЖАМИ:", "ЖАМИ ТЎЛОВ:", "ЖАМИ ТУЛОВ:", "ҚОЛГАН ТЎЛОВ:", "КОЛГАН ТУЛОВ:"))
        amount = amount_next and bool(stripped) and stripped.replace(" ", "").replace(",", "").replace(".", "").isdigit()
        role = "total" if total or amount else "table" if stripped and stripped[0] in "┌├└│" else "body"
        result.append((line, role))
        amount_next = total and stripped.endswith(":")
    return result


def _encode_receipt_lines(text: str, spec: dict, spacing: int, line_dots: Optional[int]) -> bytes:
    body = bytearray()
    for line, role in receipt_line_roles(text):
        if role == "table":
            # Extra character/line spacing breaks continuous CP866 box glyphs.
            body.extend(b"\x1b\x20\x00" + b"\x1b\x33" + bytes([FONT_A_H * spec["h"]]))
        elif role == "total":
            height = min(8, spec["h"] + 1)
            size = ((spec["w"] - 1) << 4) | (height - 1)
            # Keep width unchanged so the amount never falls off the paper.
            body.extend(b"\x1d\x21" + bytes([size]) + b"\x1b\x2d\x01")
            body.extend(b"\x1b\x33" + bytes([min(255, FONT_A_H * height + 6)]))
        body.extend(line.encode("cp866", errors="replace"))
        if role in ("table", "total"):
            body.extend(b"\x1b\x20" + bytes([spacing]) + b"\x1d\x21" + bytes([spec["gs"]]) + b"\x1b\x2d\x00")
            body.extend(b"\x1b\x33" + bytes([line_dots]) if line_dots is not None else b"\x1b\x32")
    return bytes(body)


def receipt_columns(paper_width: int, font_size: str = DEFAULT_FONT_SIZE,
                    char_spacing: Optional[int] = None) -> int:
    """
    Termal printer uchun bir qatordagi belgilar soni.

    203 dpi li ESC/POS printerlarda Font A kengligi 12 nuqta = 1.5 mm,
    bosiladigan maydon 80mm qog'ozda 576 nuqta (72mm), 58mm da 384.

    Bitta belgining egallaydigan joyi:
        (12 + harflar_orasi) x kenglik_ko'paytirgichi

    MUHIM: harflar orasiga bo'sh joy qo'shilsa (ESC SP) bitta belgi
    kengroq bo'ladi va qatorga kamroq belgi sig'adi. Buni hisobga
    olmasak matn qog'ozdan chiqib, chek buzilib ketardi.
    """
    dots = PRINT_DOTS_80 if paper_width >= 80 else PRINT_DOTS_58
    spacing = _clamp_char_spacing(char_spacing)
    cell = (FONT_A_W + spacing) * max(1, _font_spec(font_size)["w"])
    return max(10, dots // cell)


# Dasturning eski sukut sarlavhalari. Bular RESTORAN NOMI emas —
# o'rnatishda avtomatik yozilib qolgan qiymatlar. Shuning uchun ular
# haqiqiy restoran nomini bosib ketmasligi kerak.
STALE_RECEIPT_HEADERS = {"restaron", "restaron restaurant", "restaron pos"}


def receipt_title(settings: Any, restaurant: Any, fallback: str = "Dunyo Choyxonasi") -> str:
    """Chek tepasida chiqadigan nom.

    Tartib:
      1. Admin "Chek sarlavhasi" ga ataylab biror nom yozgan bo'lsa — o'sha;
      2. aks holda RESTORAN NOMI ("Dunyo Choyxonasi");
      3. ikkisi ham yo'q bo'lsa — zahira nom.

    Ilgari 1-qadamda dasturning eski sukut qiymati ("RestAron") ham
    "admin yozgan nom" deb hisoblanardi va chek tepasida restoran
    nomi o'rniga o'sha chiqib ketardi.
    """
    header = (getattr(settings, "receipt_header", None) or "").strip()
    if header and header.lower() not in STALE_RECEIPT_HEADERS:
        return header
    name = (getattr(restaurant, "name", None) or "").strip()
    return name or fallback


def printer_options(settings: Any) -> Dict[str, Any]:
    """Restoran sozlamalaridan chop etish parametrlarini yig'ib beradi.

    Hamma joyda bir xil bo'lishi uchun (oshxona begunogi, mijoz cheki,
    smena hisoboti, sinov cheki) — bitta manba.
    """
    cs = getattr(settings, "printer_char_spacing", None)
    return {
        "codepage": getattr(settings, "printer_codepage", None) or DEFAULT_CODEPAGE,
        "font_size": getattr(settings, "printer_font_size", None) or DEFAULT_FONT_SIZE,
        "char_spacing": _clamp_char_spacing(cs),
        "line_spacing": getattr(settings, "printer_line_spacing", None) or DEFAULT_LINE_SPACING,
    }


# AliPos «С собой» belgisi: oshxona chekida alohida qator, mijoz chekida nom yonida.
TAKEAWAY_KITCHEN = ">> С СОБОЙ <<"


def kitchen_guest_title(guest) -> str:
    """AliPos «Гость N» heading on the kitchen ticket."""
    return f"--- ГОСТЬ {guest} ---"


def by_guest(items):
    """Kitchen lines grouped by guest (stable). Items without a `guest` key keep their order."""
    return sorted(items, key=lambda item: item.get("guest") or 0)
TAKEAWAY_CUSTOMER = " (с собой)"

def merge_receipt_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Bir xil qatorlarni birlashtiradi.

    Mijoz ikki marta non buyurtma qilsa chekda "1 non" ikki qator bo'lib
    emas, "2 non" bo'lib bitta qatorda chiqishi kerak.

    Taom nomi, hajmi (1.5 L), og'irligi va dona narxi bir xil bo'lsa
    qatorlar qo'shiladi. Tortiladigan taomlar (har baliq o'z og'irligida)
    birlashtirilmaydi.
    """
    merged: List[Dict[str, Any]] = []
    index: Dict[tuple, Dict[str, Any]] = {}

    for it in items or []:
        if it.get("is_weighted"):
            merged.append(dict(it))
            continue

        key = (
            it.get("name_cyrillic") or it.get("name") or "",
            (it.get("size") or "").strip(),
            bool(it.get("takeaway")),
            it.get("guest"),
            (it.get("note") or "").strip(),
            round(float(it.get("unit_price") or it.get("price") or 0.0), 2),
        )
        row = index.get(key)
        if row is None:
            row = dict(it)
            index[key] = row
            merged.append(row)
        else:
            row["quantity"] = (row.get("quantity") or 0) + (it.get("quantity") or 0)
            if it.get("total_price") is not None:
                row["total_price"] = (row.get("total_price") or 0.0) + it["total_price"]

    return merged


def format_kitchen_ticket(
    hall_name: Optional[str],
    room_name: Optional[str],
    table_number: Any,
    waiter_name: str,
    items: List[Dict[str, Any]],
    kitchen_note: Optional[str] = None,
    order_time: Optional[datetime] = None,
    paper_width: int = 80,
    notice: Optional[str] = None,
    font_size: str = DEFAULT_FONT_SIZE,
    char_spacing: Optional[int] = None,
    is_reprint: bool = False,
    layout: Optional[dict] = None,
    order_number: Optional[str] = None,
    order_type: Optional[str] = None,
) -> str:
    """
    Oshxona / Bar begunogi (Runner ticket) — To'liq Kirill alifbosida
    """
    col_width = receipt_columns(paper_width, font_size, char_spacing)
    sep = "-" * col_width
    dt = to_uz(order_time) if order_time else uz_now()
    dt_str = dt.strftime("%d.%m.%Y | %H:%M")

    zone = latin_to_cyrillic((room_name or '').strip() or (hall_name or '').strip())
    zone = zone[:1].upper() + zone[1:]
    if order_type == 'takeaway':
        heading = 'С собой'
    elif order_type == 'delivery':
        heading = 'Доставка'
    elif table_number is not None:
        heading = f"{zone or 'Стол'} {table_number}"
    else:
        heading = zone or 'Касса'

    lines = []
    if notice:
        lines.append(_center_line(latin_to_cyrillic(notice).upper(), col_width))
    lines.append(_center_line(heading, col_width))

    # Takroriy begunok: oshpaz buni YANGI buyurtma deb o'ylamasligi kerak.
    if is_reprint:
        lines.append(sep)
        lines.append(_center_line("!!! ТАКРОР !!!", col_width))
        lines.append(_center_line("ЯНГИ БУЮРТМА ЭМАС", col_width))
        lines.append(sep)

    if order_number:
        lines.extend(_wrap_words(f"N# {order_number}", col_width, indent="  "))
    waiter_cyr = latin_to_cyrillic(waiter_name or 'Официант')
    lines.extend(_wrap_words(f"Официант: {waiter_cyr}", col_width, indent="  "))
    if len(f"Вақт: {dt_str}") <= col_width:
        lines.append(f"Вақт: {dt_str}")
    else:
        # "Вақт: 08.10.2026 | 05:20" — tor chekda sana va soat alohida.
        lines.append("Вақт:")
        lines.extend(_wrap_words(dt_str.replace("|", " "), col_width, indent="  "))
    lines.append(sep)

    # ─── Taomlar jadvali (ramkali) ───────────────────────────────
    # Oshpaz qaysi taomdan nechta kerakligini ustunlardan bir qarashda
    # ko'radi — ilgari nom va soni bir qatorda chalkashib ketardi.
    rows = []
    guest_shown = None
    for item in by_guest(merge_receipt_items(items)):
        if item.get("guest") and item["guest"] != guest_shown:
            guest_shown = item["guest"]
            rows.append([kitchen_guest_title(guest_shown), ""])
        raw_name = item.get("name_cyrillic") or item.get("name") or "Таом"
        name = latin_to_cyrillic(raw_name)
        # O'lchanadigan taom hajmi (1.5 L / 1.4 kg) nom bilan birga chiqadi.
        size = (item.get("size") or "").strip()
        if size:
            name = f"{name} [{latin_to_cyrillic(size)}]"
        qty = item.get("quantity") or 1

        if item.get("is_weighted"):
            wt = item.get("weight")
            unit_cyr = latin_to_cyrillic(item.get("unit") or "kg")
            if wt:
                amount = f"{wt:g} {unit_cyr}"
            elif item.get("manual_price") is not None:
                # Summa yozilgan — taom allaqachon tortilgan.
                amount = f"{quantity_text(qty)} та"
            else:
                # Tor chekda uzun yozuv ustunni yeb qo'yadi.
                amount = "ТОРТИЛСИН!" if col_width >= 32 else "ТОРТИШ"
        else:
            amount = f"{quantity_text(qty)} та"

        rows.append([name, amount])
        if item.get("takeaway"):
            # AliPos «С собой»: oshpaz idishga emas, olib ketish qutisiga soladi.
            rows.append([TAKEAWAY_KITCHEN, ""])
        if item.get("note"):
            rows.append([f"* {latin_to_cyrillic(item['note'])}", ""])

    if rows and col_width >= TABLE_MIN_COLS:
        # Nomga kamida 10 belgi qoldiramiz, qolgani son ustuniga.
        amt_cap = max(5, col_width - 10 - 3)
        amt_w = min(_num_width([r[1] for r in rows], 4, "СОНИ"), amt_cap)
        # Sig'maydigan og'irlik KESILMAYDI — qisqartiriladi.
        rows = [[r[0], shorten_amount(r[1], amt_w)] for r in rows]
        amt_w = max(amt_w, _num_width([r[1] for r in rows], 4, "СОНИ"))
        amt_w = min(amt_w, amt_cap)
        name_w = max(6, col_width - amt_w - 3)
        lines.extend(draw_table(
            [{"title": "ТАОМ", "w": name_w, "wrap": True},
             {"title": "СОНИ", "w": amt_w, "align": "right"}],
            rows, col_width,
        ))
    elif rows:
        # Juda tor chek (eng katta shrift) — ramka sig'maydi, nom
        # so'z o'rtasidan uzilib ketardi. Oddiy ro'yxat ko'rinishi.
        lines.append(_pad_line("ТАОМ", "СОНИ", col_width))
        lines.append(sep)
        for nm, amt in rows:
            lines.extend(_name_amount_block(nm, amt, col_width))

    lines.append(sep)
    if kitchen_note:
        note_str = latin_to_cyrillic(kitchen_note)
        lines.extend(_wrap_words(f"Изоҳ: {note_str}", col_width, indent="  "))
        lines.append(sep)

    text = "\n".join(lines) + "\n\n\n"
    if layout:
        from app.core.receipt_styles import styled_receipt
        return styled_receipt(text, 'kitchen', layout, paper_width, {**locals(), 'date': dt_str})
    return text


def format_pre_check(
    restaurant_name: str,
    address: Optional[str],
    phone: Optional[str],
    table_name: str,
    waiter_name: str,
    order_number: str,
    items: List[Dict[str, Any]],
    subtotal: float,
    service_fee_percent: float,
    service_fee_amount: float,
    discount: float,
    total: float,
    receipt_note: Optional[str] = None,
    footer_text: Optional[str] = None,
    wifi_pass: Optional[str] = None,
    created_at: Optional[datetime] = None,
    paper_width: int = 80,
    font_size: str = DEFAULT_FONT_SIZE,
    char_spacing: Optional[int] = None,
    advance_amount: float = 0.0,
    layout: Optional[dict] = None,
    order_type: str = "dine_in",
) -> str:
    """
    Mijoz hisob cheki (Pre-check / Bill) — To'liq Kirill alifbosida
    """
    # "N#5" is the stored table label (the archive search knows it); on paper the "N" turns into the stray "Н#5".
    table_name = re.sub(r'\bN#\s*', '#', table_name or '')
    col_width = receipt_columns(paper_width, font_size, char_spacing)
    sep = "-" * col_width
    double_sep = "=" * col_width
    dt = to_uz(created_at) if created_at else uz_now()
    dt_str = dt.strftime("%d.%m.%Y %H:%M")

    lines = []
    lines.append(double_sep)
    rest_cyr = latin_to_cyrillic(restaurant_name or "Dunyo Choyxonasi")
    lines.append(_center_line(rest_cyr.upper(), col_width))
    addr = address or "Xorazm viloyati, Xiva tumani"
    lines.append(_center_line(latin_to_cyrillic(addr), col_width))
    ph = phone or "+998884593400"
    lines.append(_center_line(f"Тел: {ph}", col_width))
    if wifi_pass:
        lines.append(_center_line(f"Wi-Fi: {wifi_pass}", col_width))
    lines.append(sep)

    tbl_cyr = latin_to_cyrillic(table_name)
    w_cyr = latin_to_cyrillic(waiter_name or 'Ходим')
    stol_s = f"Стол: {tbl_cyr}"
    chek_s = f"Чек: №{order_number}"
    ofi_s = f"Официант: {w_cyr}"

    # Katta shriftda qator kengligi 24 ga tushadi — ikkita yozuvni bitta
    # qatorga tiqishtirsak, ikkalasi ham kesilib qoladi ("Стол: Тер").
    # Shuning uchun tor chekda har birini alohida qatorga chiqaramiz.
    if col_width < 40 or len(stol_s) + len(chek_s) + 1 > col_width:
        lines.extend(_wrap_words(stol_s, col_width, indent="  "))
        lines.extend(_wrap_words(chek_s, col_width, indent="  "))
    else:
        lines.append(_pad_line(stol_s, chek_s, col_width))

    if col_width < 40 or len(ofi_s) + len(dt_str) + 1 > col_width:
        lines.extend(_wrap_words(ofi_s, col_width, indent="  "))
        lines.extend(_wrap_words(dt_str, col_width, indent="  "))
    else:
        lines.append(_pad_line(ofi_s, dt_str, col_width))
    lines.append(sep)
    # ─── Taomlar jadvali (ramkali) ───────────────────────────────
    # Mijoz qaysi taom qancha turganini ustunlardan bir qarashda
    # ko'radi: НОМИ | СОНИ | НАРХИ | СУММА.
    rows = []
    for idx, it in enumerate(merge_receipt_items(items), 1):
        raw_name = it.get("name_cyrillic") or it.get("name") or "Таом"
        name = latin_to_cyrillic(raw_name)
        size = (it.get("size") or "").strip()
        if size:
            name = f"{name} [{latin_to_cyrillic(size)}]"
        if it.get("takeaway"):
            name += TAKEAWAY_CUSTOMER
        qty = it.get("quantity") or 1
        unit_price = it.get("unit_price") or it.get("price") or 0.0
        line_total = it["total_price"] if it.get("total_price") is not None else (qty * unit_price)
        wt = it.get("weight")
        manual = it.get("manual_price")
        unit_cyr = latin_to_cyrillic(it.get("unit") or "kg")

        qty_cell = f"{float(wt) * qty:g} {unit_cyr}" if (it.get("is_weighted") and wt) else quantity_text(qty)
        price_cell = f"{unit_price:,.0f}".replace(",", " ")
        total_cell = f"{line_total:,.0f}".replace(",", " ")

        if it.get("is_weighted") and not wt and manual is None:
            # Hali narxlanmagan — taxminiy summa YOZILMAYDI, aks holda
            # mijoz to'lanmaydigan raqamni ko'radi.
            qty_cell = "?"
            total_cell = "ТОРТИЛМ." if col_width >= 30 else "—"
        elif it.get("is_weighted") and manual is not None and not wt:
            # Summa qo'lda yozilgan, og'irlik yo'q — "1 kg narxi x soni"
            # degan chalkash hisob ko'rsatilmaydi.
            price_cell = "—"

        rows.append([f"{idx}.{name}", qty_cell, price_cell, total_cell])

    if rows and col_width >= TABLE_MIN_COLS:
        qty_w = _num_width([r[1] for r in rows], 2, "#")
        price_w = _num_width([r[2] for r in rows], 5, "НАРХИ")
        sum_w = _num_width([r[3] for r in rows], 5, "СУММА")

        # Nomga kamida MIN_NAME belgi qolishi kerak, aks holda taom nomi
        # so'z o'rtasidan uzilib ketadi ("Шашли / к").
        MIN_NAME = 10
        name4 = col_width - (qty_w + price_w + sum_w + 5)
        name3 = col_width - (qty_w + sum_w + 4)
        name2 = col_width - (sum_w + 3)

        if name4 >= MIN_NAME:
            # Keng chek — rasmdagidek to'liq jadval
            cols = [
                {"title": "НОМИ", "w": name4, "wrap": True},
                {"title": "#", "w": qty_w, "align": "right"},
                {"title": "НАРХИ", "w": price_w, "align": "right"},
                {"title": "СУММА", "w": sum_w, "align": "right"},
            ]
            data = rows
        elif name3 >= MIN_NAME:
            # Dona narxi olib tashlanadi, soni va summa qoladi
            cols = [
                {"title": "НОМИ", "w": name3, "wrap": True},
                {"title": "#", "w": qty_w, "align": "right"},
                {"title": "СУММА", "w": sum_w, "align": "right"},
            ]
            data = [[r[0], r[1], r[3]] for r in rows]
        elif name2 >= 8:
            # Juda tor chek (katta shrift) — soni nom ichiga kiritiladi,
            # shunda nomga ko'proq joy qoladi va so'zlar uzilmaydi.
            cols = [
                {"title": "НОМИ", "w": max(8, name2), "wrap": True},
                {"title": "СУММА", "w": sum_w, "align": "right"},
            ]
            def _narrow_name(name: str, qty: str) -> str:
                # Og'irlik ("1.925 кг") oldiga "x" qo'yilsa ko'paytirish
                # kabi o'qiladi — faqat DONA soni uchun "x" qo'yamiz.
                if qty in ("1", "?", ""):
                    return name
                if qty.replace(".", "", 1).isdigit():
                    return f"{name} x{qty}"
                return f"{name} ({qty.replace(' ', '')})"

            data = [[_narrow_name(r[0], r[1]), r[3]] for r in rows]
        else:
            cols = None
        if cols:
            lines.extend(draw_table(cols, data, col_width))
        else:
            for nm, q, pr, tot in rows:
                lines.extend(_wrap_words(nm, col_width))
                lines.extend(_wrap_words(f"Миқдор: {q}", col_width))
                lines.append(_amount_line("Сумма:", tot, col_width))
                lines.append(sep)
    elif rows:
        # Eng katta shriftda ramka sig'maydi — oddiy ikki qatorli ko'rinish.
        lines.append("Таомлар:")
        for nm, q, pr, tot in rows:
            lines.extend(_wrap_words(nm, col_width, indent="   "))
            lines.append(_amount_line(f"   {q} x {pr}", tot, col_width))

    lines.append(sep)
    # Katta shriftda qator tor (24 yoki 16 belgi) — uzun ruscha-o'zbekcha
    # izohlar sig'masligi uchun qisqa yozuvlardan foydalanamiz.
    narrow = col_width < 32
    if service_fee_percent > 0 or service_fee_amount > 0:
        if order_type == "delivery":
            fee_title = "Доставка"
        else:
            fee_title = "Хизмат" if narrow else "Хизмат ҳақи"
        # The guest checks the sum, so print the amount; keep the rate beside the label.
        if service_fee_percent:
            fee_title += f" {fmt_percent(service_fee_percent)}%"
        value = (f"{service_fee_amount:,.0f}".replace(",", " ") if service_fee_amount
                 else f"{fmt_percent(service_fee_percent)}%")
        lines.append(_amount_line(fee_title + ":", value, col_width))

    if discount > 0:
        disc_str = f"-{discount:,.0f}".replace(",", " ")
        lines.append(_amount_line("Чегирма:" if narrow else "Чегирма (Скидка):",
                                  disc_str, col_width))

    lines.append(double_sep)
    total_str = f"{total:,.0f}".replace(",", " ")
    lines.append(_amount_line("ЖАМИ:" if narrow else "ЖАМИ ТЎЛОВ:", total_str, col_width))
    if advance_amount:
        lines.append(_amount_line('АВАНС:', f'{advance_amount:,.0f}'.replace(',', ' '), col_width))
        lines.append(_amount_line('ҚОЛГАН ТЎЛОВ:', f'{max(0, total-advance_amount):,.0f}'.replace(',', ' '), col_width))
    lines.append(double_sep)

    if receipt_note:
        lines.extend(_wrap_words(f"Изоҳ: {latin_to_cyrillic(receipt_note)}",
                                 col_width, indent="  "))
        lines.append(sep)

    foot = footer_text or "Ташрифингиз учун раҳмат! Дунё Чойхонаси (+998884593400)"
    lines.append(_center_line(latin_to_cyrillic(foot), col_width))

    text = "\n".join(lines) + "\n\n\n"
    if layout:
        from app.core.receipt_styles import styled_receipt
        return styled_receipt(text, 'customer', layout, paper_width, {**locals(), 'date': dt_str})
    return text


format_customer_receipt = format_pre_check


def format_shift_report(
    report_type: str,
    restaurant_name: str,
    shift_number: int,
    cashier_name: str,
    opened_at: Optional[datetime],
    closed_at: Optional[datetime],
    total_orders: int,
    total_sales: float,
    total_cash: float,
    total_card: float,
    total_click: float,
    total_debt: float,
    total_service_fee: float,
    total_waiter_earnings: float,
    waiter_breakdown: Optional[List[Dict[str, Any]]] = None,
    paper_width: int = 80,
    font_size: str = DEFAULT_FONT_SIZE,
    char_spacing: Optional[int] = None,
    total_delivery_fee: float = 0.0,
) -> str:
    """
    X-Report (oraliq hisobot) yoki Z-Report (kassani yopish) — To'liq Kirill alifbosida
    """
    col_width = receipt_columns(paper_width, font_size, char_spacing)
    sep = "-" * col_width
    double_sep = "=" * col_width

    title = "Z - ҲИСОБОТ (КАССА ЁПИЛИШИ)" if report_type.lower() == "z_report" else "X - ҲИСОБОТ (ОРАЛИҚ)"

    lines = []
    lines.append(double_sep)
    lines.append(_center_line(latin_to_cyrillic(restaurant_name or "Dunyo Choyxonasi").upper(), col_width))
    lines.append(_center_line(title, col_width))
    lines.append(sep)

    c_cyr = latin_to_cyrillic(cashier_name or "Кассир")
    smena_s = f"Смена: #{shift_number}"
    kassir_s = f"Кассир: {c_cyr}"
    if len(smena_s) + 1 + len(kassir_s) <= col_width:
        lines.append(_pad_line(smena_s, kassir_s, col_width))
    else:
        lines.extend(_wrap_words(smena_s, col_width, indent="  "))
        lines.extend(_wrap_words(kassir_s, col_width, indent="  "))
    if opened_at:
        opened_at = to_uz(opened_at)
        lines.extend(_wrap_words(f"Очилган: {opened_at.strftime('%d.%m.%Y %H:%M')}",
                                 col_width, indent="  "))
    dt_close = to_uz(closed_at) if closed_at else uz_now()
    lines.extend(_wrap_words(f"Ҳисобот: {dt_close.strftime('%d.%m.%Y %H:%M')}",
                             col_width, indent="  "))
    lines.append(sep)

    narrow = col_width < 32
    lines.append(_amount_line("Буюртмалар:" if narrow else "Ёпилган буюртмалар:",
                              str(total_orders), col_width))
    lines.append(sep)

    lines.append(_amount_line("Нақд:" if narrow else "Нақд пул (Наличные):",
                              f"{total_cash:,.0f}".replace(",", " "), col_width))
    lines.append(_amount_line("Карта:" if narrow else "Банк карта (Карта):",
                              f"{total_card:,.0f}".replace(",", " "), col_width))
    lines.append(_amount_line("Click/Payme:", f"{total_click:,.0f}".replace(",", " "), col_width))
    lines.append(_amount_line("Насия:" if narrow else "Насия / Қарз:",
                              f"{total_debt:,.0f}".replace(",", " "), col_width))
    lines.append(sep)

    lines.append(_amount_line("Хизмат ҳақи:" if narrow else "Жами хизмат ҳақи:",
                              f"{total_service_fee:,.0f}".replace(",", " "), col_width))
    if total_delivery_fee:
        lines.append(_amount_line("Доставка:", f"{total_delivery_fee:,.0f}".replace(",", " "), col_width))
    lines.append(_amount_line("Улушлар:" if narrow else "Официантлар улуши:",
                              f"{total_waiter_earnings:,.0f}".replace(",", " "), col_width))
    lines.append(double_sep)

    lines.append(_amount_line("УМУМИЙ:" if narrow else "УМУМИЙ ТУШУМ:",
                              f"{total_sales:,.0f}".replace(",", " "), col_width))
    lines.append(double_sep)

    if waiter_breakdown:
        if col_width < 24:
            lines.append("ОФИЦИАНТ:")
        elif col_width < 32:
            lines.append("ОФИЦИАНТЛАР:")
        else:
            lines.append("ОФИЦИАНТЛАР КЕСИМИДА:")
        for w in waiter_breakdown:
            w_name = latin_to_cyrillic(w.get("name", "Официант"))
            w_sales = w.get("sales", 0.0)
            w_earn = w.get("earning", 0.0)
            lines.extend(_wrap_words(f" * {w_name}:", col_width, indent="   "))
            sav = f"{w_sales:,.0f}".replace(",", " ")
            ulu = f"{w_earn:,.0f}".replace(",", " ")
            if col_width < 24:
                # Juda tor chekda "Савдо" va "Улуш" alohida qatorda.
                lines.append(_amount_line("  Савдо:", sav, col_width))
                lines.append(_amount_line("  Улуш:", ulu, col_width))
            else:
                lines.append(_amount_line(f"   Савдо: {sav}", f"Улуш: {ulu}", col_width))
        lines.append(sep)

    return "\n".join(lines) + "\n\n\n"


# ─── Windows USB / Spooler To'g'ridan-to'g'ri Chop Etish ─────
import platform
import logging

logger = logging.getLogger("printer_service")


def get_installed_printers() -> List[str]:
    """Tizimga o'rnatilgan printerlar ro'yxatini olish (USB / Network / Virtual)"""
    if platform.system() != "Windows":
        return []
    try:
        import win32print
        printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
        return [p[2] for p in printers]
    except Exception as e:
        logger.warning(f"Printerlarni aniqlashda xatolik: {e}")
        return []


import socket
import re

def is_ip_address(text: Optional[str]) -> bool:
    """Tekshirish: kiritilgan matn IPv4 manzilmi (masalan: 192.168.1.100 yoki 192.168.1.100:9100)"""
    if not text:
        return False
    clean = str(text).strip()
    if ":" in clean:
        clean = clean.split(":", 1)[0]
    parts = clean.split(".")
    if len(parts) != 4:
        return False
    for p in parts:
        if not p.isdigit():
            return False
        val = int(p)
        if val < 0 or val > 255:
            return False
    return True


def detect_transport(value: Optional[str]) -> str:
    """
    Printer ulanish turini bitta funksiyada aniqlash:
    - 'lan': qiymat IPv4 yoki IP:port ko'rinishida bo'lsa
    - 'usb': aks holda (Windows printer nomi)
    """
    return "lan" if is_ip_address(value) else "usb"


def check_lan_printer_status(host_or_ip: str, default_port: int = 9100, timeout: float = 1.0) -> Dict[str, Any]:
    """
    LAN (IP:9100) printer holatini ESC/POS real-time status (DLE EOT n, n=1, 2, 4) orqali tekshirish.
    Har biri uchun 1 soniya timeout bilan 1 bayt o'qiladi.
    Bitlar:
      n=1: bit3 — offline
      n=2: bit2 — qopqoq ochiq, bit5 — qog'oz tugab to'xtagan, bit6 — xato
      n=4: bit2-3 — qog'oz tugayapti, bit5-6 — qog'oz tugagan
    Javob kelmasa 'unknown'.
    """
    raw_target = (host_or_ip or "").strip()
    host, port = raw_target, default_port
    if ":" in host:
        parts = host.split(":", 1)
        host = parts[0]
        try:
            port = int(parts[1])
        except Exception:
            port = default_port

    target_disp = f"{host}:{port}"

    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        s.connect((host, port))
    except (socket.timeout, TimeoutError):
        if s is not None:
            s.close()
        return {
            "transport": "lan",
            "state": "offline",
            "detail": f"Printerga ulanib bo'lmadi ({target_disp})",
            "error": f"Printerga ulanib bo'lmadi ({target_disp})",
        }
    except Exception as e:
        if s is not None:
            s.close()
        return {
            "transport": "lan",
            "state": "offline",
            "detail": f"Printerga ulanib bo'lmadi ({target_disp}): {e}",
            "error": f"Printerga ulanib bo'lmadi ({target_disp})",
        }

    responses: Dict[int, int] = {}
    try:
        for n in (1, 2, 4):
            try:
                s.settimeout(timeout)
                s.sendall(bytes([0x10, 0x04, n]))
                b = s.recv(1)
                if b:
                    responses[n] = b[0]
            except (socket.timeout, TimeoutError):
                pass
            except Exception:
                break
        s.close()
    except Exception:
        try:
            s.close()
        except Exception:
            pass

    if not responses:
        return {
            "transport": "lan",
            "state": "unknown",
            "detail": "Holat aniqlanmadi (printer javob bermadi)",
        }

    b1 = responses.get(1)
    b2 = responses.get(2)
    b4 = responses.get(4)

    # 1. Qog'oz tugaganmi?
    if (b2 is not None and (b2 & (1 << 5))) or (b4 is not None and (b4 & 0x60)):
        return {
            "transport": "lan",
            "state": "paper_out",
            "detail": "Qog'oz tugagan",
            "error": "Qog'oz tugagan",
        }

    # 2. Qopqoq ochiqmi?
    if b2 is not None and (b2 & (1 << 2)):
        return {
            "transport": "lan",
            "state": "cover_open",
            "detail": "Qopqoq ochiq",
            "error": "Qopqoq ochiq",
        }

    # 3. Offline holatdami?
    if b1 is not None and (b1 & (1 << 3)):
        return {
            "transport": "lan",
            "state": "offline",
            "detail": "Printer offline",
            "error": "Printer offline",
        }

    # 4. Printer xatolik holatidami?
    if b2 is not None and (b2 & (1 << 6)):
        return {
            "transport": "lan",
            "state": "error",
            "detail": "Printer xatosi",
            "error": "Printer xatosi",
        }

    # 5. Qog'oz tugayaptimi (ogohlantirish)?
    if b4 is not None and (b4 & 0x0C):
        return {
            "transport": "lan",
            "state": "ok",
            "detail": "Tayyor (Qog'oz tugayapti)",
        }

    return {
        "transport": "lan",
        "state": "ok",
        "detail": "Tayyor",
    }


def check_usb_printer_status(printer_name: str) -> Dict[str, Any]:
    """
    Windows Spooler orqali USB printer holatini (GetPrinter va EnumJobs) tekshirish.
    win32print konstantalari NOMI bilan ishlatiladi.
    """
    target = (printer_name or "").strip()
    if not target:
        return {
            "transport": "usb",
            "state": "error",
            "detail": "Printer sozlanmagan",
            "error": "Printer sozlanmagan",
            "jobs_in_queue": 0,
        }

    if platform.system() != "Windows":
        return {
            "transport": "usb",
            "state": "unknown",
            "detail": "Windows bo'lmagan tizim (holat noma'lum)",
            "jobs_in_queue": 0,
        }

    try:
        import win32print
    except ImportError:
        return {
            "transport": "usb",
            "state": "unknown",
            "detail": "win32print moduli mavjud emas",
            "jobs_in_queue": 0,
        }

    try:
        hPrinter = win32print.OpenPrinter(target)
    except Exception as e:
        return {
            "transport": "usb",
            "state": "error",
            "detail": f"Printer ochilmadi: {e}",
            "error": f"Printer ochilmadi ({target})",
            "jobs_in_queue": 0,
        }

    try:
        pinfo = win32print.GetPrinter(hPrinter, 2)
        status_val = int(pinfo.get("Status", 0) or 0)
        attr_val = int(pinfo.get("Attributes", 0) or 0)

        try:
            jobs = win32print.EnumJobs(hPrinter, 0, -1, 1)
            spooler_jobs = len(jobs)
        except Exception:
            spooler_jobs = 0
    finally:
        win32print.ClosePrinter(hPrinter)

    if status_val & win32print.PRINTER_STATUS_PAPER_OUT:
        return {
            "transport": "usb",
            "state": "paper_out",
            "detail": "Qog'oz tugagan",
            "error": "Qog'oz tugagan",
            "jobs_in_queue": spooler_jobs,
        }

    if status_val & win32print.PRINTER_STATUS_PAPER_JAM:
        return {
            "transport": "usb",
            "state": "error",
            "detail": "Qog'oz tiqilib qolgan (Paper Jam)",
            "error": "Qog'oz tiqilib qolgan",
            "jobs_in_queue": spooler_jobs,
        }

    if status_val & win32print.PRINTER_STATUS_DOOR_OPEN:
        return {
            "transport": "usb",
            "state": "cover_open",
            "detail": "Qopqoq ochiq",
            "error": "Qopqoq ochiq",
            "jobs_in_queue": spooler_jobs,
        }

    if status_val & win32print.PRINTER_STATUS_OFFLINE:
        return {
            "transport": "usb",
            "state": "offline",
            "detail": "Printer offline",
            "error": "Printer offline",
            "jobs_in_queue": spooler_jobs,
        }

    if status_val & win32print.PRINTER_STATUS_NOT_AVAILABLE:
        return {
            "transport": "usb",
            "state": "offline",
            "detail": "Printer mavjud emas",
            "error": "Printer offline",
            "jobs_in_queue": spooler_jobs,
        }

    if attr_val & win32print.PRINTER_ATTRIBUTE_WORK_OFFLINE:
        return {
            "transport": "usb",
            "state": "offline",
            "detail": "Printer offline (Work Offline)",
            "error": "Printer offline",
            "jobs_in_queue": spooler_jobs,
        }

    if status_val & win32print.PRINTER_STATUS_ERROR:
        return {
            "transport": "usb",
            "state": "error",
            "detail": "Printer xatolik holatida",
            "error": "Printer xatosi",
            "jobs_in_queue": spooler_jobs,
        }

    detail = "Tayyor"
    if spooler_jobs > 0:
        detail = f"Tayyor (navbatda: {spooler_jobs})"

    return {
        "transport": "usb",
        "state": "ok",
        "detail": detail,
        "jobs_in_queue": spooler_jobs,
    }


def get_printer_health(printer: Optional[str]) -> Dict[str, Any]:
    """
    Printer holatini aniqlash (LAN yoki USB).
    Qaytaradi: {transport: 'lan'|'usb', state: 'ok'|'offline'|'paper_out'|'cover_open'|'error'|'unknown', detail: str}
    """
    target = (printer or "").strip()
    if not target:
        return {
            "transport": "usb",
            "state": "unknown",
            "detail": "Printer sozlanmagan",
        }

    transport = detect_transport(target)
    if transport == "lan":
        return check_lan_printer_status(target)
    else:
        return check_usb_printer_status(target)


def confirm_lan_delivery(sock, timeout: float) -> None:
    """Detect a printer that dropped the connection before taking the whole ticket.

    `sendall` returning only means our own socket buffer accepted the bytes. After a
    half-close the printer normally closes its side or simply stays quiet; a reset
    instead means it dropped the ticket, and the error propagates as uncertain delivery.
    A device that closes with part of the ticket unread may send its close (FIN)
    first and the reset just after it, so a close is followed by one short look.
    """
    import time
    sock.shutdown(socket.SHUT_WR)
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        sock.settimeout(remaining)
        try:
            # Status bytes (ASB) a printer may send are ignored; only EOF or reset matter.
            if not sock.recv(256):
                time.sleep(LAN_RESET_AFTER_CLOSE_WAIT)
                sock.settimeout(LAN_RESET_AFTER_CLOSE_WAIT)
                sock.recv(1)  # b'' again for a clean close; a late reset raises here
                return
        except (socket.timeout, TimeoutError):
            return


LAN_RESET_AFTER_CLOSE_WAIT = 0.05


def print_to_network_printer(
    ip_or_host: str,
    port: int = 9100,
    raw_text: str = "",
    cut_paper: bool = True,
    codepage: int = DEFAULT_CODEPAGE,
    font_size: str = DEFAULT_FONT_SIZE,
    char_spacing: Optional[int] = None,
    line_spacing: Optional[str] = None,
    print_document: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Wi-Fi yoki Ethernet (LAN kabel) orqali ulangan Xprinterga
    to'g'ridan-to'g'ri TCP Port 9100 orqali chek chop etish.
    Chop etishdan oldin ESC/POS real-time status tekshiriladi.
    """
    host = ip_or_host.strip()
    if ":" in host:
        parts = host.split(":")
        host = parts[0]
        try:
            port = int(parts[1])
        except Exception:
            pass

    from app.core.config import settings as app_settings
    from app.core.printer_status import book, query, decode, snapshot, BLOCKING, STATES

    key = f"{host}:{port}"
    sent = {"success": True, "printer": f"LAN {host}:{port}",
            "message": f"Chek oshxona printeriga ({host}:{port}) tarmoq orqali muvaffaqiyatli yuborildi"}
    delivery_started = False
    s = None
    # One connection per ticket. A printer that answers status questions is asked before
    # the ticket (nothing is sent while paper is out or the cover is open: the ticket
    # waits in the queue) and after it (its answer proves the whole ticket arrived, so
    # no close-wait is needed; trouble after sending makes the ticket uncertain). A
    # printer that never answers is remembered and printed the tested way, unasked.
    with book.lock(key):
        try:
            payload = build_escpos_payload(raw_text, cut_paper=cut_paper,
                                           codepage=codepage, font_size=font_size,
                                           char_spacing=char_spacing, line_spacing=line_spacing, print_document=print_document)

            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(2.5)
            try:
                s.connect((host, port))
            except OSError:
                book.record(key, snapshot('offline', target=key, supports_status=None, latency_ms=None))
                raise
            if book.capable(key) is not False:
                replies = query(s, (2, 4, 3), app_settings.LAN_PRINT_STATUS_TIMEOUT)
                book.learn(key, bool(replies))
                if replies:
                    state = decode(replies)
                    book.record(key, snapshot(state, target=key, supports_status=True, latency_ms=None))
                    if state in BLOCKING:
                        logger.warning(f"Tarmoq printeri ({key}) tayyor emas: {state}")
                        return {"success": False, "printer_state": state,
                                "error": f"{STATES[state][1]} ({key})"}
            delivery_started = True
            s.settimeout(2.5)
            s.sendall(payload)
            if book.capable(key):
                replies = query(s, (2, 4, 3), app_settings.LAN_PRINT_CONFIRM_TIMEOUT)
                if replies:
                    state = decode(replies)
                    book.record(key, snapshot(state, target=key, supports_status=True, latency_ms=None))
                    if state in BLOCKING:
                        return {"success": False, "delivery_unknown": True, "printer_state": state,
                                "error": f"Chop etish paytida: {STATES[state][1]} — chek chala chiqqan bo'lishi mumkin ({key})"}
                    return sent
            confirm_lan_delivery(s, app_settings.LAN_PRINT_CLOSE_TIMEOUT)
            return sent
        except Exception as e:
            logger.error(f"Tarmoq printeriga ({host}:{port}) ulanishda xatolik: {e}")
            return {
                "success": False,
                "error": (f"Printer chekni oxirigacha qabul qilmay ulanishni uzdi ({host}:{port})" if delivery_started
                          else f"Printerga ulanib bo'lmadi ({host}:{port})"),
                "delivery_unknown": delivery_started,
            }
        finally:
            if s is not None:
                s.close()


def print_to_windows_printer(
    raw_text: str,
    printer_name: Optional[str] = None,
    cut_paper: bool = True,
    codepage: int = DEFAULT_CODEPAGE,
    font_size: str = DEFAULT_FONT_SIZE,
    char_spacing: Optional[int] = None,
    line_spacing: Optional[str] = None,
    print_document: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    USB, Windows Spooler yoki Tarmoq (LAN/Wi-Fi IP) orqali chop etish
    """
    target = (printer_name or "").strip()
    if not target:
        return {"success": False, "error": "Printer sozlanmagan"}

    if detect_transport(target) == "lan":
        return print_to_network_printer(target, raw_text=raw_text, cut_paper=cut_paper,
                                        codepage=codepage, font_size=font_size,
                                        char_spacing=char_spacing, line_spacing=line_spacing, print_document=print_document)

    if platform.system() != "Windows":
        return {"success": False, "error": "USB to'g'ridan-to'g'ri chop etish faqat Windows tizimida ishlaydi. Tarmoq printeri uchun IP manzil kiriting (masalan: 192.168.1.100)."}

    # USB holatini tekshirish
    status = check_usb_printer_status(target)
    if status["state"] in ("offline", "paper_out", "cover_open", "error"):
        err_msg = status.get("error") or status.get("detail")
        logger.warning(f"USB printer '{target}' holat xatosi: {err_msg}")
        return {"success": False, "error": f"{err_msg}"}

    delivery_started = False
    try:
        import win32print

        payload = build_escpos_payload(raw_text, cut_paper=cut_paper,
                                       codepage=codepage, font_size=font_size,
                                       char_spacing=char_spacing, line_spacing=line_spacing, print_document=print_document)

        hPrinter = win32print.OpenPrinter(target)
        try:
            hJob = win32print.StartDocPrinter(hPrinter, 1, ("RestAron_Receipt", None, "RAW"))
            try:
                win32print.StartPagePrinter(hPrinter)
                delivery_started = True
                written = win32print.WritePrinter(hPrinter, payload)
                if written != len(payload):
                    raise OSError(f'Incomplete spooler write: accepted {written!r} of {len(payload)} bytes')
                win32print.EndPagePrinter(hPrinter)
            finally:
                win32print.EndDocPrinter(hPrinter)
        finally:
            win32print.ClosePrinter(hPrinter)

        return {"success": True, "printer": target, "message": f"Chek '{target}' printeriga muvaffaqiyatli yuborildi"}
    except Exception as e:
        logger.error(f"Xprinter USB chop etishda xatolik: {e}")
        return {"success": False, "error": str(e), "delivery_unknown": delivery_started}


async def async_print_to_windows_printer(
    raw_text: str,
    printer_name: Optional[str] = None,
    cut_paper: bool = True,
    codepage: int = DEFAULT_CODEPAGE,
    font_size: str = DEFAULT_FONT_SIZE,
    char_spacing: Optional[int] = None,
    line_spacing: Optional[str] = None,
    print_document: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Sinxron printer chop etishni alohida thread'da (asyncio.to_thread) asinxron bajaradi.
    Printer sekin yoki ulanmagan bo'lsa ham FastAPI async event loop'i muzlamaydi.
    """
    return await asyncio.to_thread(
        print_to_windows_printer,
        raw_text=raw_text,
        printer_name=printer_name,
        cut_paper=cut_paper,
        codepage=codepage,
        font_size=font_size,
        char_spacing=char_spacing,
        line_spacing=line_spacing,
        print_document=print_document,
    )


def scan_network_printers(port: int = 9100, timeout: float = 0.35) -> List[Dict[str, Any]]:
    """
    Lokal tarmoqda (x.x.x.1-254) ochiq 9100-portga ega qurilmalarni qidiradi.

    Termal (ESC/POS) printerlar deyarli har doim shu portda "RAW" chop
    etishni qabul qiladi. Shuning uchun bu usul LAN kabeli bilan ulangan
    printerning IP manzilini topishning eng oson yo'li -- foydalanuvchi
    router sozlamalariga kirmasdan, tugma bosib topadi.
    """
    import concurrent.futures

    # Serverning o'z IP manzilini aniqlaymiz
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        local_ip = probe.getsockname()[0]
        probe.close()
    except Exception:
        return []

    parts = local_ip.split(".")
    if len(parts) != 4:
        return []
    subnet = ".".join(parts[:3])

    def check(host_num: int):
        ip = f"{subnet}.{host_num}"
        if ip == local_ip:
            return None
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            if s.connect_ex((ip, port)) == 0:
                s.close()
                return {"ip": ip, "port": port}
            s.close()
        except Exception:
            pass
        return None

    found = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=120) as pool:
        for r in pool.map(check, range(1, 255)):
            if r:
                found.append(r)
    return found


def _send_raw_bytes(payload: bytes, target: str) -> Dict[str, Any]:
    """
    Tayyor ESC/POS baytlarni printerga yuboradi (USB nomi yoki LAN IP).
    Kod sahifasi sinovi kabi maxsus holatlar uchun.
    """
    target = (target or "").strip()
    if not target:
        return {"success": False, "error": "Printer sozlanmagan"}

    if detect_transport(target) == "lan":
        host, port = target, 9100
        if ":" in host:
            host, _, prt = host.partition(":")
            try:
                port = int(prt)
            except Exception:
                pass
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(4.0)
            s.connect((host, port))
            s.sendall(payload)
            s.close()
            return {"success": True, "message": f"{host}:{port} ga yuborildi"}
        except Exception as e:
            return {"success": False, "error": f"{host}:{port} ga ulanib bo'lmadi: {e}"}

    if platform.system() != "Windows":
        return {"success": False, "error": "USB chop etish faqat Windows'da ishlaydi"}
    try:
        import win32print
        h = win32print.OpenPrinter(target)
        try:
            job = win32print.StartDocPrinter(h, 1, ("RestAron_CodepageTest", None, "RAW"))
            try:
                win32print.StartPagePrinter(h)
                written = win32print.WritePrinter(h, payload)
                if written != len(payload):
                    raise OSError(f'Incomplete spooler write: accepted {written!r} of {len(payload)} bytes')
                win32print.EndPagePrinter(h)
            finally:
                win32print.EndDocPrinter(h)
        finally:
            win32print.ClosePrinter(h)
        return {"success": True, "message": f"'{target}' printeriga yuborildi"}
    except Exception as e:
        return {"success": False, "error": str(e)}
