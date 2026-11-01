export function occupiedDuration(since, now = Date.now()) {
  if (!since) return null;
  // API timestamps are UTC; older backups may contain no explicit suffix.
  const source = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(since) ? since : `${since}Z`;
  const start = Date.parse(source);
  if (!Number.isFinite(start)) return null;
  const minutes = Math.max(0, Math.floor((now-start)/60000));
  return { hours: Math.floor(minutes/60), minutes: minutes%60, totalMinutes: minutes };
}
