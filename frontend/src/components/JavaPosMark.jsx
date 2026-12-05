import React from 'react';
import { STAFF_BRAND } from '../utils/brand';

/** The JavaPos mark on a white tile, as on the phone app icon. The name is written beside it. */
export const JavaPosMark = ({ className = '' }) => (
  <span className={`flex items-center justify-center bg-white shrink-0 ${className}`}>
    <img src={STAFF_BRAND.mark} alt="" className="w-[80%] h-auto" />
  </span>
);

export default JavaPosMark;
