import React, { useState } from 'react';
import ReportOrdersDialog from '../ReportOrdersDialog';
import { DateRange, Remarks, ReportActions, appliedRange, useRead } from './reportParts';
import { ORDER_TYPE_FILTERS, finalQuery, number, shiftOption, tenderRows, when, word } from './reportModel';

/** AliPoster «Итоговый»: «По сменам» (a shift by its number) or «По периоду», tiles and three tables. */
export default function FinalReport({ title, restaurantId, reports, ui }) {
  const { dates: chosen, setDates } = reports;
  const [mode, setMode] = useState('shift');
  const [shift, setShift] = useState('');
  const [orderType, setOrderType] = useState('all');
  const [revision, setRevision] = useState(0);
  const [detail, setDetail] = useState(null);
  const { dates, range, error: rangeError } = appliedRange('final', chosen);
  const shifts = useRead(`/stats/report-shifts?restaurant_id=${restaurantId}`, revision);
  const ready = mode === 'shift' || range;
  const query = ready ? finalQuery(restaurantId, { mode, shift, orderType, range }) : '';
  const { data, error, loading } = useRead(query ? `/stats/report-final?${query}` : null, revision);
  const tiles = data?.tiles;
  const refresh = () => setRevision(value => value + 1);

  return <div className="apr-body" data-testid="apr-report-final">
    <header className="apr-head">
      <h2>{title}</h2>
      <ReportActions ui={ui} disabled={!data || loading} fileName="JavaPos-itog" printEndpoint={query ? `/stats/report-final/print?${query}` : ''} />
    </header>
    <div className="apr-row">
      <div className="apr-switch" role="group" aria-label={ui('Hisobot davri')}>
        {[['shift', 'Smenalar bo‘yicha'], ['filter', 'Davr bo‘yicha']].map(([key, name]) =>
          <button key={key} type="button" aria-pressed={mode === key} data-testid={`apr-mode-${key}`} onClick={() => setMode(key)}>{ui(name)}</button>)}
      </div>
      {mode === 'shift' && <>
        <label className="apr-field"><span>{ui('Smena')}</span>
          <select value={shift} data-testid="apr-shift" onChange={event => setShift(event.target.value)}>
            {!shifts.data && <option value="">{ui('Yuklanmoqda...')}</option>}
            {shifts.data?.map(item => <option key={item.number} value={item.is_open ? '' : item.number}>{shiftOption(item, ui)}</option>)}
          </select></label>
        <button type="button" className="apr-btn" onClick={refresh} data-testid="apr-refresh">{ui('Yangilash')}</button>
      </>}
    </div>
    {mode === 'filter' && <DateRange dates={dates} ui={ui} onApply={next => { setDates(next); refresh(); }} />}
    <div className="apr-types" role="group" aria-label={ui('Buyurtma turi')}>
      {ORDER_TYPE_FILTERS.map(([key, name]) => <button key={key} type="button" aria-pressed={orderType === key} data-testid={`apr-type-${key}`} onClick={() => setOrderType(key)}>{ui(name)}</button>)}
    </div>
    {(rangeError && mode === 'filter') && <p role="alert" className="apr-error">{ui(rangeError)}</p>}
    {(error || shifts.error) && <p role="alert" className="apr-error">{ui(error || shifts.error)}</p>}
    {loading && !data && <p role="status" className="apr-hint">{ui('Hisobot yuklanmoqda...')}</p>}
    {tiles && <>
      {data.shift && <p className="apr-shiftcard" data-testid="apr-shiftcard">
        <b>{ui('Smena')} №{data.shift.number}</b>
        <span>{when(data.shift.opened_at)} — {data.shift.is_open ? ui('hali ochiq') : when(data.shift.closed_at)}</span>
        {data.shift.cashier && <span>{data.shift.cashier}</span>}
      </p>}
      <Remarks warnings={data.warnings} notes={data.notes} ui={ui} />
      <div className="apr-tiles" data-testid="apr-tiles">
        <Tile tone="main" name="Tushum summasi" value={tiles.sales_amount} ui={ui}
          sub={`${ui('Buyurtmalar soni')}: ${tiles.orders_count} · ${ui('o‘rtacha chek')} ${number(tiles.average_check)}`} />
        <Tile tone="open" name="Ochiq buyurtmalar" value={tiles.open_orders_amount} sub={ui('yopilmagan: {0}', tiles.open_orders_count)} ui={ui} />
        <Tile tone="debt" name="Qarz summasi" value={tiles.debt_amount} ui={ui} />
        <Tile tone="bad" name="Bekor qilinganlar" value={tiles.cancelled_amount} sub={`${ui('Soni')}: ${tiles.cancelled_count}`} ui={ui} />
        <Tile tone="service" name="Xizmat" value={tiles.service_amount} ui={ui} />
        <Tile name="Yetkazib berish" value={tiles.delivery_amount} ui={ui} />
        <Tile name="Chegirma" value={tiles.discount_amount} ui={ui} />
        <Tile tone="in" name="Kassaga kirim" value={tiles.cash_in_amount} ui={ui} />
        <Tile tone="bad" name="Xarajatlar" value={tiles.cash_out_amount} ui={ui} />
        <Tile name="Mehmonlar" value={tiles.guests_count} ui={ui} />
      </div>
      <div className="apr-cols">
        <section>
          <h3>{ui('Buyurtma to‘lovlari')}</h3>
          <table className="apr-table"><thead><tr><th>{ui('To‘lov usuli')}</th><th className="apr-num">{ui('Ulush')}</th><th className="apr-num">{ui('Summa')}</th></tr></thead>
            <tbody>{tenderRows(tiles).map(row => <tr key={row.name}><td>{ui(row.name)}</td>
              <td className="apr-num">{row.share == null ? '—' : `${number(row.share)} %`}</td><td className="apr-num">{number(row.value)}</td></tr>)}</tbody></table>
          {tiles.received_cash_amount != null && <p className="apr-hint" data-testid="apr-final-received">
            {ui('Kassaga tushgan naqd (avans va qarz to‘lovlari bilan): {0}', number(tiles.received_cash_amount))}</p>}
        </section>
        <section>
          <h3>{ui('Eng ko‘p sotilgan 5 taom')}</h3>
          <table className="apr-table"><thead><tr><th>{ui('Taom')}</th><th className="apr-num">{ui('Miqdor')}</th><th className="apr-num">{ui('Summa')}</th></tr></thead>
            <tbody>{data.top_dishes.map((row, index) => <tr key={`${row.name}-${row.unit}`}><td>{index + 1}. {row.name || '—'}</td>
              <td className="apr-num">{number(row.quantity)} {row.unit ? ui(row.unit) : ''}</td><td className="apr-num">{number(row.sales_amount)}</td></tr>)}
              {!data.top_dishes.length && <tr><td colSpan={3} className="apr-hint">{ui('Tanlangan davrda qayd etilgan ma’lumot yo‘q.')}</td></tr>}</tbody></table>
        </section>
        <section>
          <h3>{ui('Buyurtma turlari')}</h3>
          <table className="apr-table"><thead><tr><th>{ui('Buyurtma turi')}</th><th className="apr-num">{ui('Soni')}</th><th className="apr-num">{ui('Jami')}</th></tr></thead>
            <tbody>{data.order_types.map(row => <tr key={row.name}><td>{word(row.name, ui)}</td><td className="apr-num">{row.orders_count}</td><td className="apr-num">{number(row.sales_amount)}</td></tr>)}
              {!data.order_types.length && <tr><td colSpan={3} className="apr-hint">{ui('Tanlangan davrda qayd etilgan ma’lumot yo‘q.')}</td></tr>}</tbody></table>
        </section>
      </div>
      {data.payments.length > 0 && <details className="apr-list" data-testid="apr-final-orders">
        <summary>{ui('Yopilgan buyurtmalar')} ({data.payments.length})</summary>
        <div className="apr-scroll"><table className="apr-table"><thead><tr><th>{ui('Buyurtma raqami')}</th><th>{ui('Vaqt')}</th><th>{ui('Turi')}</th><th>{ui('To‘lov usuli')}</th><th className="apr-num">{ui('Summa')}</th></tr></thead>
          <tbody>{data.payments.map(row => <tr key={row.id}><td><button type="button" className="apr-link" onClick={() => setDetail(row.order_ids)}>{row.name}</button></td>
            <td>{when(row.time)}</td><td>{row.order_type ? word(row.order_type, ui) : '—'}</td><td>{row.method ? word(row.method, ui) : '—'}</td><td className="apr-num">{number(row.sales_amount)}</td></tr>)}</tbody></table></div>
      </details>}
    </>}
    {detail && <ReportOrdersDialog ids={detail} onClose={() => setDetail(null)} />}
  </div>;
}

function Tile({ tone = '', name, value, sub, ui }) {
  const shown = name === 'Mehmonlar' ? String(value ?? '—') : number(value);
  return <div className={`apr-tile ${tone ? `apr-tile--${tone}` : ''}`}><em>{ui(name)}</em><b>{shown}</b>{sub && <small>{sub}</small>}</div>;
}
