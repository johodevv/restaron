const rounded = (value, places) => Number(value.toFixed(places));
export const parseWeightedNumber = value => {
  const text = String(value ?? '').trim().replace(/\s/g, '').replace(',', '.');
  return text && /^\d+(?:\.\d+)?$/.test(text) ? Number(text) : NaN;
};

// Units weighed on a scale. A whole number of 100 or more typed for them is grams
// (or millilitres): no dish weighs 100 kg. This also serves phone keypads that have
// no separator key, so "1450" and "1 450" mean 1.450 kg like "1,450" and "1.450".
export const MASS_UNITS = new Set(['kg', 'кг', 'l', 'л', 'litr']);
export const isMassUnit = unit => MASS_UNITS.has(String(unit || 'kg').trim().toLowerCase());
export const isGramsEntry = value => {
  const text = String(value ?? '').replace(/\s/g, '');
  return /^\d+$/.test(text) && Number(text) >= 100;
};
export const kilogramText = value => isGramsEntry(value) ? String(Number(String(value).replace(/\s/g, '')) / 1000) : value;

export function parseKilograms(value) {
  const text = String(kilogramText(value) ?? '').trim().replace(/\s/g, '').replace(',', '.');
  return /^(?:\d+(?:\.\d*)?|\.\d+)$/.test(text) ? Number(text) : NaN;
}

export function convertWeightedInput(item, edited, value) {
  const number = edited === 'weight' ? parseKilograms(value) : parseWeightedNumber(value);
  const rate = Number(item?.unit_price) * (Number(item?.quantity) || 1);
  const valid = Number.isFinite(number) && number >= 0 && Number.isFinite(rate) && rate > 0;
  if (edited === 'weight') return { weight: value, price: valid ? String(rounded(number * rate, 2)) : '' };
  return { price: value, weight: valid ? String(rounded(number / rate, 3)) : '' };
}

export function weightedUpdatePayload(item, edited, price, weight) {
  if (!(Number(item?.unit_price) > 0)) throw new Error('Bir kilogramm yoki litr narxi belgilanmagan. Adminga murojaat qiling.');
  const number = edited === 'weight' ? parseKilograms(weight) : parseWeightedNumber(price);
  if (!Number.isFinite(number) || (edited === 'weight' ? number <= 0 || number > 1000 : number < 0 || number > 1_000_000_000)) {
    throw new Error(edited === 'weight' ? 'Og‘irlikni to‘g‘ri kiriting (masalan: 1,5).' : 'Summani to‘g‘ri kiriting (masalan: 75 000).');
  }
  // Send only the edited field. A rounded preview of kg must not change an
  // exact manually entered amount when the server saves it.
  return edited === 'weight' ? { weight: number } : { price: rounded(number, 2) };
}
