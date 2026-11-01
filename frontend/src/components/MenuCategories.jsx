import React, { useId } from 'react';
import { createPortal } from 'react-dom';
import { Check, ChevronDown, LayoutGrid, X } from 'lucide-react';
import { useDialogFocus } from '../hooks/useDialogFocus';

export default function MenuCategories({ categories, selectedId, onSelect, getName, label, open, onOpenChange, menuQuantities, onMenuQuantitiesChange, preferencesDisabled }) {
  const titleId = useId();
  const selected = categories.find(category => category.id === selectedId);
  const dialogRef = useDialogFocus(open, () => onOpenChange(false));

  const choose = category => {
    onSelect(category.id);
    onOpenChange(false);
  };

  if (!categories.length) return null;

  return <>
    <div className="pos-menu-categories" role="group" aria-label={label('Kategoriyalar')}>
      {categories.map(category => <button key={category.id} type="button"
        aria-pressed={category.id === selectedId} className="pos-menu-category"
        onClick={() => choose(category)}>
        <span className="pos-menu-category-name">{getName(category)}</span>
        <span className="pos-menu-category-count">{(category.items || []).length}</span>
      </button>)}
    </div>
    <button type="button" className="pos-category-picker-trigger" aria-label={label('Kategoriya tanlash')}
      aria-haspopup="dialog" aria-expanded={open} onClick={() => onOpenChange(true)}>
      <LayoutGrid size={20} aria-hidden="true" />
      <span className="pos-category-picker-name">{selected ? getName(selected) : label('Kategoriyalar')}</span>
      {selected && <span className="pos-menu-category-count">{(selected.items || []).length}</span>}
      <ChevronDown size={20} aria-hidden="true" />
    </button>
    {open && createPortal(<div className="pos-category-backdrop" onClick={event => {
      if (event.target === event.currentTarget) onOpenChange(false);
    }}>
      <section ref={dialogRef} className="pos-category-sheet" role="dialog" aria-modal="true" aria-labelledby={titleId}>
        <div className="pos-category-sheet-header">
          <h2 id={titleId}>{label('Kategoriyalar')}</h2>
          <button type="button" aria-label={label('Yopish')} onClick={() => onOpenChange(false)}><X size={24} /></button>
        </div>
        <div className="pos-category-sheet-grid">
          {categories.map(category => <button key={category.id} type="button" className="pos-category-option"
            aria-pressed={category.id === selectedId} onClick={() => choose(category)}>
            <span>{getName(category)}</span>
            <span className="pos-category-option-meta">
              {category.id === selectedId && <Check size={18} aria-hidden="true" />}
              <span>{(category.items || []).length}</span>
            </span>
          </button>)}
        </div>
        {onMenuQuantitiesChange && <div className="pos-category-preferences">
          <label><input type="checkbox" checked={menuQuantities} disabled={preferencesDisabled}
            onChange={event => onMenuQuantitiesChange(event.target.checked)} />{label('Menyuda + / − tugmalari')}</label>
          <p>{label('Tez tanlov uchun taomdagi yulduzni bosing. Ko‘pi bilan 8 ta.')}</p>
        </div>}
      </section>
    </div>, document.body)}
  </>;
}
