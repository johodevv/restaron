import React, { useState } from 'react';
import PrinterAlertLine from '../../../components/PrinterAlertLine';
import { AliposRoot, StatusBanners } from '../alipos/AliposFrame';
import { useAliposMode } from '../alipos/aliposMode';
import NotificationsScreen from '../alipos/NotificationsScreen';
import ClassicWaiterView from '../classic/ClassicWaiterView';
import PosDialogs from '../classic/PosDialogs';
import TillCounterList from './TillCounterList';
import TillOrder from './TillOrder';
import TillRail from './TillRail';
import TillShift from './TillShift';
import TillTables from './TillTables';
import './till.css';

const VIEW_START = { scope: 'all', zone: null, query: '' };

/**
 * AliPos admin till: a left rail with «Столы» and the takeaway/delivery lists (S10), and the order screen (S11).
 *
 * Rules: take everything from `pos` (pos/useWaiterPos.js) and call only its actions;
 * never import the API module, the mutation queue or the kitchen/payment endpoints from a screen.
 */
export default function AliposTillView({ pos }) {
  const { activeTab, browsingCounterOrders, browsingTables, goToTables, orderType, selectAdminOrderMode, setActiveTab, useAdminOrderModes } = pos;
  const [mode, toggleMode] = useAliposMode();
  const [view, setView] = useState(VIEW_START);
  const [shift, setShift] = useState(false);

  // The till lives in the admin panel; opened any other way it has no order lists of its own.
  if (!useAdminOrderModes) return <ClassicWaiterView pos={pos} />;

  const notices = activeTab === 'calls' || activeTab === 'ready';
  const hall = orderType === 'table' && browsingTables;
  const counter = orderType !== 'table' && browsingCounterOrders;
  const inOrder = activeTab === 'pos' && !shift && !hall && !counter;

  const showTables = () => { setShift(false); selectAdminOrderMode('table'); };
  const showMode = type => { setShift(false); selectAdminOrderMode(type); };
  const showShift = () => { setActiveTab('pos'); setShift(true); };
  const showNotices = () => { setShift(false); setActiveTab(pos.calls.length && pos.user?.role !== 'cashier' ? 'calls' : 'ready'); };
  const active = notices ? 'notices' : shift ? 'shift' : counter ? orderType : 'table';

  // The windows drawn in the AliPos look are taken out of the classic set, so each opens only once.
  const classicDialogs = inOrder ? { ...pos, weightModalItem: null, sizeModalItem: null, kitchenNoteModalOpen: false, cancelRequest: null } : pos;

  return <>
    <AliposRoot mode={mode} className="ap-screen till" data-testid="pos-workspace" data-waiter-design="alipos" data-till-design="alipos">
      <StatusBanners pos={pos} />
      <PrinterAlertLine />
      {inOrder ? <TillOrder pos={pos} /> : <div className="till-body">
        <TillRail pos={pos} mode={mode} onToggleMode={toggleMode} active={active}
          onTables={showTables} onMode={showMode} onShift={showShift} onNotices={showNotices} />
        <main className="till-main">
          {notices ? <NotificationsScreen pos={pos} />
            : shift ? <TillShift pos={pos} mode={mode} onToggleMode={toggleMode} />
              : counter ? <TillCounterList key={orderType} pos={pos} />
                : <TillTables pos={pos} view={view} onView={patch => setView(previous => ({ ...previous, ...patch }))} />}
        </main>
      </div>}
    </AliposRoot>
    <div className="dunyo-pos" style={{ display: 'contents' }}><PosDialogs pos={classicDialogs} /></div>
  </>;
}
