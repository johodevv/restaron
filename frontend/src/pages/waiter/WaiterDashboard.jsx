import React, { useState } from 'react';
import { useWaiterPos } from './pos/useWaiterPos';
import { readWaiterDesign } from './waiterDesign';
import ClassicWaiterView from './classic/ClassicWaiterView';
import AliposWaiterView from './alipos/AliposWaiterView';

/**
 * Waiter screen and admin till (POSView). All logic is in pos/useWaiterPos.js; the design only
 * decides how it looks. Waiters can switch a device to the AliPos design with ?design=alipos;
 * the admin till always stays classic.
 */
export const WaiterDashboard = props => {
  const pos = useWaiterPos(props);
  const [design] = useState(() => readWaiterDesign());
  if (!pos.isPrivileged && design === 'alipos') return <AliposWaiterView pos={pos} />;
  return <ClassicWaiterView pos={pos} />;
};

export default WaiterDashboard;
