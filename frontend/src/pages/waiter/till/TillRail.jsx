import React from 'react';
import { Armchair, Bell, Clock, Moon, ShoppingBag, Sun, Truck } from 'lucide-react';
import { counterOrderLabels } from '../../../utils/counterOrders';
import { ConnectionButton } from '../alipos/AliposFrame';

/** The till's left rail: order types, «Смена», calls and ready dishes, light/dark. */
export default function TillRail({ pos, mode, onToggleMode, active, onTables, onMode, onShift, onNotices }) {
  const { calls, label, modeSwitchBusy, readyOrders, ui, useAdminOrderModes, user } = pos;
  const notices = (user?.role === 'cashier' ? 0 : calls.length) + readyOrders.length;
  const entry = (key, Icon, text, onClick, extra = {}) => <button type="button" className="till-tab" data-testid={`till-rail-${key}`}
    aria-current={active === key ? 'page' : undefined} onClick={onClick} {...extra}>
    <Icon size={20} aria-hidden="true" /><span>{text}</span>
    {key === 'notices' && notices > 0 && <i className="till-count" aria-hidden="true">{notices}</i>}
  </button>;

  return <nav className="till-rail" aria-label={label('Asosiy boshqaruv')}>
    {entry('table', Armchair, label('Stollar'), onTables, { disabled: modeSwitchBusy })}
    {useAdminOrderModes && <>
      {entry('takeaway', ShoppingBag, <span lang="ru">{counterOrderLabels.takeaway}</span>, () => onMode('takeaway'), { disabled: modeSwitchBusy })}
      {entry('delivery', Truck, <span lang="ru">{counterOrderLabels.delivery}</span>, () => onMode('delivery'), { disabled: modeSwitchBusy })}
    </>}
    <span className="till-space" />
    {entry('shift', Clock, label('Smena'), onShift)}
    {entry('notices', Bell, label('Chaqiruvlar'), onNotices, { 'aria-label': notices ? `${label('Chaqiruvlar')} (${notices})` : label('Chaqiruvlar') })}
    <ConnectionButton ui={ui} />
    <button type="button" className="till-tab till-tab--mode" aria-pressed={mode === 'dark'} onClick={onToggleMode}>
      {mode === 'dark' ? <Sun size={20} aria-hidden="true" /> : <Moon size={20} aria-hidden="true" />}<span>{label('Tungi rejim')}</span>
    </button>
  </nav>;
}
