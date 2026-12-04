
import React from 'react';
import { menuQuantity } from '../../../utils/menuQuantities';
import MenuCategories from '../../../components/MenuCategories';
import { Search, X, Image as ImageIcon, ShoppingCart, ShoppingBag } from 'lucide-react';

/** Menu: search, categories and dish tiles; a tap adds the dish to the bill. */
export default function MenuPanel({ pos }) {
  const { activeGuest, guestCount, ui, activeCategory, activeOrder, categories, compactMenu, displayedItems, freshCount, getLocalizedName, handleAddItem, label, menuCategoriesOpen, mobileTab, mutationStatus, orderLoading, orderReadError, searchItemQuery, selectCategory, sendingToKitchen, setMenuCategoriesOpen, setMobileTab, setSearchItemQuery, setTakeawayMode, takeawayMode, waiterMenuTools } = pos;
  return (
          <div
            className={`pos-menu-pane flex-1 flex flex-col bg-slate-950 overflow-hidden h-full min-h-0 ${
              mobileTab === 'menu' ? 'flex' : 'hidden lg:flex'
            }`}
          >
            {/* Top Categories Strip */}
            <div className="pos-menu-filters p-3 bg-slate-900/70 border-b border-slate-800 shrink-0">
              {/* O5: AliPos «С собой» — while on, every dish added is takeaway */}
              <button type="button" aria-pressed={takeawayMode} data-testid="menu-takeaway" onClick={() => setTakeawayMode(on => !on)}
                className={`mb-3 w-full min-h-[44px] px-3 rounded-2xl border-2 font-bold text-sm inline-flex items-center justify-center gap-2 ${takeawayMode
                  ? 'border-sky-400 bg-sky-500/20 text-sky-100' : 'border-slate-700 text-slate-300 hover:text-sky-300'}`}>
                <ShoppingBag className="w-4 h-4" />
                {label(takeawayMode ? 'Olib ketish: yoqilgan' : 'Olib ketish')}
              </button>
              {guestCount > 1 && <p data-testid="menu-guest" className="-mt-1 mb-3 text-center text-xs font-bold text-emerald-300">{ui('Yangi taomlar: Mehmon {0}', activeGuest)}</p>}
              {/* 5. Taom ro'yxatida tezkor qidiruv maydoni (nom bo'yicha filtr) */}
              {!compactMenu && <div className="mb-3 relative">
                <Search className="w-5 h-5 absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
                <input
                  type="text"
                  value={searchItemQuery}
                  onChange={(e) => setSearchItemQuery(e.target.value)}
                  placeholder={label('Taom qidirish...')}
                  aria-label={label('Taom qidirish...')}
                  className="w-full pl-11 pr-10 min-h-[44px] py-2.5 rounded-2xl bg-slate-900 border-2 border-slate-700/80 text-base lg:text-sm text-white placeholder-slate-400 focus:outline-none focus:border-emerald-500 font-medium"
                />
                {searchItemQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchItemQuery('')}
                    className="min-w-[40px] min-h-[40px] absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white flex items-center justify-center transition-colors"
                    title={label("Qidiruvni tozalash")}
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>}

              {!compactMenu && searchItemQuery.trim() && (
                <div className="mb-2 px-1 flex items-center justify-between text-xs sm:text-sm text-slate-400">
                  <span>{label("Qidiruv natijasi:")}{' '}
                    <strong className="text-emerald-400 font-bold">{displayedItems.length}{label("ta")}</strong>{label("taom")}</span>
                  <button
                    type="button"
                    onClick={() => setSearchItemQuery('')}
                    className="text-amber-400 hover:underline font-bold"
                  >{label("Filtrni tozalash")}</button>
                </div>
              )}

              {/* Category buttons list */}
              <MenuCategories categories={categories} selectedId={searchItemQuery.trim() ? null : activeCategory?.id}
                open={menuCategoriesOpen} onOpenChange={setMenuCategoriesOpen}
                getName={getLocalizedName} label={label} onSelect={selectCategory} />
            </div>

            {/* Dishes Grid — Katta rasmli, chiroyli va tushunarli menyu kartalari */}
            <div className="flex-1 overflow-y-auto p-3 sm:p-4">
              <div className="grid grid-cols-2 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-3 sm:gap-3.5">
                {displayedItems.map((item) => {
                  const quantity = menuQuantity(activeOrder?.items, item.id);
                  const isStop = item.is_stop_list || item.is_available === false;
                  const unavailable = isStop || orderLoading || Boolean(orderReadError) || Boolean(mutationStatus.error) || sendingToKitchen;
                  return (
                    <div
                      key={item.id}
                      role="button"
                      tabIndex={unavailable ? -1 : 0}
                      aria-label={getLocalizedName(item)}
                      aria-disabled={unavailable}
                      onClick={() => handleAddItem(item)}
                      onKeyDown={event => { if (event.target === event.currentTarget && !unavailable && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); handleAddItem(item); } }}
                      className={`group relative rounded-3xl bg-slate-900 border-2 border-slate-800 p-3 flex flex-col justify-between hover:border-emerald-500 hover:bg-slate-850 transition-all shadow-lg cursor-pointer select-none active:scale-95 ${
                        unavailable ? 'opacity-50' : ''
                      }`}
                    >
                      {/* Thumbnail: Kattaroq rasm */}
                      <div className="pos-product-image h-24 sm:h-32 xl:h-36 w-full rounded-2xl bg-slate-950 overflow-hidden relative mb-2.5 flex items-center justify-center border border-slate-800/80">
                        {item.image_url ? (
                          <img
                            src={item.image_url}
                            alt={getLocalizedName(item)}
                            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                            loading="lazy"
                            decoding="async"
                          />
                        ) : (
                          <div className="text-slate-600 flex flex-col items-center">
                            <ImageIcon className="w-8 h-8 mb-1 text-slate-500" />
                            <span className="text-sm font-bold">{label("Taom")}</span>
                          </div>
                        )}

                        {item.is_weighted && (
                          <span className="absolute top-2 left-2 px-2.5 py-1 rounded-lg bg-cyan-600/90 text-white font-black text-xs shadow">{label("⚖️ Tarozida")}</span>
                        )}

                        {isStop && (
                          <span className="absolute inset-x-2 bottom-2 text-center bg-red-600 text-white font-black text-xs py-1 rounded-xl shadow-lg">{label("Tugagan (Stop-list)")}</span>
                        )}
                      </div>

                      {/* Title: Tushunarli va aniq sarlavha */}
                      <h4 className="text-sm sm:text-base font-extrabold text-white group-hover:text-emerald-300 transition-colors line-clamp-2 leading-tight">
                        {getLocalizedName(item)}
                      </h4>

                      {/* Price Badge and Plus button: Kattaroq, aniq ko'rinuvchi narx */}
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                        <span className="px-2 py-1.5 rounded-xl bg-emerald-600 text-white font-bold text-xs sm:text-sm shadow-md font-mono break-words max-w-full">
                          {Math.round(item.price || 0).toLocaleString('uz-UZ')}{' '}{label("so'm")}</span>
                      </div>
                      {waiterMenuTools && quantity.fresh > 0 && <span data-testid={`menu-count-${item.id}`}
                        className="mt-2 self-start rounded-lg bg-emerald-700 px-2.5 py-1 text-sm font-bold text-white" aria-live="polite">
                        {label('Tanlandi')}: {quantity.fresh}
                      </span>}

                    </div>
                  );
                })}
              </div>
            </div>

            <button type="button" onClick={() => setMobileTab('cart')} className="lg:hidden shrink-0 min-h-[56px] px-4 py-2 bg-emerald-700 text-white flex items-center justify-between gap-3 font-bold border-t border-emerald-500">
              <span className="flex items-center gap-2 min-w-0"><ShoppingCart size={20} className="shrink-0" /><span className="min-w-0 text-left"><span className="block">{label(orderLoading ? 'Hisob yuklanmoqda...' : 'Buyurtmani ko‘rish')}</span>
                {waiterMenuTools && !orderLoading && <span className={`block text-xs font-medium ${freshCount ? 'text-amber-200' : 'text-emerald-100'}`}>{label('Tanlandi')}: {freshCount}</span>}
              </span></span>
              {!orderLoading && <span className="text-right font-mono">{(activeOrder?.total || 0).toLocaleString('uz-UZ')} <span className="text-xs">{label("so'm")}</span></span>}
            </button>
          </div>
  );
}
