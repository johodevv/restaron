/**
 * Which waiter screen design a device shows: 'classic' (today's) or 'alipos' (S5, being built).
 * Chosen per device: open the app once with ?design=alipos (or ?design=classic) and it is remembered.
 * The admin till always stays classic.
 */
export const WAITER_DESIGN_KEY = 'restaron_waiter_design';
export const WAITER_DESIGNS = ['classic', 'alipos'];
export const DEFAULT_WAITER_DESIGN = 'classic';

export function readWaiterDesign({ search = globalThis.location?.search || '', storage = globalThis.localStorage } = {}) {
  let asked = null;
  try { asked = new URLSearchParams(search).get('design'); } catch { /* no URL: use the saved choice */ }
  if (WAITER_DESIGNS.includes(asked)) {
    try { storage?.setItem?.(WAITER_DESIGN_KEY, asked); } catch { /* private mode: this visit only */ }
    return asked;
  }
  let saved = null;
  try { saved = storage?.getItem?.(WAITER_DESIGN_KEY); } catch { /* storage blocked */ }
  return WAITER_DESIGNS.includes(saved) ? saved : DEFAULT_WAITER_DESIGN;
}
