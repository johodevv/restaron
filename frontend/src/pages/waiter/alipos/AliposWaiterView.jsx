import { useLanguage } from '../../../context/LanguageContext';
import React, { useEffect, useState } from 'react';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { tableDisplayName } from '../../../utils/tableDirectory';
import PosDialogs from '../classic/PosDialogs';
import { AliposRoot, BottomNav, StatusBanners } from './AliposFrame';
import { useAliposMode, useMenuPhotos, useTableList } from './aliposMode';
import TablesScreen from './TablesScreen';
import NotificationsScreen from './NotificationsScreen';
import ShiftScreen from './ShiftScreen';
import MenuScreen from './MenuScreen';
import OrderScreen, { ExitDialog } from './OrderScreen';
import OrderSheets from './OrderSheets';

const MENU_START = { filter: 'all', categoryId: null, searching: false, query: '' };

/**
 * AliPos Waiter design (S5): tables, notifications, «Смена», and inside a table the menu and the order.
 * The window not redrawn yet (receipt preview) is the classic one.
 *
 * Rules: take everything from `pos` (pos/useWaiterPos.js) and call only its actions;
 * never import the API module, the mutation queue or the kitchen/payment endpoints from a screen.
 */
export default function AliposWaiterView({ pos }) {
  const { getLocationName } = useLanguage();
  const { activeOrder, activeTab, browsingTables, freshCount, goToTables, label, mobileTab, mutationStatus, selectedTable, selectionKey, setActiveTab, setBrowsingTables, setMobileTab } = pos;
  const [mode, toggleMode] = useAliposMode();
  const [asList, toggleList] = useTableList();
  const [photos, togglePhotos] = useMenuPhotos();
  const [shift, setShift] = useState(false);
  const [tableZone, setTableZone] = useState('');
  const [leaving, setLeaving] = useState(false);
  // Where the waiter was in the menu stays while they look at the order; another table starts at the top.
  const [menu, setMenu] = useState(MENU_START);
  useEffect(() => { setMenu(MENU_START); setLeaving(false); }, [selectionKey]);
  useNavigationOverlay('ap-shift', shift, setShift);
  useNavigationOverlay('ap-exit', leaving, setLeaving);

  const inOrder = activeTab === 'pos' && !browsingTables;
  const notices = activeTab === 'calls' || activeTab === 'ready';
  const showTables = () => { setShift(false); goToTables(); };
  const showShift = () => { setActiveTab('pos'); setShift(true); };
  const tableTitle = selectedTable ? tableDisplayName(selectedTable, label, getLocationName) : label('Stol buyurtmasi');
  const hasLines = Boolean(activeOrder?.items?.length) || (mutationStatus.scope === selectionKey && mutationStatus.firstItems?.length > 0);
  const leaveOrder = () => { if (freshCount > 0) setLeaving(true); else setBrowsingTables(true); };
  const leaveMenu = () => { if (hasLines) setMobileTab('cart'); else setBrowsingTables(true); };

  // The windows drawn here are taken out of the classic set, so each opens only once.
  const classicDialogs = { ...pos, weightModalItem: null, sizeModalItem: null, kitchenNoteModalOpen: false, transferModalOpen: false, cancelRequest: null };

  return <>
    <AliposRoot mode={mode} className="ap-screen" data-testid="pos-workspace" data-waiter-design="alipos">
      <StatusBanners pos={pos} />
      {inOrder ? (mobileTab === 'menu'
        ? <MenuScreen pos={pos} title={`${tableTitle} · ${activeOrder?.order_number || label('Yangi hisob')}`} state={menu}
          onState={patch => setMenu(previous => ({ ...previous, ...patch }))} photos={photos} onTogglePhotos={togglePhotos} onBack={leaveMenu} />
        : <OrderScreen pos={pos} title={tableTitle} onExit={leaveOrder} />)
        : notices ? <NotificationsScreen pos={pos} />
          : shift ? <ShiftScreen pos={pos} mode={mode} onToggleMode={toggleMode} asList={asList} onToggleList={toggleList} photos={photos} onTogglePhotos={togglePhotos} />
            : <TablesScreen pos={pos} mode={mode} onToggleMode={toggleMode} asList={asList} zone={tableZone} onZone={setTableZone} />}
      {!inOrder && <BottomNav active={!notices && shift ? 'shift' : 'tables'} onTables={showTables} onShift={showShift} label={label} />}
      {inOrder && leaving && <ExitDialog pos={pos} onClose={() => setLeaving(false)} onLeave={() => { setLeaving(false); setBrowsingTables(true); }} />}
      <OrderSheets pos={pos} />
    </AliposRoot>
    <div className="dunyo-pos" style={{ display: 'contents' }}><PosDialogs pos={classicDialogs} /></div>
  </>;
}
