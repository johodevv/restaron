import { useCallback, useLayoutEffect, useRef } from 'react';

// Copy only painted/layout properties, and only for a real decrease. Reading
// every computed CSS property on every cart click was expensive on phones.
const PAINT_STYLE = ['display', 'position', 'box-sizing', 'width', 'height', 'min-width', 'min-height',
  'max-width', 'max-height', 'padding', 'margin', 'border', 'border-radius', 'background-color',
  'color', 'opacity', 'font', 'font-variant-numeric', 'letter-spacing', 'text-align', 'text-transform',
  'white-space', 'overflow-wrap', 'text-overflow', 'overflow', 'gap', 'flex', 'flex-direction',
  'align-items', 'justify-content', 'grid-template-columns', 'grid-template-rows', 'grid-column',
  'grid-row', 'align-self', 'vertical-align', 'object-fit', 'fill', 'stroke', 'stroke-width'];

function snapshotRow(row) {
  const rect = row.getBoundingClientRect();
  if (!rect.width || !rect.height) return null;
  const copy = row.cloneNode(true);
  const originals = [row, ...row.querySelectorAll('*')];
  const copies = [copy, ...copy.querySelectorAll('*')];
  originals.forEach((element, index) => {
    const style = getComputedStyle(element);
    const target = copies[index];
    target.style.cssText = PAINT_STYLE.map(property => `${property}:${style.getPropertyValue(property)};`).join('');
    target.removeAttribute('id'); target.removeAttribute('data-testid'); target.removeAttribute('data-order-item-id');
    target.style.animation = 'none'; target.style.transition = 'none';
  });
  let background = row;
  while (background && ['rgba(0, 0, 0, 0)', 'transparent'].includes(getComputedStyle(background).backgroundColor)) background = background.parentElement;
  if (background) copy.style.backgroundColor = getComputedStyle(background).backgroundColor;
  const style = getComputedStyle(row);
  const space = rect.height + (parseFloat(style.marginTop) || 0) + (parseFloat(style.marginBottom) || 0);
  Object.assign(copy.style, { width: `${rect.width}px`, height: `${rect.height}px`, margin: '0',
    position: 'absolute', inset: 'auto', left: '0', top: '0', transform: 'none', visibility: 'visible' });
  return { copy, rect, space, row, opacity: row.style.opacity };
}

