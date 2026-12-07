import React from 'react';
import { ChevronLeft, CupSoda, Home, Image as ImageIcon, Search, ShoppingBag, Star, UtensilsCrossed, X } from 'lucide-react';
import { menuQuantity } from '../../../utils/menuQuantities';
import { portionText } from '../../../utils/portionPrice';
import { isDrink, isStopped, menuView } from '../alipos/orderModel';
import { money } from '../alipos/tableModel';
import { categoryTone } from './tillOrderModel';

export const TILL_MENU_START = { categoryId: null, featured: false, searching: false, query: '' };

/** Can a dish be added now? A tap adds one; the amount is changed on the order's line. */
const closed = pos => Boolean(pos.activeOrder?.precheck_locked) || pos.orderLoading || Boolean(pos.orderReadError) || Boolean(pos.mutationStatus.error) || pos.sendingToKitchen;

/** The middle of the till order screen: category tiles → dishes. */
export default function TillMenu({ pos, state, onState, photos, onTogglePhotos }) {
  const { activeGuest, activeOrder, categories, getCategoryName, getDishName, guestCount, label, setTakeawayMode, takeawayMode, ui } = pos;
  const { categoryId, featured, searching, query } = state;
  const view = menuView(categories, { filter: featured ? 'featured' : 'all', categoryId, query: searching ? query : '', nameOf: getDishName });
  const shown = view.mode === 'categories' ? view.tiles : view.dishes;
  const home = () => onState(TILL_MENU_START);

  return <section className="till-menu" aria-label={label('Menyu')}>
    <div className="till-mhead">
      <button type="button" className="ap-ib" aria-label={label('Kategoriyalarga qaytish')} disabled={!view.category && !featured && !searching} onClick={home}><ChevronLeft size={19} aria-hidden="true" /></button>
      <button type="button" className="ap-ib" aria-label={label('Taom qidirish...')} aria-pressed={searching} onClick={() => onState({ searching: !searching, query: '' })}><Search size={18} aria-hidden="true" /></button>
      <button type="button" className="ap-ib" aria-label={label('Menyu boshi')} onClick={home}><Home size={18} aria-hidden="true" /></button>
      {searching
        ? <label className="till-search till-grow"><input type="search" autoFocus value={query} onChange={event => onState({ query: event.target.value })}
          placeholder={label('Taom qidirish...')} aria-label={label('Taom qidirish...')} />
          {query && <button type="button" aria-label={label('Qidiruvni tozalash')} onClick={() => onState({ query: '' })}><X size={16} aria-hidden="true" /></button>}</label>
        : <span className="ap-crumb">{label('Menyu')}{view.category ? ` / ${getCategoryName(view.category)}` : featured ? ` / ${label('Sevimlilar')}` : ''}{guestCount > 1 ? ` · ${ui('Mehmon {0}', activeGuest)}` : ''}</span>}
      {takeawayMode && <button type="button" className="ap-toggle" aria-pressed="true" data-testid="till-takeaway-mode" onClick={() => setTakeawayMode(false)}>
        <ShoppingBag size={15} aria-hidden="true" />{label('Olib ketish')}<X size={14} aria-hidden="true" />
      </button>}
      {/* «Избранное» is a column on a wide screen; on a narrow one it is this button. */}
      <button type="button" className="ap-ib till-narrow-only" aria-label={label('Sevimlilar')} aria-pressed={featured} onClick={() => onState({ ...TILL_MENU_START, featured: !featured })}><Star size={18} aria-hidden="true" /></button>
      <button type="button" className="ap-ib" aria-label={label('Menyuda rasmlar')} aria-pressed={photos} onClick={onTogglePhotos}><ImageIcon size={18} aria-hidden="true" /></button>
    </div>

    <div className="ap-scroll" data-testid="till-menu">
      {activeOrder?.precheck_locked && <p className="ap-note ap-note--top">{label('Пречек chiqarilgan — hisob qulflangan')}</p>}
      <div className="till-mgrid">
        {view.mode === 'categories' ? view.tiles.map(({ category, count, image }, index) =>
          <button key={category.id} type="button" className={`till-cat till-cat--${categoryTone(index)}`} data-category-id={category.id} onClick={() => onState({ categoryId: category.id })}>
            {photos && image && <img src={image} alt="" loading="lazy" decoding="async" />}
            <b>{getCategoryName(category)}</b><em>{label('{0} ta taom').replace('{0}', count)}</em>
          </button>)
          : view.dishes.map(item => <Dish key={item.id} item={item} pos={pos} photos={photos} />)}
      </div>
      {!shown.length && <p className="ap-empty">{label(featured && !query ? 'Admin «Tavsiya etiladi» deb belgilagan taomlar shu yerda turadi.' : 'Taom topilmadi')}</p>}
    </div>
  </section>;
}

function Dish({ item, pos, photos }) {
  const { activeOrder, getCategoryName, getDishName, handleAddItem, label } = pos;
  const count = menuQuantity(activeOrder?.items, item.id).fresh;
  const stop = isStopped(item);
  const Icon = isDrink(item) ? CupSoda : UtensilsCrossed;
  return <button type="button" className={`ap-dish ${stop ? 'ap-dish--stop' : ''}`} data-dish-id={item.id} disabled={stop || closed(pos)} onClick={() => handleAddItem(item)}>
    {photos && <span className="ap-picture">{item.image_url ? <img src={item.image_url} alt="" loading="lazy" decoding="async" /> : <Icon size={28} aria-hidden="true" />}</span>}
    <b>{getDishName(item)}</b>
    <em>{money(item.price)}{item.is_weighted ? ` / ${item.unit || label('kg')}` : ''}</em>
    {stop && <span className="ap-tag ap-tag--stop">{label('Stop')}</span>}
    {count > 0 && <span className="ap-count" data-testid={`menu-count-${item.id}`}>{portionText(count)}</span>}
  </button>;
}

/** «Избранное»: the dishes the admin marked, one tap away. */
export function TillFavorites({ pos }) {
  const { favoriteItems, getCategoryName, getDishName, handleAddItem, label } = pos;
  return <aside className="till-fav" aria-label={label('Sevimlilar')} data-testid="till-favorites">
    <h2>{label('Sevimlilar')}</h2>
    <div className="till-favlist">
      {favoriteItems.map(item => <button key={item.id} type="button" data-dish-id={item.id} disabled={isStopped(item) || closed(pos)} onClick={() => handleAddItem(item)}>
        <b>{getDishName(item)}</b><em>{money(item.price)}{item.is_weighted ? ` / ${item.unit || label('kg')}` : ''}</em>
      </button>)}
      {!favoriteItems.length && <p className="ap-note">{label('Admin «Tavsiya etiladi» deb belgilagan taomlar shu yerda turadi.')}</p>}
    </div>
  </aside>;
}
