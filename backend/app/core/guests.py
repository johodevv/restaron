"""AliPos «Гость N»: guests inside one order. A guest only groups dishes; money is never split here
(«Разделить заказ по гостям» / «Перенести гостя на другой стол» make separate orders — O8)."""


def guests_needed(items) -> int:
    return max((getattr(item, "guest_number", 1) or 1 for item in items or []), default=1)


def grow_guest_count(order, items) -> None:
    """A dish for «Гость 3» opens guests 1–3 on the order (the waiter pressed «+» before adding)."""
    order.guest_count = max(order.guest_count or 1, guests_needed(items))
