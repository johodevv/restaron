/**
 * Which screen design a device shows: 'alipos' (every device, by default) or 'classic' (the old one).
 * The old design stays reachable per device, and is remembered once chosen:
 *  - waiter phone: ?design=classic | ?design=alipos;
 *  - admin/cashier till: ?till=classic | ?till=alipos.
 * The keys are new (_v2), so a 'classic' saved while the AliPos screens were opt-in no longer holds a device back.
 */
export const WAITER_DESIGN_KEY = 'restaron_waiter_design_v2';
export const TILL_DESIGN_KEY = 'restaron_till_design_v2';
export const WAITER_DESIGNS = ['classic', 'alipos'];
export const DEFAULT_WAITER_DESIGN = 'alipos';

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
