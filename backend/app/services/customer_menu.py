"""Customer-only grouping. No writes to categories or kitchen routing."""
from app.schemas.menu import CategoryWithItems


def group_customer_recommendations(categories, restaurant_id):
    recommended = []
    groups = []
    for category in categories:
        recommended.extend(item for item in category.items if item.show_in_recommendations)
        remaining = [item for item in category.items if not item.show_in_recommendations]
        if remaining:
            groups.append(category.model_copy(update={'items': remaining}))
    if recommended:
        groups.insert(0, CategoryWithItems(
            id=-restaurant_id, restaurant_id=restaurant_id,
            name='Tavsiya etamiz', name_ru='Рекомендуем',
            name_en='We recommend', name_cyrillic='Тавсия этамиз',
            icon='⭐', sort_order=-1, show_on_landing=True,
            created_at=categories[0].created_at, items=recommended,
        ))
    return groups
