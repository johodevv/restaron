import React from 'react';
import { portionText } from '../utils/portionPrice';
import './DishChangeNotice.css';

export default function DishChangeNotice({ pos }) {
  const { cancelledItems = [], getDishName, label } = pos;
  return <>
    {cancelledItems.length > 0 && <ul className="dish-cancellations" data-testid="cancelled-items" aria-label={label('Bekor qilingan taomlar')}>
      {[...cancelledItems].reverse().map(row => <li key={row.id}>
        <span className="dish-cancelled-label">{label('Bekor qilindi')}</span>
        <del>{getDishName(row.dish_name)} × {portionText(row.quantity)}</del>
        {row.by && <span className="dish-cancelled-by">{row.by}</span>}
      </li>)}
    </ul>}
  </>;
}
