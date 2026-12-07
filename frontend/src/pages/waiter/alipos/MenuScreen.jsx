import React, { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight, CupSoda, Home, Image as ImageIcon, Search, ShoppingBag, UtensilsCrossed, X } from 'lucide-react';
import { useNavigationOverlay } from '../../../hooks/useNavigationOverlay';
import { DISH_NOTE_MAX } from '../../../utils/posMutationQueue';
import { menuQuantity } from '../../../utils/menuQuantities';
import { portionText } from '../../../utils/portionPrice';
import { IconButton, Pills, ReadyButton } from './AliposFrame';
import Sheet, { TakeawaySwitch } from './Sheet';
import QuantityPicker from './QuantityPicker';
import { dishNote, isDrink, isStopped, menuView, pickPortion } from './orderModel';
import { money } from './tableModel';

/** «Меню»: category tiles → dishes; a tap opens the dish window, «Готово» goes to the order. */
export default function MenuScreen({ pos, title, state, onState, photos, onTogglePhotos, onBack }) {
  const { activeGuest, activeOrder, categories, freshCount, getCategoryName, getDishName, guestCount, handleAddItem, label, mutationStatus, orderLoading, orderReadError, sendingToKitchen, selectionKey, setMobileTab, setTakeawayMode, takeawayMode, ui } = pos;
  const { filter, categoryId, searching, query } = state;
  const [dishId, setDishId] = useState(null);
  const view = menuView(categories, { filter, categoryId, query: searching ? query : '', nameOf: getDishName });
  const insideCategory = Boolean(view.category);
  useNavigationOverlay('ap-category', insideCategory, open => { if (!open) onState({ categoryId: null }); });
  useNavigationOverlay('ap-dish', dishId != null, open => { if (!open) setDishId(null); });
  const locked = Boolean(activeOrder?.precheck_locked);
  const unavailable = locked || orderLoading || Boolean(orderReadError) || Boolean(mutationStatus.error) || sendingToKitchen;
  const allItems = categories.flatMap(category => category.items || []);
  const dish = allItems.find(item => item.id === dishId);
  const hasOrder = Boolean(activeOrder?.items?.length) || (mutationStatus.scope === selectionKey && mutationStatus.firstItems?.length > 0);

  // A weighed dish goes straight in: its own price/weight window opens as soon as the line is saved.
  const tap = item => item.is_weighted ? handleAddItem(item) : setDishId(item.id);

  return <>
    <header className="ap-head">
      <IconButton label={label('Orqaga')} disabled={!hasOrder && mutationStatus.pending > 0} onClick={onBack}><ChevronLeft size={20} aria-hidden="true" /></IconButton>
      <div className="ap-grow"><h1 className="ap-title">{label('Menyu')}</h1><p className="ap-sub" data-testid="ap-menu-title">{guestCount > 1 ? `${ui('Mehmon {0}', activeGuest)} · ` : ''}{title}</p></div>
      <ReadyButton pos={pos} />
      <button type="button" className="ap-toggle" aria-pressed={takeawayMode} data-testid="ap-takeaway" onClick={() => setTakeawayMode(on => !on)}>
        <ShoppingBag size={16} aria-hidden="true" />{label('Olib ketish')}
      </button>
    </header>
    <Pills label={label('Menyu')} value={filter} onChange={value => onState({ filter: value, categoryId: null })} items={[
      { value: 'all', text: label('Butun menyu') },
      { value: 'featured', text: label('Sevimlilar') },
      { value: 'food', text: label('Taomlar') },
      { value: 'drinks', text: label('Ichimliklar') },
    ]} />
    <div className="ap-tools">
      <IconButton label={label('Kategoriyalarga qaytish')} disabled={!insideCategory} onClick={() => onState({ categoryId: null })}><ChevronLeft size={18} aria-hidden="true" /></IconButton>
      <IconButton label={label('Taom qidirish...')} aria-pressed={searching} onClick={() => onState({ searching: !searching, query: '' })}><Search size={18} aria-hidden="true" /></IconButton>
      <IconButton label={label('Menyu boshi')} onClick={() => onState({ filter: 'all', categoryId: null, searching: false, query: '' })}><Home size={18} aria-hidden="true" /></IconButton>
      <span className="ap-crumb">{label('Menyu')}{view.category ? ` / ${getCategoryName(view.category)}` : ''}</span>
      <IconButton label={label('Menyuda rasmlar')} aria-pressed={photos} onClick={onTogglePhotos}><ImageIcon size={18} aria-hidden="true" /></IconButton>
    </div>
    {searching && <div className="ap-search">
      <input type="search" autoFocus value={query} onChange={event => onState({ query: event.target.value })}
        placeholder={label('Taom qidirish...')} aria-label={label('Taom qidirish...')} />
      <IconButton label={label('Qidiruvni tozalash')} onClick={() => onState({ searching: false, query: '' })}><X size={18} aria-hidden="true" /></IconButton>
    </div>}
    <div className="ap-scroll" data-testid="ap-menu">
      {locked && <p className="ap-note ap-note--top">{label('Пречек chiqarilgan — hisob qulflangan')}</p>}
      <div className="ap-grid">
        {view.mode === 'categories' ? view.tiles.map(({ category, count, image }) =>
          <button key={category.id} type="button" className="ap-cat" data-category-id={category.id} onClick={() => onState({ categoryId: category.id })}>
            <Picture src={photos ? image : null} drink={(category.items || []).every(isDrink)} />
            <b>{getCategoryName(category)}</b><em>{label('{0} ta taom').replace('{0}', count)}</em>
          </button>)
          : view.dishes.map(item => {
            const count = menuQuantity(activeOrder?.items, item.id).fresh;
            const stop = isStopped(item);
            return <button key={item.id} type="button" className={`ap-dish ${stop ? 'ap-dish--stop' : ''}`} data-dish-id={item.id} disabled={stop || unavailable} onClick={() => tap(item)}>
              <Picture src={photos ? item.image_url : null} drink={isDrink(item)} />
              <b>{getDishName(item)}</b>
              <em>{money(item.price)}{item.is_weighted ? ` / ${item.unit || label('kg')}` : ''}</em>
              {stop && <span className="ap-tag ap-tag--stop">{label('Stop')}</span>}
              {count > 0 && <span className="ap-count" data-testid={`menu-count-${item.id}`}>{portionText(count)}</span>}
            </button>;
          })}
      </div>
      {!(view.mode === 'categories' ? view.tiles : view.dishes).length && <p className="ap-empty">{label('Taom topilmadi')}</p>}
    </div>
    {hasOrder && <div className="ap-foot">
      <button type="button" className="ap-btn ap-btn--pri ap-btn--split" data-testid="ap-done" onClick={() => setMobileTab('cart')}>
        <span>{label('Tayyor')}</span>
        <span>{freshCount > 0 && `${label('Yangi: {0}').replace('{0}', freshCount)} · `}{money(activeOrder?.total)}<ChevronRight size={16} aria-hidden="true" /></span>
      </button>
    </div>}
    {dish && <DishSheet key={dish.id} dish={dish} pos={pos} photos={photos} disabled={unavailable || isStopped(dish)} onClose={() => setDishId(null)} />}
  </>;
}

