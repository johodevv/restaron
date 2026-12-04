import React from 'react';
import ClassicWaiterView from '../classic/ClassicWaiterView';

/**
 * AliPos Waiter design (S5). Until S5 builds the screens here, it shows the classic ones, marked
 * data-waiter-design="alipos" so a device switched with ?design=alipos can be recognised.
 *
 * Rules for S5: take everything from `pos` (pos/useWaiterPos.js) and call only its actions;
 * never import the API module, the mutation queue or the kitchen/payment endpoints from a screen.
 */
export default function AliposWaiterView({ pos }) {
  return <ClassicWaiterView pos={pos} design="alipos" />;
}
