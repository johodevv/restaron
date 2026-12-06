import { useState, useSyncExternalStore } from 'react';

/** Light or dark for every staff screen on this device: one choice, shared by all of them (and written on <html>). */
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

const modeListeners = new Set();
let currentMode = null;

function markPage(mode) {
  try { globalThis.document?.documentElement?.setAttribute('data-staff-mode', mode); } catch { /* no page (tests) */ }
}

/** The device's staff mode; also puts it on <html data-staff-mode> so the older screens follow it. */
export function staffMode() {
  if (currentMode === null) {
    currentMode = normalizeStaffMode(read(STAFF_MODE_KEY));
    markPage(currentMode);
  }
  return currentMode;
}

export function setStaffMode(next) {
  currentMode = normalizeStaffMode(next);
  write(STAFF_MODE_KEY, currentMode);
  markPage(currentMode);
  modeListeners.forEach(listener => listener());
}

function subscribeMode(listener) {
  modeListeners.add(listener);
  return () => modeListeners.delete(listener);
}

/** Every screen that asks gets the same mode, and «Tungi rejim» anywhere switches all of them at once. */
export function useAliposMode() {
  const mode = useSyncExternalStore(subscribeMode, staffMode, staffMode);
  const toggleMode = () => setStaffMode(staffMode() === 'dark' ? 'light' : 'dark');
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
