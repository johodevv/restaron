import api from './api.js';

// The QR page used to wait for the table scan, then for the menu code chunk, and
// only then ask for the menu. Starting the menu request as soon as the table's
// restaurant is known removes one round trip from the guest's first screen.
const MAX_AGE_MS = 30000;
const pending = new Map();

export function prefetchCustomerMenu(restaurantId, now = Date.now()) {
  if (!restaurantId) return;
  const cached = pending.get(restaurantId);
  if (cached && now - cached.at < MAX_AGE_MS) return;
  const request = api.get(`/menu/customer/${restaurantId}`);
  request.catch(() => {});
  pending.set(restaurantId, { request, at: now });
}

export function takePrefetchedMenu(restaurantId, now = Date.now()) {
  const cached = pending.get(restaurantId);
  pending.delete(restaurantId);
  return cached && now - cached.at < MAX_AGE_MS ? cached.request : null;
}
