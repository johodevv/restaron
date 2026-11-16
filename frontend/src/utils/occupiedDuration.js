function occupiedTimestamp(since) {
  if (!since) return null;
  // API timestamps are UTC; older backups may contain no explicit suffix.
  const source = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(since) ? since : `${since}Z`;
  const start = Date.parse(source);
  if (!Number.isFinite(start)) return null;
  return start;
}

export function occupiedStart(since) {
  const start = occupiedTimestamp(since);
  if (start === null) return null;
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Tashkent', day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).format(start).replace(/\//g, '.').replace(', ', ' · ');
}

export function occupiedDuration(since, now = Date.now()) {
  const start = occupiedTimestamp(since);
  if (start === null) return null;
  const minutes = Math.max(0, Math.floor((now-start)/60000));
  return { hours: Math.floor(minutes/60), minutes: minutes%60, totalMinutes: minutes };
}
