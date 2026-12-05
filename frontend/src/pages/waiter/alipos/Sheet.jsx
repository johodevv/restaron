import React from 'react';
import { ChevronRight, ShoppingBag, X } from 'lucide-react';
import { useDialogFocus } from '../../../hooks/useDialogFocus';

/**
 * A window from the bottom of the screen (or in its middle with `center`). `dialogRef` is given when the hook
 * already owns the window's focus and Escape; otherwise the sheet takes care of them itself.
 */
export default function Sheet({ title, sub, onClose, closeLabel, center = false, dialogRef, children, ...rest }) {
  const ownRef = useDialogFocus(!dialogRef, onClose);
  return <div className={`ap-veil ${center ? 'ap-veil--center' : ''}`} onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section ref={dialogRef || ownRef} role="dialog" aria-modal="true" aria-label={title} className={center ? 'ap-dialog' : 'ap-sheet'} {...rest}>
      <div className="ap-sheet-head">
        <div className="ap-grow"><h2 className="ap-sheet-title">{title}</h2>{sub && <p className="ap-sub">{sub}</p>}</div>
        {closeLabel && <button type="button" className="ap-close" aria-label={closeLabel} onClick={onClose}><X size={20} aria-hidden="true" /></button>}
      </div>
      {children}
    </section>
  </div>;
}

/** One choice in a «⋯» window. */
export function Action({ icon: Icon, text, note, ...rest }) {
  return <button type="button" className="ap-act" {...rest}>
    <Icon size={19} aria-hidden="true" />
    <span className="ap-grow"><b>{text}</b>{note && <em>{note}</em>}</span>
    <ChevronRight size={16} aria-hidden="true" />
  </button>;
}

/** AliPos «С собой»: this dish is for taking away. */
export function TakeawaySwitch({ on, onToggle, label, ...rest }) {
  return <button type="button" className="ap-bag" aria-pressed={on} data-testid="ap-bag" onClick={onToggle} {...rest}>
    <ShoppingBag size={18} aria-hidden="true" /><span className="ap-grow">{label('Olib ketish')}</span><i aria-hidden="true" />
  </button>;
}
