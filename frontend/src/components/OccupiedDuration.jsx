import React, { useEffect, useState } from 'react';
import { occupiedDuration } from '../utils/occupiedDuration';

export default function OccupiedDuration({ since, label = value => value, now: sharedNow }) {
  const [now,setNow] = useState(Date.now);
  useEffect(() => {
    if (sharedNow !== undefined) return;
    const update = () => setNow(Date.now());
    update();
    const timer = setInterval(update,30000);
    document.addEventListener('visibilitychange',update);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange',update); };
  },[since, sharedNow === undefined]);
  const duration = occupiedDuration(since,sharedNow ?? now);
  return <span data-testid="occupied-duration" className="block mt-2 text-sm font-semibold text-amber-200">
    {duration ? <>{label('Band')}: {duration.hours > 0 && `${duration.hours} ${label('soat')} `}{duration.minutes} {label('daq')}</> : label('Bandlik vaqti qayd etilmagan')}
  </span>;
}
