// Reports use the restaurant calendar, regardless of the phone's time zone.
const calendar = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Tashkent', year: 'numeric', month: '2-digit', day: '2-digit',
});

export function tashkentDate(now = new Date()) {
  const parts = Object.fromEntries(calendar.formatToParts(now).map(part => [part.type, part.value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export function reportDateRange(preset, now = new Date()) {
  if (preset === 'all') return { start: '', end: '' };
  const today = tashkentDate(now);
  if (preset === 'today') return { start: today, end: today };
  if (preset === 'this_month') return { start: `${today.slice(0, 8)}01`, end: today };
  if (preset === 'yesterday') {
    // Shift a calendar date in UTC; local DST and device settings cannot change it.
    const day = new Date(`${today}T00:00:00Z`);
    day.setUTCDate(day.getUTCDate() - 1);
    const yesterday = day.toISOString().slice(0, 10);
    return { start: yesterday, end: yesterday };
  }
  throw new RangeError(`Unknown report date preset: ${preset}`);
}
