import React, { useState } from 'react';
import { useWaiterPos } from './pos/useWaiterPos';
import { readTillDesign, readWaiterDesign } from './waiterDesign';
import ClassicWaiterView from './classic/ClassicWaiterView';
import AliposWaiterView from './alipos/AliposWaiterView';
import AliposTillView from './till/AliposTillView';
import UnsentOrderExit from '../../components/UnsentOrderExit';

/**
 * Waiter screen and admin till (POSView). All logic is in pos/useWaiterPos.js; the design only
 * decides how it looks. Every device shows the AliPos screens; ?design=classic (waiter) or
 * ?till=classic (admin/cashier till) brings the old design back on that device.
 */
export const WaiterDashboard = props => {
  const pos = useWaiterPos(props);
  const [design] = useState(() => readWaiterDesign());
  const [till] = useState(() => readTillDesign());
  const view = pos.isPrivileged
    ? till === 'alipos' ? <AliposTillView pos={pos} /> : <ClassicWaiterView pos={pos} />
    : design === 'alipos' ? <AliposWaiterView pos={pos} /> : <ClassicWaiterView pos={pos} />;
  return <>{view}<UnsentOrderExit pos={pos} /></>;
};

export default WaiterDashboard;
