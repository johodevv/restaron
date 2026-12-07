import React, { useState } from 'react';
import { useLanguage } from '../../../../context/LanguageContext';
import Sheet from '../../../waiter/alipos/Sheet';
import { AliposRoot } from '../../../waiter/alipos/AliposFrame';
import { createPortal } from 'react-dom';
import { checkLimits, restOfAbc, SETTING_KINDS, WEEKDAYS } from './reportModel';

/** «Категория», «День недели», «Интервал», «Вариация» and the ABC/XYZ limits — only for the reports that use them. */
export default function ReportSettings({ kind, settings, onChange, categories, mode, ui }) {
  const { getCategoryName } = useLanguage();
  const [editing, setEditing] = useState(false);
  const names = [...new Set([...categories, ...settings.categories])];
  const toggle = name => onChange({ categories: settings.categories.includes(name) ? settings.categories.filter(value => value !== name) : [...settings.categories, name] });
  if (!SETTING_KINDS.category.includes(kind)) return null;
  return <div className="apr-settings">
    <details className="apr-multi" data-testid="apr-categories">
      <summary>{ui('Kategoriya')}: {settings.categories.length ? settings.categories.map(getCategoryName).join(', ') : ui('Hammasi')}</summary>
      <div>
        {settings.categories.length > 0 && <button type="button" className="apr-link" onClick={() => onChange({ categories: [] })}>{ui('Tanlovni tozalash')}</button>}
        {names.map(name => <label key={name}><input type="checkbox" checked={settings.categories.includes(name)} onChange={() => toggle(name)} />{getCategoryName(name)}</label>)}
        {!names.length && <p className="apr-hint">{ui('Kategoriyalar yo‘q')}</p>}
      </div>
    </details>
    {SETTING_KINDS.weekday.includes(kind) && <>
      <label className="apr-field"><span>{ui('Hafta kuni')}</span>
        <select value={settings.weekday} data-testid="apr-weekday" onChange={event => onChange({ weekday: event.target.value })}>
          <option value="">{ui('Hammasi')}</option>
          {WEEKDAYS.map((name, index) => <option key={name} value={index + 1}>{ui(name)}</option>)}
        </select></label>
      <label className="apr-field"><span>{ui('Vaqt oralig‘i')}</span>
        <select value={settings.interval} data-testid="apr-interval" onChange={event => onChange({ interval: Number(event.target.value) })}>
          {[1, 2, 3, 4, 6].map(hours => <option key={hours} value={hours}>{ui('{0} soat', hours)}</option>)}
        </select></label>
    </>}
    {SETTING_KINDS.abc.includes(kind) && <>
      <label className="apr-field"><span>{ui('Variatsiya')}</span>
        <select value={settings.variation} data-testid="apr-variation" onChange={event => onChange({ variation: event.target.value })}>
          <option value="day">{ui('Kun')}</option>
          <option value="week">{ui('Hafta')}</option>
        </select></label>
      <p className="apr-limits" data-testid="apr-limits">A {settings.a} · B {settings.b} · C {restOfAbc(settings.a, settings.b)} · X {settings.x} · Y {settings.y}
        <button type="button" className="apr-link" data-testid="apr-limits-edit" onClick={() => setEditing(true)}>{ui('O‘zgartirish')}</button></p>
    </>}
    {editing && <Limits settings={settings} mode={mode} ui={ui} onClose={() => setEditing(false)} onSave={values => { onChange(values); setEditing(false); }} />}
  </div>;
}

function Limits({ settings, mode, onClose, onSave, ui }) {
  const [draft, setDraft] = useState({ a: String(settings.a), b: String(settings.b), x: String(settings.x), y: String(settings.y) });
  const [error, setError] = useState('');
  const field = (key, title) => <label className="apr-field"><span>{title}</span>
    <input inputMode="decimal" value={draft[key]} data-testid={`apr-limit-${key}`} onChange={event => setDraft(previous => ({ ...previous, [key]: event.target.value }))} /></label>;
  const save = event => {
    event.preventDefault();
    const result = checkLimits(draft);
    if (result.error) setError(result.error); else onSave(result.values);
  };
  return createPortal(<AliposRoot mode={mode}><Sheet center title={ui('ABC/XYZ chegaralari')} closeLabel={ui('Yopish')} onClose={onClose} data-testid="apr-limits-dialog">
    <form className="apr-form" onSubmit={save}>
      {field('a', ui('A — tushum ulushi, %'))}
      {field('b', ui('B — tushum ulushi, %'))}
      <p className="apr-hint">C — {restOfAbc(draft.a, draft.b) ?? '—'} %</p>
      {field('x', ui('X — tarqoqlik chegarasi, %'))}
      {field('y', ui('Y — tarqoqlik chegarasi, %'))}
      {error && <p role="alert" className="apr-error">{ui(error)}</p>}
      <button type="button" className="apr-link" onClick={() => setDraft({ a: '80', b: '15', x: '10', y: '25' })}>{ui('Standart qiymatlar')}</button>
      <button type="submit" className="ap-btn ap-btn--pri">{ui('Saqlash')}</button>
    </form>
  </Sheet></AliposRoot>, document.body);
}