export function useDishRemovalAnimation(change, scope, controllerRef) {
  const ref = useRef(null);
  const entries = useRef(new Map());
  const lastChange = useRef(null);

  const finish = useCallback(entry => {
    if (entry.finished) return;
    entry.finished = true;
    clearTimeout(entry.timer);
    entry.animations?.forEach(animation => animation.cancel());
    entry.overlay.remove(); entry.spacer.remove();
    entry.row.style.opacity = entry.opacity;
    if (entries.current.get(entry.id) === entry) entries.current.delete(entry.id);
  }, []);

  const hold = useCallback(itemId => {
    const id = String(itemId);
    const previous = entries.current.get(id);
    if (previous?.phase === 'pending') return previous;
    // Another cut of this same line replaces its old effect, never stacks it.
    if (previous) finish(previous);
    const row = [...(ref.current?.querySelectorAll('[data-order-item-id]') || [])]
      .find(element => element.dataset.orderItemId === id);
    const saved = row && snapshotRow(row);
    if (!saved) return null;
    const { copy, rect } = saved;
    const spacer = document.createElement('div');
    spacer.dataset.testid = 'dish-removal-space'; spacer.setAttribute('aria-hidden', 'true');
    Object.assign(spacer.style, { height: '0px', margin: '0', padding: '0', border: '0', pointerEvents: 'none', flexShrink: '0' });
    row.before(spacer);
    const overlay = document.createElement('div');
    overlay.dataset.testid = 'dish-removal-animation'; overlay.dataset.phase = 'pending';
    overlay.setAttribute('aria-hidden', 'true'); overlay.inert = true;
    Object.assign(overlay.style, { position: 'fixed', left: `${rect.left}px`, top: `${rect.top}px`,
      width: `${rect.width}px`, height: `${rect.height}px`, pointerEvents: 'none', zIndex: '190', overflow: 'visible' });
    overlay.appendChild(copy); document.body.appendChild(overlay);
    // The new quantity/text must not show through the fading old fragments.
    // Keep the real controls clickable for another quick cut of the same row.
    row.style.opacity = '0';
    const entry = { ...saved, id, overlay, spacer, phase: 'pending' };
    entries.current.set(id, entry);
    return entry;
  }, [finish]);

  const play = useCallback(entry => {
    if (entry.phase !== 'pending' || entry.finished) return;
    entry.phase = 'playing'; entry.overlay.dataset.phase = 'disappearing';
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const duration = reduced ? 180 : 650;
    const { copy, rect, overlay } = entry;
    const backing = document.createElement('div');
    Object.assign(backing.style, { position: 'absolute', inset: '0', backgroundColor: copy.style.backgroundColor });
    const pieces = [backing], motions = [];
    const columns = reduced ? 1 : 4, rows = reduced ? 1 : 2;
    for (let y = 0; y < rows; y++) for (let x = 0; x < columns; x++) {
      const piece = document.createElement('div'), fragment = copy.cloneNode(true);
      const left = rect.width * x / columns, top = rect.height * y / rows;
      Object.assign(piece.style, { position: 'absolute', left: `${left}px`, top: `${top}px`,
        width: `${rect.width / columns + .5}px`, height: `${rect.height / rows + .5}px`, overflow: 'hidden', contain: 'layout paint style' });
      Object.assign(fragment.style, { left: `${-left}px`, top: `${-top}px` });
      piece.appendChild(fragment); pieces.push(piece);
      const direction = x - (columns - 1) / 2, dx = direction * (22 + y * 7), dy = 25 + y * 19;
      motions.push({ piece, frames: reduced ? [{ opacity: 1 }, { opacity: 0 }] : [
        { opacity: 1, transform: 'translate(0,0) rotate(0deg) scale(1)', offset: 0 },
        { opacity: .8, transform: `translate(${dx * .12}px,${-4 - y}px) rotate(${direction * 2}deg) scale(.99)`, offset: .35 },
        { opacity: 0, transform: `translate(${dx}px,${dy}px) rotate(${direction * 13 + y * 5}deg) scale(.6)`, offset: 1 },
      ], delay: reduced ? 0 : (x + y) * 10 });
    }
    overlay.replaceChildren(...pieces);
    if (!backing.animate) { finish(entry); return; }
    entry.animations = motions.map(({ piece, frames, delay }) => piece.animate(frames, {
      duration, delay, easing: 'ease-in-out', fill: 'both',
    }));
    entry.animations.push(backing.animate([{ opacity: 1 }, { opacity: 1, offset: .45 }, { opacity: 0 }], { duration, fill: 'both' }));
    // Avoid overlapping FLIP animations on all following rows. Their space is
    // released only after this effect, without a second list-wide animation.
    Promise.all(entry.animations.map(animation => animation.finished.catch(() => {}))).then(() => finish(entry));
    entry.timer = setTimeout(() => finish(entry), duration + 140);
  }, [finish]);

  useLayoutEffect(() => {
    const clear = () => { for (const entry of entries.current.values()) finish(entry); };
    const controller = { hold,
      confirm: itemId => { const entry = entries.current.get(String(itemId)); if (entry) entry.confirmed = true; },
      releasePending: () => { for (const entry of entries.current.values()) if (entry.phase === 'pending') finish(entry); },
    };
    if (controllerRef) controllerRef.current = controller;
    const area = ref.current;
    const onHidden = () => { if (document.hidden) clear(); };
    area?.addEventListener('scroll', clear, { passive: true });
    window.addEventListener('resize', clear);
    document.addEventListener('visibilitychange', onHidden);
    return () => {
      if (controllerRef?.current === controller) controllerRef.current = null;
      area?.removeEventListener('scroll', clear); window.removeEventListener('resize', clear);
      document.removeEventListener('visibilitychange', onHidden); clear();
    };
  }, [scope, controllerRef, hold, finish]);

  useLayoutEffect(() => {
    if (change !== lastChange.current) {
      lastChange.current = change;
      if (change?.itemId) {
        const entry = entries.current.get(String(change.itemId));
        if (entry) entry.confirmed = true;
      }
    }
    for (const entry of entries.current.values()) {
      if (!entry.row.isConnected) {
        if (!entry.spacer.isConnected && ref.current) ref.current.insertBefore(entry.spacer, ref.current.lastElementChild);
        entry.spacer.style.height = `${entry.space}px`;
      }
      if (entry.confirmed) play(entry);
    }
  });

  return { ref };
}
