import React, { useLayoutEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { useLanguage } from '../context/LanguageContext';
import { posLabel } from '../utils/posLabels';
import { ShoppingCart, Table, Settings, LayoutDashboard, Archive, Users, Wallet, UtensilsCrossed, FileSpreadsheet, Trophy, Palette, RefreshCw } from 'lucide-react';

const sections = [
  { title: 'Restoran', items: [['menu', 'Menyu va taomlar', UtensilsCrossed], ['tables', 'Stollar va QR', Table], ['staff', 'Xodimlar', Users]] },
  { title: 'Sozlash', items: [['settings', 'Restoran sozlamalari', Settings], ['themes', 'Dizayn va temalar', Palette]] },
];
const reportSections = [
  { title: 'Hisobotlar', items: [['overview', 'Xulosa', LayoutDashboard], ['waiter_kpi', 'Ofitsiantlar KPI', Trophy], ['receipts', 'Cheklar arxivi', Archive], ['kitchen_cancellations', 'Taom bekor qilishlar', Archive], ['debts', 'Qarzlar', Wallet]] },
];
export const sectionAllowed = (role, key) => key === 'receipts' ? role === 'admin' : role !== 'cashier' || ['pos', 'debts', 'payments'].includes(key);

export function isReportTab(tab) {
  return tab === 'payments' || reportSections[0].items.some(([key]) => key === tab);
}

export function isManagementTab(tab) {
  return sections.some(group => group.items.some(([key]) => key === tab));
}

function NavButton({ id, title, icon: Icon, tab, onNavigate, active = tab === id, primary = false }) {

  return <button type="button" data-tab={id} id={`admin-${primary ? 'primary' : 'tab'}-${id}`} aria-current={active ? 'page' : undefined} onClick={() => onNavigate(id)} className="admin-nav-button"><Icon size={20} /><span>{title}</span></button>;
}
export function AdminPrimaryNavigation({ tab, onNavigate, role, onRefresh }) {
  const { lang } = useLanguage();
  const label = text => posLabel(text, lang);
  const [headerSlot, setHeaderSlot] = useState(null);
  useLayoutEffect(() => {
    setHeaderSlot(document.getElementById('admin-primary-navigation-slot'));
  }, []);
  const navigation = <nav aria-label={label('Asosiy boshqaruv')} className="admin-primary-nav">
    <NavButton id="pos" title={label('Buyurtma olish')} icon={ShoppingCart} tab={tab} onNavigate={onNavigate} />
    {sectionAllowed(role, 'payments') && <NavButton id="payments" primary title={label('Hisobotlar')} icon={FileSpreadsheet} tab={tab} onNavigate={() => onNavigate(sectionAllowed(role, 'overview') ? 'overview' : 'payments')} active={isReportTab(tab)} />}
    {sectionAllowed(role, 'tables') && <NavButton id="tables" title={label('Stollar va QR')} icon={Table} tab={tab} onNavigate={onNavigate} />}
    {role !== 'cashier' && <button type="button" aria-current={isManagementTab(tab) ? 'page' : undefined} onClick={() => onNavigate('menu')} className="admin-nav-button"><Settings size={20} /><span>{label('Boshqaruv')}</span></button>}
    {onRefresh && <button type="button" aria-label={label('Ma’lumotlarni yangilash')} title={label('Yangilash')} onClick={onRefresh} className="admin-nav-button ml-auto"><RefreshCw size={20} /></button>}
  </nav>;
  return headerSlot ? createPortal(navigation, headerSlot) : navigation;
}
export function AdminSectionNavigation({ tab, onNavigate, role }) {
  const { lang } = useLanguage();
  const label = text => posLabel(text, lang);
  if (!isManagementTab(tab) && !isReportTab(tab)) return null;
  const visibleSections = isReportTab(tab) ? reportSections : sections;
  return <nav aria-label={label(isReportTab(tab) ? 'Hisobot bo‘limlari' : 'Boshqaruv bo‘limlari')} className={`admin-section-nav ${isReportTab(tab) ? 'admin-report-nav' : ''}`}>
    {visibleSections.map(group => {
      const items = group.items.filter(([key]) => sectionAllowed(role, key));
      return items.length > 0 && <div key={group.title}><p>{label(group.title)}</p>{items.map(([key, title, icon]) => <NavButton key={key} id={key} title={label(title)} icon={icon} tab={tab} onNavigate={onNavigate} />)}</div>;
    })}
  </nav>;
}
