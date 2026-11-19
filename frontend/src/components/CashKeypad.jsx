import { useUiLabel } from '../context/LanguageContext';
import React from 'react';
import { Delete } from 'lucide-react';
import { cashKeypadValue } from '../utils/cashKeypad';

export default function CashKeypad({ value, onChange, disabled }) {
  const ui = useUiLabel();
  return <div className="cash-keypad" role="group" aria-label={ui("Naqd summa klaviaturasi")}>
    {['1','2','3','4','5','6','7','8','9','00','0','backspace'].map(key => <button type="button" key={key} className={key === 'backspace' ? 'cash-backspace' : ''} disabled={disabled} aria-label={key === 'backspace' ? ui('Oxirgi raqamni o‘chirish') : ui("Naqd summa: {0}", key)} onClick={() => onChange(cashKeypadValue(value, key))}>{key === 'backspace' ? <Delete size={22} /> : key}</button>)}
  </div>;
}
