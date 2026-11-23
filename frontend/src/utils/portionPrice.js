export const roundPortion = value => Number(value.toFixed(9));
export const portionText = value => Number(value).toFixed(9).replace(/\.?0+$/, '');

// Use decimal arithmetic so that the preview and the server round half cents alike.
function decimalParts(input, places) {
  const value = String(input).trim().replace(',', '.');
  if (!/^\d*\.?\d*$/.test(value) || !/\d/.test(value) || value.length > 24) return null;
  const [whole, fraction = ''] = value.split('.');
  if (fraction.length > places) return null;
  return { digits: BigInt((whole || '0') + fraction), scale: 10n ** BigInt(fraction.length) };
}

export function parsePortion(input) {
  const value = decimalParts(input, 9);
  return value && value.digits > 0n ? Number(value.digits) / Number(value.scale) : null;
}

function nearest(numerator, denominator) {
  return (2n * numerator + denominator) / (2n * denominator);
}

export function portionPrice(unitPrice, field, input) {
  const price = decimalParts(unitPrice, 9);
  const value = decimalParts(input, field === 'quantity' ? 9 : 2);
  if (!price || !value || value.digits <= 0n) return null;
  const scale = 1000000000n;
  let units;
  if (field === 'quantity') {
    units = value.digits * scale / value.scale;
  } else {
    if (!price.digits) return null;
    units = nearest(value.digits * price.scale * scale, value.scale * price.digits);
  }
  if (units <= 0n || units > 500n * scale) return null;
  const cents = nearest(price.digits * units * 100n, price.scale * scale);
  if (field === 'amount' && cents !== value.digits * 100n / value.scale) return null;
  return { quantity: Number(units) / Number(scale), amount: Number(cents) / 100 };
}
