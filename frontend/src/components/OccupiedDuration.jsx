import React from 'react';
import { occupiedDuration } from '../utils/occupiedDuration';
import { useServerNow } from '../hooks/useServerNow';

export default function OccupiedDuration({ since, label = value => value, now: sharedNow }) {
  const now = useServerNow();
  const duration = occupiedDuration(since,sharedNow ?? now);
  return <span data-testid="occupied-duration" className="block mt-2 text-sm font-semibold text-amber-200">
    {duration ? <>{label('Band')}: {duration.hours > 0 && `${duration.hours} ${label('soat')} `}{duration.minutes} {label('daq')}</> : label('Bandlik vaqti qayd etilmagan')}
  </span>;
}
