import { useUiLabel } from '../context/LanguageContext';
import React, { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { Printer, X, Copy, Check, Zap, AlertCircle, CheckCircle } from 'lucide-react';
import api from '../utils/api';
import { receiptLines } from '../utils/receiptLines';
import { useAuth } from '../context/AuthContext';

const ReceiptText = ({ text }) => receiptLines(text).map((line, index) => <span key={index} className={line.total ? 'receipt-total-line' : line.table ? 'receipt-table-line' : undefined} style={{ display: 'block', minHeight: '1em' }}>{line.text || '\u00a0'}</span>);

export const ThermalReceiptModal = ({
  isOpen,
  onClose,
  title = "Chek (Xprinter)",
  rawText = "",
  paperWidth = 80,
  printDocument = null,
  imageData = null,
  restaurantId = 1,
  receiptId = null,
}) => {
  const ui = useUiLabel();
  const { user } = useAuth();
  const canRawPrint = ['admin', 'developer'].includes(user?.role);
  paperWidth = printDocument?.paper_width || paperWidth;
  const [copied, setCopied] = useState(false);
  const [usbPrinting, setUsbPrinting] = useState(false);
  const [usbStatus, setUsbStatus] = useState(null); // { success: boolean, message: string }
  const [image, setImage] = useState(null);
  const [imageError, setImageError] = useState('');
  const [imageReady, setImageReady] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setImage(imageData || null); setImageError(''); setImageReady(false); setUsbStatus(null);
    if (isOpen && printDocument && !imageData) {
      api.post('/receipts/templates/render', printDocument).then(result => {
        if (!cancelled) setImage(result.image);
      }).catch(e => { if (!cancelled) setImageError(e.message); });
    }
    return () => { cancelled = true; };
  }, [isOpen, printDocument, imageData]);

  if (!isOpen || !rawText) return null;

  // Use the available paper width: a 22-column large-font bill must not be
  // printed at the same tiny size as a 44-column bill in the browser fallback.
  const columns = Math.max(10, ...rawText.split('\n').map(line => line.length));
  const printFontMm = Math.min(5, (paperWidth >= 80 ? 72 : 48) / (columns * .62));
  const previewFontPx = Math.min(20, Math.max(10, 290 / (columns * .62)));

  /**
   * Chop etishdan oldin @page o'lchamini chekning HAQIQIY uzunligiga
   * moslaydi.
   *
   * CSS da `size: 80mm auto` yozib bo'lmaydi — bu yaroqsiz qiymat va
   * brauzer qoidani butunlay tashlab yuboradi (natijada chek A4 varaqqa
   * kichkina bo'lib bosiladi). Shuning uchun balandlikni shu yerda
   * o'lchab, aniq mm qiymat bilan beramiz. Shunda:
   *   - chek aynan bitta "bet" bo'ladi,
   *   - printer ortiqcha bo'sh qog'oz chiqarmaydi.
   */
  const applyPageSize = () => {
    const el = document.getElementById('thermal-receipt-print-area');
    if (!el) return;
    const widthMm = paperWidth >= 80 ? 80 : 58;
    // CSS px -> mm (brauzerda 1in = 96px)
    const measuredMm = el.scrollHeight / 96 * 25.4;
    // Pastdan ozgina bo'sh joy: printer chekni kesishi uchun
    const heightMm = Math.max(40, Math.ceil(measuredMm) + 8);

    let tag = document.getElementById('thermal-page-size');
    if (!tag) {
      tag = document.createElement('style');
      tag.id = 'thermal-page-size';
      document.head.appendChild(tag);
    }
    tag.textContent = `@media print { @page { size: ${widthMm}mm ${heightMm}mm; margin: 0; } }`;
  };

  const handleBrowserPrint = () => {
    if (printDocument && !imageReady) return;
    applyPageSize();
    // Uslub qo'llanishi uchun bir kadr kutamiz
    requestAnimationFrame(() => window.print());
  };

  const handleCopy = () => {
    navigator.clipboard.writeText(rawText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleUsbDirectPrint = async () => {
    setUsbPrinting(true);
    setUsbStatus(null);
    try {
      const res = receiptId ? await api.post(`/receipts/${receiptId}/print-usb`, {}) : await api.post('/receipts/print-raw-usb', {
        text: rawText,
        cut_paper: true,
        print_document: printDocument,
        restaurant_id: restaurantId,
      });
      if (res && res.success) {
        setUsbStatus({
          success: true,
          message: res.message || 'Xprinterga to\'g\'ridan-to\'g\'ri yuborildi!',
        });
      } else {
        // Bulutli server (Render/Linux) bo'lsa, brauzer orqali chiqarish
        setUsbStatus({
          success: true,
          message: "Brauzer orqali Xprinter'ga yuborilmoqda...",
        });
        applyPageSize();
        setTimeout(() => window.print(), 300);
      }
    } catch (err) {
      setUsbStatus({
        success: false,
        message: err.message || 'Chop etish tasdiqlanmadi. Printer navbatini tekshiring.',
      });
    } finally {
      setUsbPrinting(false);
      setTimeout(() => setUsbStatus(null), 3000);
    }
  };

  const printRoot = typeof document !== 'undefined' ? document.getElementById('print-root') : null;

  return (
    <>
      {/* Chop etiladigan nusxa — #root dan tashqarida, shuning uchun
          @media print da butun ilovani yashirib, faqat shuni chiqaramiz.
          Bu ortiqcha bo'sh betlar muammosini hal qiladi. */}
      {printRoot && createPortal(
        <div
          id="thermal-receipt-print-area"
          className="receipt-print"
          data-paper={paperWidth >= 80 ? '80' : '58'}
          style={{ fontSize: `${printFontMm}mm` }}
        >
          {printDocument ? (image && <img src={image} alt={ui("Chek")} style={{ width: '100%', display: 'block' }} />) : <ReceiptText text={rawText} />}
        </div>,
        printRoot
      )}
    {createPortal(<div role="dialog" aria-modal="true" aria-label={ui(title)} className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 backdrop-blur-sm p-4 animate-in fade-in duration-200">
      <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-md w-full max-h-[90vh] flex flex-col shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-5 py-4 bg-slate-800/80 border-b border-slate-700/60 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-mono">
              <Printer className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-white font-bold text-sm leading-tight">{ui(title)}</h3>
              <p className="text-[11px] text-slate-400">Xprinter ({paperWidth}{ui("mm termal qog'oz)")}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1.5 rounded-xl hover:bg-slate-700/50 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Status notification toast */}
        {usbStatus && (
          <div
            className={`px-4 py-2.5 text-xs font-semibold flex items-center gap-2 border-b ${
              usbStatus.success
                ? 'bg-emerald-950/80 text-emerald-300 border-emerald-800'
                : 'bg-red-950/80 text-red-300 border-red-800'
            }`}
          >
            {usbStatus.success ? (
              <CheckCircle className="w-4 h-4 text-emerald-400 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 text-red-400 shrink-0" />
            )}
            <span>{usbStatus.message}</span>
          </div>
        )}

        {/* Thermal Receipt Paper Preview */}
        <div className="p-4 overflow-y-auto flex-1 bg-slate-950/70 flex justify-center">
          <div
            className="w-full bg-white text-black p-5 rounded shadow-lg font-mono text-[12px] leading-tight select-text whitespace-pre overflow-x-auto border-t-4 border-dashed border-slate-300"
            style={{ maxWidth: paperWidth >= 80 ? '340px' : '260px', fontSize: `${previewFontPx}px` }}
          >
            {printDocument ? imageError ? <p className="text-red-700 whitespace-normal">{imageError}</p> : image ? <img src={image} alt={ui("Tanlangan chek ko‘rinishi")} onLoad={() => setImageReady(true)} onError={() => setImageError('Namuna rasmi ochilmadi')} style={{ width: '100%', display: 'block' }} /> : <p className="whitespace-normal">{ui("Chek tayyorlanmoqda…")}</p> : <ReceiptText text={rawText} />}
          </div>
        </div>

        {/* Footer Actions */}
        <div className="p-4 bg-slate-800/80 border-t border-slate-700/60 flex flex-wrap items-center justify-between gap-2.5">
          <button
            type="button"
            onClick={handleCopy}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-300 bg-slate-700/60 hover:bg-slate-700 rounded-xl transition-colors"
          >
            {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? ui('Nusxalandi') : ui('Nusxa')}</span>
          </button>

          <div className="flex items-center gap-2">
            {/* Direct USB Print (No dialog) */}
            {(receiptId || canRawPrint) && <button
              type="button"
              onClick={handleUsbDirectPrint}
              disabled={usbPrinting || !!(printDocument && !imageReady)}
              className="flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold text-white bg-blue-600 hover:bg-blue-500 disabled:opacity-50 rounded-xl shadow-md transition-all active:scale-95"
              title={ui("USB orqali ulangan Xprinterga to'g'ridan-to'g'ri chop etish")}
            >
              <Zap className="w-3.5 h-3.5 text-amber-300" />
              <span>{usbPrinting ? ui('Yuborilmoqda...') : 'USB Xprinter'}</span>
            </button>}

            {/* Standard Browser Print */}
            <button
              type="button"
              onClick={handleBrowserPrint}
              disabled={!!(printDocument && !imageReady)}
              className="flex items-center gap-1.5 px-4 py-2 text-xs font-bold text-slate-950 bg-emerald-400 hover:bg-emerald-300 rounded-xl shadow-lg shadow-emerald-500/20 transition-all active:scale-95"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>{ui("Chop etish")}</span>
            </button>
          </div>
        </div>
      </div>
    </div>, document.body)}
    </>
  );
};

export default ThermalReceiptModal;
