import React, { useState } from 'react';
import { useWaiterPos } from './pos/useWaiterPos';
import { readTillDesign, readWaiterDesign } from './waiterDesign';
import ClassicWaiterView from './classic/ClassicWaiterView';
import AliposWaiterView from './alipos/AliposWaiterView';
import AliposTillView from './till/AliposTillView';

/**
 * Waiter screen and admin till (POSView). All logic is in pos/useWaiterPos.js; the design only
 * decides how it looks. Waiters switch a device with ?design=alipos, the admin/cashier till with
 * ?till=alipos (S10 draws it); both stay classic until switched.
 */
export const WaiterDashboard = props => {
  const pos = useWaiterPos(props);
  const [design] = useState(() => readWaiterDesign());
  const [till] = useState(() => readTillDesign());
  if (pos.isPrivileged) return till === 'alipos' ? <AliposTillView pos={pos} /> : <ClassicWaiterView pos={pos} />;
  return design === 'alipos' ? <AliposWaiterView pos={pos} /> : <ClassicWaiterView pos={pos} />;
};

export default WaiterDashboard;
