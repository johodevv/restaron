"""Menu station values used by old clients and the current admin dropdown."""
from fastapi import HTTPException


STATION_ALIASES = {
    'hot_kitchen': ('hot_kitchen', 'hot', 'kitchen1', 'qozon'),
    'cold_kitchen': ('cold_kitchen', 'cold', 'kitchen2', 'somsa', 'baliq', 'mangal', 'grill', 'fish'),
    'bar': ('bar', 'drink', 'drinks', 'ichimlik', 'ichimliklar', 'choyxona'),
    'customer_only': ('customer_only', 'customer', 'kassa', 'bill_only'),
    'all_kitchens': ('all_kitchens', 'both', 'all'),
}
MENU_STATIONS = {alias: station for station, aliases in STATION_ALIASES.items() for alias in aliases}


def menu_station(value):
    return MENU_STATIONS.get((value or '').strip().lower())


def validated_menu_station(value):
    station = menu_station(value)
    if not station:
        raise HTTPException(422, 'Taom uchun ro‘yxatdan oshxona stansiyasini tanlang')
    return station


def kitchen_route(value):
    station = menu_station(value)
    return {'customer_only': 'kassa', 'all_kitchens': 'all'}.get(station, station)


def pending_stations(history, pending):
    """Preparation completes earlier portions first; later dispatches can use a different station."""
    result = []
    for batch in reversed(history or []):
        if pending <= 0:
            break
        for target in batch['targets']:
            if target['station'] not in result:
                result.append(target['station'])
        pending -= batch['quantity']
    return result
