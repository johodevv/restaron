import React, { useEffect, useState } from 'react';
import { useUiLabel } from '../context/LanguageContext';
import { AliposRoot } from '../pages/waiter/alipos/AliposFrame';
import Sheet from '../pages/waiter/alipos/Sheet';
import { STAFF_MODE_KEY, normalizeStaffMode } from '../pages/waiter/alipos/aliposMode';
import { connectDialogHost } from '../utils/appDialog';

// Draws the requests made through utils/appDialog.js (appConfirm / appPrompt / appAlert).

function currentMode() {
  try { return normalizeStaffMode(globalThis.localStorage?.getItem(STAFF_MODE_KEY)); } catch { return 'light'; }
}

const TITLES = { confirm: 'Tasdiqlang', prompt: 'Kiriting', alert: 'Xabar' };

/** Mounted once for the whole app; shows the requests one after another. */
export default function AppDialogHost() {
  const ui = useUiLabel();
  const [queue, setQueue] = useState([]);
  const [value, setValue] = useState('');
  useEffect(() => connectDialogHost((...entries) => setQueue(previous => [...previous, ...entries])), []);
  const current = queue[0];
  useEffect(() => { if (current?.kind === 'prompt') setValue(String(current.defaultValue ?? '')); }, [current]);
  if (!current) return null;
  const finish = result => { current.resolve(result); setQueue(previous => previous.slice(1)); };
  const cancel = () => finish(current.kind === 'confirm' ? false : current.kind === 'prompt' ? null : undefined);
  const accept = () => finish(current.kind === 'confirm' ? true : current.kind === 'prompt' ? value : undefined);
  const okClass = current.danger ? 'ap-btn--danger' : 'ap-btn--pri';
  return <AliposRoot mode={currentMode()} className="app-dialog-host">
    <Sheet center title={current.title || ui(TITLES[current.kind])} onClose={cancel} data-testid="app-dialog" data-kind={current.kind}>
      <p className="app-dialog-text">{current.message}</p>
      {current.kind === 'prompt' && <input autoFocus className="ap-textarea" value={value} inputMode={current.inputMode}
        aria-label={current.title || ui(TITLES.prompt)} data-testid="app-dialog-input" onChange={event => setValue(event.target.value)}
        onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); accept(); } }} />}
      <div className={current.kind === 'alert' ? 'app-dialog-one' : 'ap-two'}>
        {current.kind !== 'alert' && <button type="button" className="ap-btn ap-btn--soft" data-testid="app-dialog-cancel" onClick={cancel}>{ui('Bekor qilish')}</button>}
        <button type="button" className={`ap-btn ${okClass}`} data-testid="app-dialog-ok" autoFocus={current.kind !== 'prompt'} onClick={accept}>
          {current.okLabel || ui(current.kind === 'confirm' ? 'Ha' : 'OK')}
        </button>
      </div>
    </Sheet>
  </AliposRoot>;
}
