import React from 'react';
import { Languages, Moon, Palette, Server, UserRound, Volume2 } from 'lucide-react';
import AdminProfileButton from '../../../components/AdminProfileButton';
import { useLanguage } from '../../../context/LanguageContext';
import { useTheme } from '../../../context/ThemeContext';
import { useConnectionStatus } from '../../../hooks/useConnectionStatus';
import { STAFF_COLORS } from '../../../utils/brand';
import { LANGUAGES } from '../alipos/aliposMode';
import { money } from '../alipos/tableModel';
import { tillScreen } from './tillModel';

/** «Смена» at the till: what is open in the hall and this device's settings. */
export default function TillShift({ pos, mode, onToggleMode }) {
  const { label, setSoundEnabled, soundEnabled, tables, ui, user } = pos;
  const { lang, setLang } = useLanguage();
  const { staffColor, setStaffColor } = useTheme();
  const down = useConnectionStatus().status === 'down';
  const hall = tillScreen(tables, { userId: user?.id });
  const toggle = (Icon, text, on, onChange) => <button type="button" role="switch" aria-checked={on} className="ap-kv" onClick={onChange}>
    <span><Icon size={17} aria-hidden="true" />{label(text)}</span><i className="ap-switch" aria-hidden="true" />
  </button>;

  return <>
    <header className="till-head"><h1 className="ap-title">{label('Smena')}</h1></header>
    <div className="ap-scroll till-shift" data-testid="till-shift">
      <div className="ap-hero"><em>{label('Zalda ochiq summa')}</em><strong data-testid="till-open-total">{money(hall.openTotal)} {label('so‘m')}</strong></div>
      <div className="ap-card"><em>{label('Zalda band')}</em><b>{hall.occupied} / {hall.total}</b></div>
      <div className="ap-card ap-settings">
        <div className="ap-kv"><span><Server size={17} aria-hidden="true" />{label('Server')}</span>
          <b className={down ? 'ap-bad' : 'ap-good'}>{ui(down ? 'Aloqa yo‘q' : 'Aloqa bor')}</b></div>
        {toggle(Moon, 'Tungi rejim', mode === 'dark', onToggleMode)}
        {toggle(Volume2, 'Ovoz', soundEnabled, () => setSoundEnabled(!soundEnabled))}
        <label className="ap-kv"><span><Languages size={17} aria-hidden="true" />{label('Til')}</span>
          <select value={lang} onChange={event => setLang(event.target.value)}>
            {LANGUAGES.map(([code, title]) => <option key={code} value={code}>{title}</option>)}
          </select></label>
        <div className="ap-kv"><span><Palette size={17} aria-hidden="true" />{label('Dastur rangi')}</span>
          <span className="ap-colors">{STAFF_COLORS.map(color => <button key={color.slug} type="button" aria-label={label(color.name)} title={label(color.name)}
            aria-pressed={staffColor === color.slug} style={{ '--ap-swatch': color.swatch }} onClick={() => setStaffColor(color.slug)} />)}</span></div>
        <AdminProfileButton className="ap-kv"><span><UserRound size={17} aria-hidden="true" />{label('Mening profilim')}</span><b>›</b></AdminProfileButton>
      </div>
    </div>
  </>;
}
