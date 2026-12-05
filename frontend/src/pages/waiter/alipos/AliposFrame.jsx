import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Clock, LayoutGrid, Moon, Sun, Wifi, WifiOff } from 'lucide-react';
import { useTheme } from '../../../context/ThemeContext';
import { useConnectionStatus, checkConnectionNow } from '../../../hooks/useConnectionStatus';
import './alipos.css';

/** The root of every AliPos screen: the chosen colour and light/dark apply only inside it. */
export function AliposRoot({ mode, className = '', children, ...rest }) {
  const { staffColor } = useTheme();
  return <div className={`ap ${className}`} data-ap-mode={mode} data-ap-accent={staffColor} {...rest}>{children}</div>;
}

export function IconButton({ label, badge = 0, tone = '', children, ...rest }) {
  return <button type="button" className={`ap-ib ${tone}`} aria-label={badge ? `${label} (${badge})` : label} title={label} {...rest}>
    {children}
    {badge > 0 && <i className="ap-dot" aria-hidden="true">{badge}</i>}
  </button>;
}

export function ConnectionButton({ ui }) {
  const state = useConnectionStatus();
  const down = state.status === 'down';
  const Icon = down ? WifiOff : Wifi;
  return <IconButton label={ui(down ? 'Aloqa yo‘q' : 'Aloqa bor')} tone={down ? 'ap-ib--down' : 'ap-ib--ok'}
    data-testid="connection-indicator" data-status={down ? 'down' : 'ok'} onClick={() => { void checkConnectionNow(); }}>
    <Icon size={19} className={state.checking ? 'animate-pulse' : ''} aria-hidden="true" />
  </IconButton>;
}

/** Shown inside a table when the kitchen has finished something. */
export function ReadyButton({ pos }) {
  const { label, readyOrders, setActiveTab } = pos;
  if (!readyOrders.length) return null;
  return <IconButton label={label('Tayyorlar')} badge={readyOrders.length} tone="ap-ib--ok" data-testid="ap-ready-button" onClick={() => setActiveTab('ready')}>
    <CheckCircle2 size={19} aria-hidden="true" />
  </IconButton>;
}

export function ModeButton({ mode, onToggle, label }) {
  const Icon = mode === 'dark' ? Sun : Moon;
  return <IconButton label={label('Tungi rejim')} aria-pressed={mode === 'dark'} onClick={onToggle}><Icon size={19} aria-hidden="true" /></IconButton>;
}

export function Pills({ items, value, onChange, label, children, ...rest }) {
  return <nav className="ap-pills" aria-label={label} {...rest}>
    {items.map(item => <button key={item.value} type="button" className="ap-pill" aria-pressed={value === item.value} onClick={() => onChange(item.value)}>
      {item.text}{item.count != null && <span>{item.count}</span>}
    </button>)}
    {children}
  </nav>;
}

/** «Столы» and «Смена» at the bottom. */
export function BottomNav({ active, onTables, onShift, label }) {
  return <nav className="ap-bnav" aria-label={label('Asosiy boshqaruv')}>
    <button type="button" aria-current={active === 'tables' ? 'page' : undefined} onClick={onTables}><LayoutGrid size={20} aria-hidden="true" />{label('Stollar')}</button>
    <button type="button" aria-current={active === 'shift' ? 'page' : undefined} onClick={onShift}><Clock size={20} aria-hidden="true" />{label('Smena')}</button>
  </nav>;
}

/** Things every AliPos screen must keep telling the waiter: data or bill not loaded, changes not saved. */
export function StatusBanners({ pos }) {
  const { activeTab, browsingTables, discardQueue, label, loadError, loadInitialData, mutationStatus, orderReadError, reloadActiveOrder, retryQueue, ui } = pos;
  return <>
    {loadError && <div className="ap-alert" role="alert">
      <AlertCircle size={16} aria-hidden="true" />
      <span>{label("Ma'lumot yuklanmadi:")} {ui(loadError)}</span>
      <button type="button" onClick={() => loadInitialData()}>{label('Qayta urinish')}</button>
    </div>}
    {orderReadError && activeTab === 'pos' && !browsingTables && <div className="ap-alert" role="alert">
      <AlertCircle size={16} aria-hidden="true" />
      <span>{label('Hisob yuklanmadi. Taom qo‘shishdan oldin qayta urining.')}</span>
      <button type="button" onClick={reloadActiveOrder}>{label('Qayta urinish')}</button>
    </div>}
    {mutationStatus.pending > 0 && <div className={mutationStatus.error ? 'ap-alert' : 'ap-saving'} role={mutationStatus.error ? 'alert' : 'status'}>
      <span>{label(mutationStatus.error ? 'Saqlash tasdiqlanmadi. Bajarilmagan amallar navbatda.' : 'Saqlanmoqda...')}{mutationStatus.error?.message && ` ${label(mutationStatus.error.message)}`}</span>
      {mutationStatus.error && <>
        <button type="button" onClick={retryQueue}>{label('Qayta urinish')}</button>
        <button type="button" onClick={discardQueue}>{label('Navbatni bekor qilish')}</button>
      </>}
    </div>}
  </>;
}

/** The clock the cards count minutes from. */
export function useNow(ms = 30000) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const update = () => setNow(Date.now());
    const timer = setInterval(update, ms);
    document.addEventListener('visibilitychange', update);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', update); };
  }, [ms]);
  return now;
}
