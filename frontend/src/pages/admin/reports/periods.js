const DAY = 86400000;
const local = date => new Date(date.getTime()+5*3600000).toISOString().slice(0,19)+'+05:00';

export const PERIODS = [['today','Bugun'],['24h','Oxirgi 24 soat'],['3d','Oxirgi 3 kun'],['7d','Oxirgi 7 kun'],['this_week','Shu hafta'],['this_month','Shu oy'],['last_month','O‘tgan oy']];

export function periodRange(preset, now = new Date()) {
  if (['24h','3d','7d'].includes(preset)) return {from:local(new Date(now.getTime()-({'24h':1,'3d':3,'7d':7}[preset])*DAY)),to:local(now)};
  const day = new Date(now.getTime()+5*3600000);
  day.setUTCHours(0,0,0,0);
  let end = local(now);
  if(preset === 'today') { /* Tashkent midnight to the captured current instant. */ }
  else if(preset === 'this_week') day.setUTCDate(day.getUTCDate()-(day.getUTCDay()+6)%7);
  else if(['this_month','last_month'].includes(preset)) {
    day.setUTCDate(1);
    if(preset === 'last_month') {
      end = day.toISOString().slice(0,19)+'+05:00';
      day.setUTCMonth(day.getUTCMonth()-1);
    }
  } else throw new RangeError('Noma’lum davr');
  return {from:day.toISOString().slice(0,19)+'+05:00',to:end};
}

export function customPeriod(from, to) {
  const parse = value => {
    if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?$/.test(value)) throw new RangeError('Sana va vaqtni to‘ldiring');
    const text = value.length === 16 ? value+':00' : value;
    const date = new Date(text+'Z');
    if(!Number.isFinite(date.getTime()) || date.toISOString().slice(0,19) !== text) throw new RangeError('Sana yoki vaqt noto‘g‘ri');
    return text+'+05:00';
  };
  const range={from:parse(from),to:parse(to)};
  const span=Date.parse(range.to)-Date.parse(range.from);
  if(span<=0 || span>366*DAY) throw new RangeError('Davr musbat va 366 kundan oshmagan bo‘lishi kerak');
  return range;
}

export function periodQuery({restaurantId,range,search='',waiterSearch='',beforeId=null},exporting=false) {
  const query=new URLSearchParams({restaurant_id:restaurantId,from_at:range.from,to_at:range.to});
  if(search.trim()) query.set('search',search.trim());
  if(waiterSearch.trim()) query.set('waiter_search',waiterSearch.trim());
  if(!exporting) { query.set('limit','50'); if(beforeId!==null) query.set('before_id',beforeId); }
  return query.toString();
}