function Picture({ src, drink }) {
  const Icon = drink ? CupSoda : UtensilsCrossed;
  return <span className="ap-picture">{src ? <img src={src} alt="" loading="lazy" decoding="async" /> : <Icon size={28} aria-hidden="true" />}</span>;
}

function DishSheet({ dish, pos, photos, disabled, onClose }) {
  const { dishCommentsFor, getCategoryName, getDishName, handleAddItem, label, loadDishComments, takeawayMode } = pos;
  const [value, setValue] = useState({ field: 'quantity', input: '1' });
  // The menu's switch is the starting point; this dish alone can differ.
  const [takeaway, setTakeaway] = useState(takeawayMode);
  const [chosen, setChosen] = useState([]);
  // `null` until «Boshqa…» is opened.
  const [own, setOwn] = useState(null);
  // Read again, so a comment the admin has just added is offered.
  useEffect(() => { loadDishComments(); }, [loadDishComments]);
  const comments = dishCommentsFor(dish);
  const note = dishNote(comments, chosen, own || '');
  const tooLong = note.length > DISH_NOTE_MAX;
  const result = pickPortion(dish, dish.price, value.field, value.input);
  const ready = Boolean(result) && !tooLong && !disabled;
  const add = () => {
    if (!ready) return;
    onClose();
    handleAddItem(dish, result.quantity, takeaway, null, note);
  };
  return <Sheet title={getDishName(dish)} sub={`${money(dish.price)} ${label('so‘m')}`} onClose={onClose} closeLabel={label('Yopish')} data-testid="ap-dish-sheet">
    {photos && dish.image_url && <img className="ap-sheet-photo" src={dish.image_url} alt="" />}
    <QuantityPicker item={dish} price={dish.price} value={value} onChange={setValue} label={label} />
    <TakeawaySwitch label={label} on={takeaway} onToggle={() => setTakeaway(on => !on)} />
    <h3 className="ap-zone">{label('Taomga izoh (oshxona ko‘radi)')}</h3>
    <div className="ap-chips" role="group" aria-label={label('Taomga izoh (oshxona ko‘radi)')}>
      {/* Shown as the admin wrote them: this exact text goes to the kitchen. */}
      {comments.map(comment => <button key={comment.id} type="button" aria-pressed={chosen.includes(comment.id)} data-comment-id={comment.id}
        onClick={() => setChosen(list => list.includes(comment.id) ? list.filter(id => id !== comment.id) : [...list, comment.id])}>{comment.text}</button>)}
      <button type="button" aria-pressed={own != null} data-testid="ap-own-comment" onClick={() => setOwn(text => text == null ? '' : null)}>{label('Boshqa…')}</button>
    </div>
    {own != null && <textarea className="ap-textarea" rows={2} autoFocus maxLength={DISH_NOTE_MAX} value={own} onChange={event => setOwn(event.target.value)}
      aria-label={label('O‘z izohingiz')} placeholder={label('O‘z izohingiz')} />}
    {tooLong && <p className="ap-notice ap-bad" role="alert">{label('Izoh juda uzun')}</p>}
    {/* Stays in reach on a short phone, however many comments there are. */}
    <div className="ap-stick">
      <button type="button" className="ap-btn ap-btn--pri" data-testid="ap-add" data-dialog-autofocus disabled={!ready} onClick={add}>
        {label('Qo‘shish')}{result ? ` · ${portionText(result.quantity)} · ${money(result.amount)} ${label('so‘m')}` : ''}
      </button>
    </div>
  </Sheet>;
}
