const languages = ['uz', 'oz', 'ru', 'en'];
const staffRoles = ['admin', 'developer', 'cashier', 'waiter'];

export const isLanguage = value => languages.includes(value);

export function languagePreferenceKey(user) {
  return user?.id != null && staffRoles.includes(user.role)
    ? `restaron_staff_language:${user.restaurant_id ?? ''}:${user.id}`
    : 'restaron_language';
}

export function readLanguagePreference(storage, user) {
  const key = languagePreferenceKey(user);
  try {
    const saved = storage.getItem(key);
    if (isLanguage(saved)) return saved;
  } catch { /* A blocked browser store must not prevent opening the panel. */ }
  return key === 'restaron_language' ? 'uz' : 'ru';
}
