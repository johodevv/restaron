import React from 'react';
import { Minus, Plus } from 'lucide-react';
import { portionText } from '../../../utils/portionPrice';
import { pickPortion, stepPortion } from './orderModel';
import { money } from './tableModel';

const QUICK = ['0.5', '1', '2', '3', '5'];

/** «Количество / Сумма», − number +, quick portions and the price worked out below. */
export default function QuantityPicker({ item, price, value, onChange, max, disabled = false, label }) {
  const { field, input } = value;
  const result = pickPortion(item, price, field, input, max);
  const byAmount = field === 'amount';
  const setField = next => {
    if (next === field) return;
    onChange({ field: next, input: result ? (next === 'amount' ? String(result.amount) : portionText(result.quantity)) : '' });
  };
  return <>
    <div className="ap-seg">
      <button type="button" aria-pressed={!byAmount} disabled={disabled} onClick={() => setField('quantity')}>{label('Miqdor')}</button>
      <button type="button" aria-pressed={byAmount} disabled={disabled || !price} onClick={() => setField('amount')}>{label('Summa')}</button>
    </div>
    <div className="ap-stepper">
      {!byAmount && <button type="button" aria-label={label('Kamaytirish')} disabled={disabled} onClick={() => onChange({ field, input: stepPortion(input, -1, max) })}><Minus size={20} aria-hidden="true" /></button>}
      <input inputMode="decimal" data-dialog-autofocus={byAmount ? true : undefined} aria-label={label(byAmount ? 'Summa' : 'Miqdor')} disabled={disabled}
        value={input} onChange={event => onChange({ field, input: event.target.value })} />
      {!byAmount && <button type="button" aria-label={label('Ko‘paytirish')} disabled={disabled} onClick={() => onChange({ field, input: stepPortion(input, 1, max) })}><Plus size={20} aria-hidden="true" /></button>}
    </div>
    {!byAmount && <div className="ap-quick">
      {QUICK.map(quick => <button key={quick} type="button" disabled={disabled} aria-pressed={result?.quantity === Number(quick)}
        onClick={() => onChange({ field, input: quick })}>{quick.replace('.', ',')}</button>)}
    </div>}
    <p className={`ap-calc ${!result && input ? 'ap-bad' : ''}`} role="status">
      {result ? <>{money(price)} × {portionText(result.quantity)}{result.grams ? ` ${item.unit}` : ''} = <b>{money(result.amount)}</b></>
        : input ? label('Miqdor yoki summani tekshiring') : ' '}
    </p>
  </>;
}
