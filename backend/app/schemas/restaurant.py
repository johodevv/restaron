"""Validated restaurant API data models."""

from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from app.core.receipt_styles import ReceiptAppearance

class RestaurantCreate(BaseModel):
    name: str = Field(..., min_length=2)
    slug: str = Field(..., min_length=2, max_length=100)
    description: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None

class RestaurantUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    logo_url: Optional[str] = None
    is_active: Optional[bool] = None

class SettingsUpdate(BaseModel):
    active_themes: Optional[List[Literal['elegant-dark', 'fresh-green', 'warm-sunset', 'ocean-blue', 'royal-purple', 'minimalist-white']]] = Field(None, min_length=1, max_length=2)
    show_prices: Optional[bool] = None
    allow_orders: Optional[bool] = None
    allow_orders_from_qr: Optional[bool] = None
    allow_call_waiter: Optional[bool] = None
    allow_reviews: Optional[bool] = None
    language: Optional[Literal['uz', 'oz', 'ru', 'en', 'uz_cyrillic']] = None
    service_fee_percent: Optional[float] = Field(None, ge=0, le=100, allow_inf_nan=False)
    service_fee_takeaway_items: Optional[bool] = None
    lock_after_precheck: Optional[bool] = None
    kitchen_ticket_show_guests: Optional[bool] = None
    delivery_fee_mode: Optional[Literal["none", "percent", "fixed"]] = None
    delivery_fee_value: Optional[float] = Field(None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    receipt_header: Optional[str] = None
    receipt_footer: Optional[str] = None
    receipt_address: Optional[str] = None
    receipt_phone: Optional[str] = None
    receipt_wifi_pass: Optional[str] = None
    printer_paper_width: Optional[Literal[58, 80]] = None
    printer_codepage: Optional[int] = Field(None, ge=0, le=255)
    printer_font_size: Optional[Literal['normal', 'katta', 'juda_katta']] = None
    customer_receipt_style: Optional[Literal['dunyo', 'aliposter']] = None
    kitchen_receipt_style: Optional[Literal['dunyo', 'aliposter']] = None
    customer_receipt_options: Optional[ReceiptAppearance] = None
    kitchen_receipt_options: Optional[ReceiptAppearance] = None
    printer_char_spacing: Optional[int] = Field(None, ge=0, le=10)
    printer_line_spacing: Optional[Literal['zich', 'oddiy', 'keng', 'juda_keng']] = None
    archive_retention_years: Optional[int] = Field(None, ge=1, le=20)
    allow_debt_payment: Optional[bool] = None
    enable_telegram_notifications: Optional[bool] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    enable_sms_reminders: Optional[bool] = None
    sms_provider_api_key: Optional[str] = None
    sms_template: Optional[str] = None
    printer_customer_name: Optional[str] = None
    printer_kitchen1_name: Optional[str] = None
    printer_kitchen2_name: Optional[str] = None
    kitchen1_title: Optional[str] = None
    kitchen2_title: Optional[str] = None
    printer_bar_name: Optional[str] = None
    bar_title: Optional[str] = None
    auto_print_kitchen: Optional[bool] = None
    auto_print_customer_bill: Optional[bool] = None
    direct_qr_access: Optional[bool] = None
    enable_chef_kds: Optional[bool] = None

class CommissionPayRequest(BaseModel):
    amount: float
    note: Optional[str] = None

class CommissionRateUpdate(BaseModel):
    commission_percent: float = Field(..., ge=0.0, le=100.0)
