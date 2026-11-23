"""Shared precision for counted portions, including portions derived from money."""
from typing import Annotated

from pydantic import AfterValidator


def portion(value):
    return round(value, 9)


def validate_portion(value):
    if value != portion(value):
        raise ValueError("Miqdor ko‘pi bilan 9 ta kasr xonasidan iborat bo‘lishi kerak")
    return value


Portion = Annotated[int | float, AfterValidator(validate_portion)]
