import { useState } from 'react';

/** Light or dark for the AliPos screens (and its login page) on this device. The classic screens stay dark. */
export const STAFF_MODE_KEY = 'restaron_staff_mode';
export const TABLE_LIST_KEY = 'restaron_table_list';
export const MENU_PHOTOS_KEY = 'restaron_menu_photos';
export const LANGUAGES = [['uz', 'O‘zbekcha'], ['oz', 'Ўзбекча'], ['ru', 'Русский'], ['en', 'English']];

export const normalizeStaffMode = value => value === 'dark' ? 'dark' : 'light';

function read(key, storage = globalThis.localStorage) {
  try { return storage?.getItem?.(key) ?? null; } catch { return null; }
}
function write(key, value, storage = globalThis.localStorage) {
  try { storage?.setItem?.(key, value); } catch { /* private mode: this visit only */ }
}

export function useAliposMode() {
  const [mode, setMode] = useState(() => normalizeStaffMode(read(STAFF_MODE_KEY)));
  const toggleMode = () => setMode(previous => {
    const next = previous === 'dark' ? 'light' : 'dark';
    write(STAFF_MODE_KEY, next);
    return next;
  });
  return [mode, toggleMode];
}

/** Dish pictures in the menu; on unless this device switched them off. */
export function useMenuPhotos() {
  const [photos, setPhotos] = useState(() => read(MENU_PHOTOS_KEY) !== '0');
  const togglePhotos = () => setPhotos(previous => {
    write(MENU_PHOTOS_KEY, previous ? '0' : '1');
    return !previous;
  });
  return [photos, togglePhotos];
}

export function useTableList() {
  const [list, setList] = useState(() => read(TABLE_LIST_KEY) === '1');
  const toggleList = () => setList(previous => {
    write(TABLE_LIST_KEY, previous ? '0' : '1');
    return !previous;
  });
  return [list, toggleList];
}
