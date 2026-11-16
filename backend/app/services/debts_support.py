from fastapi import HTTPException

"""
Qarzlar va Nasiya Daftari API — Admin va Ofitsiant
Qarzdorlarni boshqarish, to'lov qabul qilish va SMS eslatmalar yuborish
"""


def validate_debt_customer(name, phone):
    name, phone = (name or '').strip(), (phone or '').strip()
    if len(name) < 2 or name.lower() in {"noma'lum mijoz", "nomalum mijoz", "noma'lum", "nomalum", "unknown", "none"}:
        raise HTTPException(400, "Nasiya uchun mijozning haqiqiy ismini kiriting")
    if len(''.join(c for c in phone if c.isdigit())) < 7:
        raise HTTPException(400, "Nasiya uchun mijoz telefon raqamini kiriting")
    return name, phone
