import { useEffect, useState } from 'react';
import { serverClock } from '../utils/serverClock';

export function useServerNow(ms = 30000) {
  const [now, setNow] = useState(serverClock.now);
  useEffect(() => {
    const update = () => setNow(serverClock.now());
    const unsubscribe = serverClock.subscribe(update);
    update();
    const timer = setInterval(update, ms);
    document.addEventListener('visibilitychange', update);
    return () => {
      unsubscribe();
      clearInterval(timer);
      document.removeEventListener('visibilitychange', update);
    };
  }, [ms]);
  return now;
}
