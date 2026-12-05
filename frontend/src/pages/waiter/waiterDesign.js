/**
 * Which screen design a device shows: 'classic' (today's) or 'alipos'.
 * Chosen per device and remembered: open the app once with the switch in the address and it stays.
 *  - waiter phone: ?design=alipos | ?design=classic (S5);
 *  - admin/cashier till: ?till=alipos | ?till=classic (O11 flag; the AliPos till itself is S10).
 * Both start classic, so nothing changes on a device until someone switches it.
 */
export const WAITER_DESIGN_KEY = 'restaron_waiter_design';
export const TILL_DESIGN_KEY = 'restaron_till_design';
export const WAITER_DESIGNS = ['classic', 'alipos'];
export const DEFAULT_WAITER_DESIGN = 'classic';

function readDesign(param, key, { search = globalThis.location?.search || '', storage = globalThis.localStorage } = {}) {
  let asked = null;
  try { asked = new URLSearchParams(search).get(param); } catch { /* no URL: use the saved choice */ }
  if (WAITER_DESIGNS.includes(asked)) {
    try { storage?.setItem?.(key, asked); } catch { /* private mode: this visit only */ }
    return asked;
  }
  let saved = null;
  try { saved = storage?.getItem?.(key); } catch { /* storage blocked */ }
  return WAITER_DESIGNS.includes(saved) ? saved : DEFAULT_WAITER_DESIGN;
}

export const readWaiterDesign = options => readDesign('design', WAITER_DESIGN_KEY, options);
export const readTillDesign = options => readDesign('till', TILL_DESIGN_KEY, options);
