import { roundPortion } from '../../../utils/portionPrice';
import React from 'react';
import { canDeleteOrderItem, canDecreaseOrderItem, kitchenSentQuantity } from '../../../utils/kitchenPermissions';
import { counterOrderLabels } from '../../../utils/counterOrders';
import { tableDisplayName } from '../../../utils/tableDirectory';
import { ShoppingBag, Trash2, Send, CreditCard, MessageSquare, Receipt, User, ArrowRightLeft, ArrowLeft, Lock, Plus } from 'lucide-react';

/** The open bill: lines, quantities, totals, «Buyurtmani tasdiqlash» (kitchen) and payment. */
export default function OrderPanel({ pos }) {
  const { moveOrderToTable, newOrderMode, selectTableOrder, splitGuestToNewOrder, startNewTableOrder, tableOrders, tables, activeGuest, addGuest, guestCount, guestTab, moveItemGuest, pickGuest, cancelPrecheck, cancellingPrecheck, toggleItemTakeaway, activeOrder, allItems, canCheckout, changeOrderType, customerName, draftDeliveryFee, editQuantity, feeEditor, feeError, feeMode, feeValue, freshCount, getLocalizedName, handleDeleteItem, handlePrintBill, handleQtyChange, handleSendToKitchen, helping, insideAdminOrder, isPriced, isPrivileged, kitchenEditNotice, kitchenNote, kitchenSendSuccess, label, modeSwitchBusy, mutationStatus, openAccountFee, openCheckout, openPortion, openTransfer, openWeightEditor, orderListBackLabel, orderLoading, orderType, printingBill, saveAccountFee, savingFee, selectAdminOrderMode, selectedTable, selectionKey, sendingToKitchen, setBrowsingTables, setCustomerDetailsOpen, setFeeEditor, setFeeMode, setFeeValue, setKitchenNoteModalOpen, setShowOrderPicker, setShowTableBrowser, showModeSwitch, ui, useAdminOrderModes, user } = pos;
  return (
            <div
              data-testid="pos-order-pane"
              className="pos-order-pane w-full lg:w-[35%] lg:min-w-[360px] lg:max-w-[560px] bg-slate-900/95 border-r border-slate-800 flex flex-col shrink-0 h-full pos-order-container overflow-hidden min-h-0"
            >
            <div data-testid="pos-order-toolbar" className="flex items-center gap-1 px-2 py-1.5 shrink-0 border-b border-slate-700 bg-slate-950">
              {insideAdminOrder && <button type="button" aria-label={orderListBackLabel} title={orderListBackLabel} disabled={modeSwitchBusy} onClick={() => selectAdminOrderMode(orderType)} className="hidden lg:flex min-w-[44px] min-h-[44px] rounded-lg bg-slate-800 items-center justify-center disabled:opacity-50"><ArrowLeft size={20} /></button>}
              {!isPrivileged && <button type="button" aria-label={label('Stollarga qaytish')} disabled={mutationStatus.pending > 0} onClick={() => setBrowsingTables(true)} className="hidden lg:flex min-w-[44px] min-h-[44px] items-center justify-center rounded-lg bg-slate-800 disabled:opacity-40"><ArrowLeft size={20} /></button>}
              {!useAdminOrderModes && showModeSwitch && canCheckout && <select aria-label={label('Buyurtma turi')} value={orderType} onChange={event => changeOrderType(event.target.value)} className="w-[100px] min-h-[44px] rounded-lg bg-slate-900 border border-slate-700 px-1 text-xs font-bold shrink-0">
                <option value="table">{label('Stolda')}</option><option value="takeaway" lang="ru">{counterOrderLabels.takeaway}</option><option value="delivery" lang="ru">{counterOrderLabels.delivery}</option>
              </select>}
              <button data-testid="pos-select-order" aria-label={label(orderType === 'table' ? 'Stol tanlash' : 'Buyurtma tanlash')} aria-haspopup={orderType === 'table' || !useAdminOrderModes ? 'dialog' : undefined} onClick={() => orderType === 'table' ? setShowTableBrowser(true) : useAdminOrderModes ? selectAdminOrderMode(orderType) : setShowOrderPicker(true)} className="flex-1 min-w-0 min-h-[44px] px-2 text-left rounded-lg hover:bg-slate-800">
                <strong className="block truncate text-base">{orderType === 'table' ? tableDisplayName(selectedTable, label) : activeOrder?.order_number || label('+ Yangi zakaz')} <span className="text-slate-400">⌄</span></strong>
                <span className="block text-[11px] text-slate-400 truncate">{orderType === 'table' ? label(selectedTable?.is_occupied || selectedTable?.status === 'occupied' ? 'Band' : "Bo'sh") : customerName || label('Buyurtmalar ro‘yxati')}</span>
              </button>
              {orderType !== 'table' && <button aria-label={label('Mijoz ma’lumotlari')} title={label('Mijoz ma’lumotlari')} onClick={() => setCustomerDetailsOpen(true)} className="w-10 min-h-[44px] shrink-0 flex items-center justify-center rounded-lg text-cyan-300 hover:bg-slate-800"><User size={19} /></button>}
              {orderType === 'table' && activeOrder && selectedTable && !helping && <button disabled={sendingToKitchen || mutationStatus.pending > 0} aria-label={label('Ko‘chirish / hisoblarni qo‘shish')} title={label('Ko‘chirish / hisoblarni qo‘shish')} onClick={openTransfer} className="w-10 min-h-[44px] shrink-0 flex items-center justify-center text-amber-300 hover:bg-slate-800 rounded-lg disabled:opacity-30"><ArrowRightLeft size={19} /></button>}
              {!helping && <button aria-label={label('💬 Izoh')} title={label('💬 Izoh')} onClick={() => setKitchenNoteModalOpen(true)} className="w-10 min-h-[44px] shrink-0 flex items-center justify-center rounded-lg text-slate-300 hover:bg-slate-800"><MessageSquare size={19} />{kitchenNote && <span className="text-emerald-400">•</span>}</button>}
              {canCheckout && <button aria-label={label('🧾 Chek')} title={label('🧾 Chek')} disabled={!activeOrder || printingBill} onClick={handlePrintBill} className="w-10 min-h-[44px] shrink-0 flex items-center justify-center rounded-lg text-slate-300 hover:bg-slate-800 disabled:opacity-30"><Receipt size={19} /></button>}
            </div>

            {helping && <p role="status" data-testid="helper-table-note" className="border-b border-slate-800 bg-slate-900 px-4 py-2 text-xs font-semibold text-cyan-200">{label('Bu stol boshqa ofitsiantniki. Taom qo‘shish, kamaytirish va o‘chirish mumkin; oshxonaga siz qo‘shgan taomlar ketadi.')}</p>}
            {activeOrder?.precheck_at && (
              <div role="status" data-testid="precheck-banner" className={`flex items-center gap-2 border-b px-4 py-2 text-sm font-bold ${activeOrder.precheck_locked ? 'border-orange-500/50 bg-orange-950/70 text-orange-200' : 'border-slate-800 bg-slate-900 text-orange-300'}`}>
                <Lock size={16} className="shrink-0" />
                <span className="flex-1">{label(activeOrder.precheck_locked ? 'Пречек chiqarilgan — hisob qulflangan' : 'Пречек chiqarilgan')}</span>
                {activeOrder.precheck_locked && isPrivileged && (
                  <button type="button" onClick={cancelPrecheck} disabled={cancellingPrecheck} className="min-h-[40px] shrink-0 rounded-lg bg-orange-600 px-3 text-xs font-black text-white hover:bg-orange-500 disabled:opacity-50">
                    {label('Пречекни bekor qilish')}
                  </button>
                )}
              </div>
            )}
            {/* Active Items Table: flex-1 to'liq balandlik, hech qanday tor max-h cheklovisiz */}
            {activeOrder?.integrity_warning && (
              <p role="alert" className="border-y border-red-500/40 bg-red-950/70 px-4 py-3 text-sm font-bold text-red-200">
                {activeOrder.integrity_warning}
              </p>
            )}
            {/* O8: AliPos «1 заказ ▾» and «Новый заказ на стол» */}
            {orderType === 'table' && selectedTable && (activeOrder || newOrderMode || tableOrders.length > 0) && (
              <div data-testid="table-orders" className="flex items-center gap-2 border-b border-slate-800 bg-slate-950 px-3 py-2">
                {(tableOrders.length > 1 || newOrderMode) ? (
                  <select aria-label={label('Stoldagi buyurtmalar')} data-testid="order-picker"
                    value={newOrderMode ? 'new' : String(activeOrder?.id ?? '')}
                    disabled={mutationStatus.pending > 0 || sendingToKitchen}
                    onChange={event => event.target.value !== 'new' && selectTableOrder(Number(event.target.value))}
                    className="min-h-[40px] flex-1 min-w-0 rounded-lg border border-slate-700 bg-slate-800 px-2 text-sm font-bold text-white">
                    {tableOrders.map(order => (
                      <option key={order.id} value={order.id}>
                        {order.order_number} · {Number(order.total || 0).toLocaleString('ru-RU')}{order.precheck_locked ? ' 🔒' : ''}
                      </option>
                    ))}
                    {newOrderMode && <option value="new">{label('Yangi buyurtma')}</option>}
                  </select>
                ) : (
                  <span className="flex-1 truncate text-xs font-bold text-slate-400">{activeOrder?.order_number}</span>
                )}
                {activeOrder && !newOrderMode && (
                  <button type="button" onClick={startNewTableOrder} data-testid="order-new"
                    disabled={mutationStatus.pending > 0 || sendingToKitchen}
                    className="min-h-[40px] shrink-0 rounded-lg border border-slate-700 bg-slate-800 px-3 text-xs font-bold text-slate-200 inline-flex items-center gap-1 disabled:opacity-40">
                    <Plus size={14} />{label('Yangi buyurtma')}
                  </button>
                )}
              </div>
            )}
            {/* O7: AliPos «Все / Гость N / С собой / +» — tabs filter the list; new dishes go to the chosen guest */}
            {(() => {
              const items = activeOrder?.items || [];
              const sumOf = list => list.reduce((total, line) => total + (Number(line.total_price) || 0), 0);
              const tabs = [['all', label('Hammasi'), null],
                ...Array.from({ length: guestCount }, (_, index) => [index + 1, ui('Mehmon {0}', index + 1),
                  sumOf(items.filter(line => (line.guest_number || 1) === index + 1))]),
                ['takeaway', label('Olib ketish'), sumOf(items.filter(line => line.is_takeaway))]];
              return (
                <nav aria-label={label('Mehmonlar')} data-testid="guest-tabs" className="flex gap-1.5 overflow-x-auto border-b border-slate-800 bg-slate-950 px-3 py-2">
                  {tabs.map(([tab, text, sum]) => (
                    <button key={tab} type="button" aria-pressed={guestTab === tab} onClick={() => pickGuest(tab)}
                      className={`min-h-[40px] shrink-0 rounded-lg border px-3 text-xs font-bold whitespace-nowrap ${guestTab === tab
                        ? 'border-emerald-400 bg-emerald-700 text-white'
                        : tab === activeGuest ? 'border-emerald-500 text-emerald-200' : 'border-slate-700 bg-slate-800 text-slate-300'}`}>
                      {text}{sum ? ` · ${sum.toLocaleString('ru-RU')}` : ''}
                    </button>
                  ))}
                  <button type="button" onClick={addGuest} aria-label={label('Mehmon qo‘shish')} title={label('Mehmon qo‘shish')} data-testid="guest-add"
                    disabled={guestCount >= 50 || sendingToKitchen || mutationStatus.pending > 0}
                    className="min-h-[40px] min-w-[40px] shrink-0 rounded-lg border border-slate-700 bg-slate-800 text-slate-200 flex items-center justify-center disabled:opacity-40">
                    <Plus size={16} />
                  </button>
                </nav>
              );
            })()}
            {/* O8: «Разделить заказ по гостям» (admin / cashier), «Перенести гостя / заказ на другой стол» */}
            {orderType === 'table' && activeOrder?.items?.length > 0 && !activeOrder.precheck_locked && (() => {
              const guest = typeof guestTab === 'number' ? guestTab : null;
              const guestHasDishes = guest && activeOrder.items.some(line => (line.guest_number || 1) === guest);
              const otherGuests = activeOrder.items.some(line => (line.guest_number || 1) !== guest);
              const targets = (tables || []).filter(table => table.id !== selectedTable?.id && table.is_active !== false
                && !['maintenance', 'reserved'].includes(table.status));
              if (guest && !guestHasDishes) return null;
              return (
                <div data-testid="order-move-tools" className="flex flex-wrap items-center gap-2 border-b border-slate-800 bg-slate-900/60 px-3 py-2">
                  {guest && isPrivileged && otherGuests && (
                    <button type="button" onClick={() => splitGuestToNewOrder(guest)} data-testid="guest-split"
                      disabled={mutationStatus.pending > 0 || sendingToKitchen}
                      className="min-h-[36px] rounded-lg border border-emerald-700 px-3 text-xs font-bold text-emerald-200 disabled:opacity-40">
                      {ui('Mehmon {0} — alohida hisob', guest)}
                    </button>
                  )}
                  {(!guest || otherGuests) && (
                    <select aria-label={label(guest ? 'Mehmonni boshqa stolga' : 'Buyurtmani boshqa stolga')} data-testid="order-move-table" value=""
                      disabled={mutationStatus.pending > 0 || sendingToKitchen}
                      onChange={event => event.target.value && moveOrderToTable(Number(event.target.value), guest)}
                      className="min-h-[36px] flex-1 min-w-[10rem] rounded-lg border border-slate-700 bg-slate-800 px-2 text-xs font-bold text-slate-200">
                      <option value="">{guest ? ui('Mehmon {0} → boshqa stol', guest) : label('Buyurtmani boshqa stolga')}</option>
                      {targets.map(table => <option key={table.id} value={table.id}>{tableDisplayName(table, label)}</option>)}
                    </select>
                  )}
                </div>
              );
            })()}
            <div role="region" aria-label={label('Buyurtma taomlari')} data-testid="pos-order-items" className="flex-1 overflow-y-auto custom-scrollbar overflow-x-hidden min-h-0 overscroll-contain">
              <div className="pos-line-grid pos-line-header sticky top-0 z-[1] text-xs sm:text-sm font-bold text-slate-300 bg-slate-950 px-3 sm:px-4 py-2 border-b border-slate-800 uppercase tracking-wider">
                <span>{label("Taom nomi")}</span>
                <span className="text-center">{label("Soni")}</span>
                <span className="text-right">{label("Jami")}</span>
                <span></span>
              </div>

              {orderLoading ? (
                <div className="p-12 text-center text-sm font-bold text-slate-400">{label("Yuklanmoqda...")}</div>
              ) : !activeOrder && mutationStatus.scope === selectionKey && mutationStatus.firstItems?.length ? (
                <div aria-live="polite" className="divide-y divide-slate-800/60">
                  {mutationStatus.firstItems.map((intent, index) => (
                    <div key={index} className="pos-line-grid items-center px-3 py-2">
                      <span className="font-bold">{getLocalizedName(intent.menu)}</span>
                      <span className="text-center">{intent.quantity}</span>
                      <span className="text-xs text-slate-400">{label(mutationStatus.error ? 'Xatolik' : 'Saqlanmoqda...')}</span>
                    </div>
                  ))}
                </div>
              ) : !activeOrder || !activeOrder.items || activeOrder.items.length === 0 ? (
                <div className="p-12 text-center text-slate-400 space-y-1">
                  <p className="font-extrabold text-white text-base">{label("Ushbu stolda hali zakaz yo'q")}</p>
                  <p className="text-xs text-slate-400">{label("Menyudan taom tanlang")}</p>
                </div>
              ) : (
                <div className="divide-y divide-slate-800/60">
                  {activeOrder.items
                    .filter(it => guestTab === 'all' || (guestTab === 'takeaway' ? it.is_takeaway : (it.guest_number || 1) === guestTab))
                    .sort((a, b) => guestCount > 1 ? (a.guest_number || 1) - (b.guest_number || 1) : 0)
                    .map((it) => (
                    <div
                      key={it.id}
                      className="pos-line-grid items-center px-3 py-2 hover:bg-slate-800/50 transition-colors"
                    >
                      {/* Name & time */}
                      <div className="pos-line-name min-w-0">
                        <p className="font-extrabold text-white text-sm sm:text-base leading-tight line-clamp-2">
                          {getLocalizedName(allItems.find(item => item.id === it.menu_item_id) || {name: it.menu_item_name}) || ui('Taom')}
                        </p>
                      </div>
                      <div className="pos-line-details min-w-0">
                        <p className="text-xs font-mono text-slate-400 mt-1">{label('Narxi')}: {it.unit_price.toLocaleString('uz-UZ')}</p>

                        <div className="flex items-center gap-1.5 flex-wrap mt-0.5 text-xs font-semibold text-slate-400 font-mono leading-none">
                          {/* Tortiladigan taom (baliq, go'sht): SUMMASI */}
                          {it.is_weighted && (
                            <button
                              onClick={() => openWeightEditor(it)}
                              title={label("Summasini kiritish")}
                              className={`px-2 py-0.5 rounded text-xs font-black transition-all active:scale-95 inline-block ${isPriced(it)
                                  ? 'bg-cyan-500/25 text-cyan-300 border border-cyan-500/50'
                                  : 'bg-red-600 text-white border border-red-400 animate-pulse'
                                }`}
                            >
                              {isPriced(it)
                                ? `💰 ${Number(it.total_price || 0).toLocaleString('uz-UZ', { maximumFractionDigits: 2 })}` +
                                (it.weight ? `·${it.weight}${it.unit || 'kg'}` : '')
                                : label("💰 Narx yo'q")}
                            </button>
                          )}

                          {/* O'lchanadigan taom hajmi */}
                          {!it.is_weighted && (
                            <button
                              disabled={mutationStatus.pending > 0 || sendingToKitchen || String(it.id).startsWith('pending:')}
                              onClick={() => openPortion(it)}
                              title={label('Miqdor')}
                              className="px-2 py-1 rounded text-xs font-bold border border-slate-600 text-slate-300 hover:text-amber-300"
                            >
                              {label('Miqdor')}
                            </button>
                          )}

                          {/* O5: «С собой» — tap to switch until the kitchen has the dish */}
                          {(it.is_takeaway || kitchenSentQuantity(it) === 0) && (
                            <button type="button" aria-pressed={!!it.is_takeaway} data-testid="line-takeaway"
                              disabled={!!kitchenSentQuantity(it) || mutationStatus.pending > 0 || sendingToKitchen || String(it.id).startsWith('pending:')}
                              onClick={() => toggleItemTakeaway(it)}
                              title={label('Olib ketish')}
                              className={`px-2 py-1 rounded text-xs font-bold border inline-flex items-center gap-1 ${it.is_takeaway
                                ? 'border-sky-400 bg-sky-500/20 text-sky-200' : 'border-slate-600 text-slate-400 hover:text-sky-300'}`}>
                              <ShoppingBag className="w-3 h-3" />{label('Olib ketish')}
                            </button>
                          )}

                          {/* O7: guest of the line; admin / cashier move it («Разделение блюд») */}
                          {guestCount > 1 && (isPrivileged && !String(it.id).startsWith('pending:') ? (
                            <select aria-label={label('Mehmon')} data-testid="line-guest" value={it.guest_number || 1}
                              disabled={mutationStatus.pending > 0 || sendingToKitchen}
                              onChange={event => moveItemGuest(it, Number(event.target.value))}
                              className="px-1.5 py-1 rounded text-xs font-bold border border-emerald-700 bg-slate-900 text-emerald-200">
                              {Array.from({ length: guestCount }, (_, index) => (
                                <option key={index} value={index + 1}>{ui('Mehmon {0}', index + 1)}</option>
                              ))}
                            </select>
                          ) : (
                            <span data-testid="line-guest" className="px-2 py-1 rounded text-xs font-bold border border-emerald-800 text-emerald-300">
                              {ui('Mehmon {0}', it.guest_number || 1)}
                            </span>
                          ))}

                          <span className="pos-item-time">{[it.item_time, it.added_by_name].filter(Boolean).join(' · ')}</span>
                          <span className="pos-item-time">•</span>
                          {(() => {
                            const sent = Math.min(it.sent_quantity || 0, it.quantity);
                            const fresh = roundPortion(Math.max(it.quantity - sent, 0));
                            if (sent > 0 && fresh > 0) {
                              return (
                                <>
                                  <span className="text-amber-400 font-bold">{sent}♨️</span>
                                  <span>·</span>
                                  <span className="text-emerald-400 font-bold">{fresh}✦</span>
                                </>
                              );
                            }
                            return (
                              <span className={sent > 0 ? 'text-amber-400 font-bold' : 'text-emerald-400'}>
                                {label(sent > 0 ? 'Oshxonada♨️' : 'Yangi✦')}
                              </span>
                            );
                          })()}
                          {kitchenSentQuantity(it) > 0 && !canDeleteOrderItem(user, it) && <span className="text-[10px] text-slate-400">{label('O‘chirish: ofitsiant yoki admin')}</span>}
                        </div>
                      </div>

                      {/* Quantity Controls [- 1 +] */}
                      <div className="pos-line-qty flex items-center justify-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleQtyChange(it, -Math.min(1, it.quantity))}
                          disabled={!canDecreaseOrderItem(user, it)}
                          className="min-w-[44px] min-h-[44px] rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white flex items-center justify-center font-black text-base active:scale-90 shadow-sm disabled:opacity-30 disabled:cursor-not-allowed"
                          title={canDecreaseOrderItem(user, it) ? label('Kamaytirish') : label('Oshxonaga yuborilgan: ofitsiant yoki admin kamaytiradi')}
                        >
                          -
                        </button>
                        <button type="button" className="min-h-[44px] min-w-7 text-center font-mono font-black underline decoration-dotted"
                          disabled={mutationStatus.pending > 0 || sendingToKitchen}
                          aria-label={label('Miqdor')} onClick={() => editQuantity(it)}>
                          {it.quantity}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleQtyChange(it, 1)}
                          className="min-w-[44px] min-h-[44px] rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white flex items-center justify-center font-black text-base active:scale-90 shadow-sm"
                          title={label("Ko'paytirish")}
                        >
                          +
                        </button>
                      </div>

                      {/* Line Total */}
                      <div className="pos-line-total text-right font-black text-emerald-400 text-sm sm:text-base font-mono">
                        {it.total_price.toLocaleString('uz-UZ')}
                      </div>

                      {/* Delete (Trash) button */}
                      <div className="pos-line-delete flex justify-end">
                        <button
                          type="button"
                          onClick={() => handleDeleteItem(it.id)}
                          disabled={mutationStatus.pending > 0 || !canDeleteOrderItem(user, it)}
                          className="min-w-[40px] min-h-[44px] rounded-xl text-slate-500 hover:text-red-400 hover:bg-red-500/10 active:scale-90 transition-all flex items-center justify-center disabled:opacity-30 disabled:cursor-not-allowed"
                          title={canDeleteOrderItem(user, it) ? label("Taomni o'chirish") : label('Oshxonaga yuborilgan: ofitsiant yoki admin o‘chiradi')}
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div data-testid="pos-order-footer" className={`${canCheckout ? 'pos-payment-footer ' : ''}px-3 py-2 bg-slate-950 border-t border-slate-700 shrink-0 space-y-2 max-h-[60dvh] overflow-y-auto overscroll-contain`}>
              {kitchenEditNotice?.scope === selectionKey ? (
                <p role="status" className="text-xs text-amber-300">{label(kitchenEditNotice.message)}</p>
              ) : kitchenSendSuccess && <p role="status" className="text-xs text-emerald-300">{label('✅ Buyurtma oshxona navbatiga qabul qilindi')}</p>}
              {(activeOrder?.items || []).some(i => i.is_weighted && !isPriced(i)) && <p className="text-xs text-red-300">{label('Narxi kiritilmagan taom bor:')} {(activeOrder?.items || []).filter(i => i.is_weighted && !isPriced(i)).length}</p>}
              <div className="flex items-center gap-2">
                <div className="min-w-0 flex-1">
                  <p className="text-[10px] text-slate-400 truncate">{label('Taomlar:')} {(activeOrder?.subtotal || 0).toLocaleString('uz-UZ')}</p>
                  <p aria-label={label('Jami hisob:')} className="text-lg sm:text-xl leading-6 font-bold font-mono text-emerald-400 whitespace-nowrap">{(activeOrder?.total || 0).toLocaleString('uz-UZ')} <span className="text-[10px] font-normal text-slate-400">{label("so'm")}</span></p>
                  <p className="text-[10px] text-slate-400 truncate">{label(orderType === 'delivery' ? 'Dastavka' : 'Xizmat')}{!!activeOrder?.service_fee_percent && ` (${activeOrder.service_fee_percent}%)`}: {(activeOrder?.service_fee_amount || 0).toLocaleString('uz-UZ')}</p>
                  {orderType === 'delivery' && !activeOrder && draftDeliveryFee && <p className="text-xs text-emerald-200">{draftDeliveryFee.mode === 'none' ? label('Ustamasiz') : `${label('Tanlangan ustama')}: ${draftDeliveryFee.value.toLocaleString('uz-UZ')}${draftDeliveryFee.mode === 'percent' ? '%' : ` ${label("so'm")}`}`}</p>}
                  {useAdminOrderModes && (orderType === 'delivery' || (activeOrder && ['dine_in', 'table'].includes(activeOrder.order_type))) && <button type="button" disabled={activeOrder?.is_paid || modeSwitchBusy || sendingToKitchen || !!activeOrder?.integrity_warning} onClick={openAccountFee} className="min-h-[44px] text-xs text-emerald-300 underline disabled:opacity-40">{label(orderType === 'delivery' ? 'Ustamani o‘zgartirish' : 'Foizni o‘zgartirish')}</button>}
                </div>
                <button onClick={() => handleSendToKitchen(false)} disabled={!activeOrder || sendingToKitchen || Boolean(activeOrder.integrity_warning)} className="pos-kitchen-action shrink-0 min-h-[48px] px-3 rounded-xl bg-emerald-700 hover:bg-emerald-600 text-white font-bold text-sm disabled:opacity-35 flex items-center justify-center gap-1">
                  <Send size={18} /><span>{sendingToKitchen ? label('Tasdiqlanmoqda...') : label('Buyurtmani tasdiqlash')}</span>
                  {freshCount > 0 && <span className="rounded-md bg-black/15 px-1.5 py-0.5 text-xs">{freshCount}</span>}
                </button>
                {canCheckout && <button onClick={openCheckout} disabled={!activeOrder || sendingToKitchen || !activeOrder.items?.length || Boolean(activeOrder.integrity_warning)} className="shrink-0 min-h-[48px] px-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs disabled:opacity-35 flex items-center justify-center gap-1"><CreditCard size={18} />{label("To'lov")}</button>}
              </div>
              {useAdminOrderModes && feeEditor && <form onSubmit={saveAccountFee} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-600 p-2 text-xs">
                {feeEditor.delivery && <label>{label('Dastavka ustamasi')}<select aria-label={label('Dastavka ustamasi')} value={feeMode} disabled={savingFee} onChange={event => setFeeMode(event.target.value)} className="ml-2 min-h-[44px] px-2 rounded-lg bg-slate-800 border border-slate-600">
                  <option value="none">{label('Ustamasiz')}</option><option value="percent">{label('Foiz')}</option><option value="fixed">{label('Qat’iy summa')}</option>
                </select></label>}
                {(!feeEditor.delivery || feeMode !== 'none') && <label>{label(feeEditor.delivery && feeMode === 'fixed' ? 'Summa (so‘m)' : 'Xizmat haqi (%)')}<input aria-label={label(feeEditor.delivery && feeMode === 'fixed' ? 'Summa (so‘m)' : 'Xizmat haqi (%)')} inputMode="decimal" value={feeValue} disabled={savingFee} onChange={e => setFeeValue(e.target.value)} className="ml-2 w-28 min-h-[44px] px-2 rounded-lg bg-slate-800 border border-slate-600 text-base" /></label>}
                {feeEditor.delivery && <p className="w-full text-slate-300">{label('Faqat shu mijoz uchun')}</p>}
                <button type="submit" disabled={modeSwitchBusy} className="min-h-[44px] px-3 rounded-lg bg-emerald-700 font-bold disabled:opacity-40">{label(savingFee ? 'Saqlanmoqda...' : 'Saqlash')}</button>
                <button type="button" disabled={savingFee} onClick={() => setFeeEditor(null)} className="min-h-[44px] px-3">{label('Bekor qilish')}</button>
                {feeError && <p role="alert" className="w-full text-red-300">{ui(feeError)}</p>}
              </form>}
            </div>
          </div>
  );
}
