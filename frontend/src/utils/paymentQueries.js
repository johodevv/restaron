export function paymentQuery({ restaurantId, startDate, endDate, search = '', waiterSearch = '', beforeId = null }, exporting = false) {
  const query = new URLSearchParams({ restaurant_id: restaurantId, start_date: startDate, end_date: endDate });
  if (search.trim()) query.set('search', search.trim());
  if (waiterSearch.trim()) query.set('waiter_search', waiterSearch.trim());
  if (!exporting) {
    query.set('limit', '50');
    if (beforeId !== null) query.set('before_id', beforeId);
  }
  return query.toString();
}
