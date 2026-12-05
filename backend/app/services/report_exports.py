"""Generate bounded report files without executing spreadsheet formula cells."""
import csv
import io
import json
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
from fastapi import HTTPException
from starlette.responses import Response
from app.core.payment_reports import csv_text

LABELS={'cumulative_share':'Jamlangan ulush (%)','abc':'ABC','xyz':'XYZ','variation':'O‘zgaruvchanlik (%)','group':'Guruh','weekday':'Hafta kuni','days_count':'Kunlar soni','average_per_day':'Kunlik o‘rtacha',
    'sales_share':'Savdodagi ulush (%)','cash_received':'Naqd tushum','card_received':'Karta tushumi','click_received':'Click tushumi',
    'item_sales_amount':'Taom satrlari summasi','dish_name':'Taom','reason':'Sabab','write_off':'Hisobdan chiqarish','comment':'Izoh','amount':'Summa',
    'opening_cash':'Boshlang‘ich kassa','other_cash_in':'Qo‘shimcha kirim','other_cash_out':'Qo‘shimcha chiqim',
    'expected_cash':'Kutilgan naqd','counted_at':'Sanash vaqti','counted_by':'Sanagan xodim',
    'name':'Nomi','quantity':'Miqdor','unit':'Birlik','orders_count':'Buyurtmalar soni',
    'sales_amount':'Savdo summasi','received_amount':'Tushgan pul','average_check':'O‘rtacha chek',
    'order_ids':'Buyurtma raqamlari','employee':'Xodim','table':'Stol','time':'Vaqt','created_at':'Yaratilgan vaqt',
    'opening_quantity':'Boshlang‘ich qoldiq','incoming_quantity':'Kirim','outgoing_quantity':'Chiqim',
    'closing_quantity':'Yakuniy qoldiq','closing_value':'Qoldiq qiymati','recipe_consumption':'Retsept sarfi',
    'waste_quantity':'Chiqindi','actual_consumption':'Real sarf','supplier':'Yetkazib beruvchi',
    'purchase_amount':'Xarid summasi','document_id':'Hujjat raqami','opening_amount':'Boshlang‘ich qarz',
    'closing_amount':'Yakuniy qarz','new_debt_amount':'Yangi qarz','collected_amount':'Qaytgan qarz',
    'service_amount':'Xizmat summasi','service_share':'Xizmat ulushi','discount_amount':'Chegirma',
    'refund_amount':'Qaytarish summasi','returned_amount':'Qaytarilgan pul','cancelled_quantity':'Bekor miqdor',
    'method':'To‘lov turi','kind':'Hodisa','event_count':'Hodisalar soni','debt_amount':'Qarz',
    'cash_amount':'Naqd','card_amount':'Karta','opened_at':'Ochilish vaqti','closed_at':'Yopilish vaqti',
    'counted_cash':'Sanalgan naqd','cash_difference':'Kassa farqi','is_closed':'Yopilgan','items':'Taomlar',
    'details':'Tafsilot','entity_type':'Obyekt turi','entity_id':'Obyekt raqami','identity':'Tarixiy identifikator',
    'order_type':'Buyurtma turi','id':'Raqam','shift_number':'Smena raqami','payment_method':'To‘lov usuli',
    'status':'Holat','guests_count':'Mehmonlar','cancelled_amount':'Bekor summasi','cancelled_by':'Bekor qilgan',
    'cancelled_count':'Bekor qilinganlar','debt_count':'Qarzli buyurtmalar','category':'Kategoriya'}


def display(value):
    if value is None:
        return '—'
    if isinstance(value,(dict,list)):
        return json.dumps(value,ensure_ascii=False)
    return str(value)


def report_matrix(report):
    meta=[['Hisobot',report['title']],['Davr',report['period']['from_at'],report['period']['to_at']],
        ['Vaqt zonasi','Asia/Tashkent'],['Hisoblash versiyasi',report['calculation_version']],
        ['Ma’lumot holati',{'complete':'Ma’lumotlar mavjud','partial':'Tarix qisman','not_recorded':'Kiritilmagan','not_used':'Ishlatilmaydi'}[report['data_status']]]]
    meta.extend([['Ogohlantirish',warning] for warning in report['warnings']])
    if report['totals']:
        meta.extend([['Jami',LABELS.get(key,key),display(value)] for key,value in report['totals'].items()])
    columns=list(dict.fromkeys(key for row in report['rows'] for key in row))
    return meta+[[],[LABELS.get(key,key) for key in columns]]+[[display(row.get(key)) for key in columns] for row in report['rows']]


def export_report(report, fmt):
    matrix=report_matrix(report)
    if fmt=='csv':
        out=io.StringIO(newline='')
        writer=csv.writer(out)
        writer.writerows([[csv_text(display(value)) for value in row] for row in matrix])
        content=b'\xef\xbb\xbf'+out.getvalue().encode('utf-8')
        mime='text/csv; charset=utf-8'
    elif fmt=='xlsx':
        out=io.BytesIO()
        rows=[]
        for index,row in enumerate(matrix,1):
            cells=[]
            for value in row:
                # inlineStr guarantees that =, +, - and @ are text, never formulas.
                text=''.join(ch for ch in display(value) if ch in '\t\n\r' or 32<=ord(ch)<=0xD7FF or 0xE000<=ord(ch)<=0xFFFD or 0x10000<=ord(ch)<=0x10FFFF)
                if len(text)>32767:
                    raise HTTPException(413,'Excel katagi 32767 belgidan katta. To‘liq matn uchun CSV eksportini tanlang.')
                cells.append('<c t="inlineStr"><is><t xml:space="preserve">'+escape(text)+'</t></is></c>')
            rows.append(f'<row r="{index}">'+''.join(cells)+'</row>')
        with ZipFile(out,'w',ZIP_DEFLATED) as archive:
            archive.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
            archive.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            archive.writestr('xl/workbook.xml','<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Hisobot" sheetId="1" r:id="rId1"/></sheets></workbook>')
            archive.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
            archive.writestr('xl/worksheets/sheet1.xml','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+''.join(rows)+'</sheetData></worksheet>')
        content=out.getvalue()
        mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    elif fmt=='pdf':
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
        from reportlab.lib import colors
        from app.core import pdf_generator
        pdf_generator._init_fonts()
        out=io.BytesIO()
        font=pdf_generator._font_regular
        style=ParagraphStyle('ReportText',fontName=font,fontSize=8,leading=11,wordWrap='CJK')
        heading=ParagraphStyle('ReportTitle',parent=style,fontSize=18,leading=23,spaceAfter=14)
        story=[Paragraph(escape(report['title']),heading)]
        # Vertical records avoid unreadable 15-column tables and long JSON cells.
        for row in matrix[:-len(report['rows']) if report['rows'] else len(matrix)]:
            if row:
                story.append(Paragraph(escape(' | '.join(display(v) for v in row)),style))
        for number,row in enumerate(report['rows'],1):
            story.append(Spacer(1,12))
            story.append(Paragraph(f'#{number}',heading))
            for key,value in row.items():
                text=display(value)
                # Split very long values into paragraphs so page flow remains bounded.
                for offset in range(0,max(1,len(text)),2000):
                    story.append(Paragraph(escape(f'{LABELS.get(key,key)}: ' if offset==0 else '')+escape(text[offset:offset+2000]),style))
        def footer(canvas,doc):
            canvas.setFont(font,8)
            canvas.drawRightString(800,18,str(doc.page))
        SimpleDocTemplate(out,pagesize=landscape(A4),leftMargin=36,rightMargin=36,topMargin=30,bottomMargin=32).build(story,onFirstPage=footer,onLaterPages=footer)
        content=out.getvalue()
        mime='application/pdf'
    else:
        raise HTTPException(400,'Eksport formati csv, xlsx yoki pdf bo‘lishi kerak')
    return Response(content,media_type=mime,headers={'Content-Disposition':f'attachment; filename="report-{report["report_type"]}.{fmt}"','Cache-Control':'no-store'})
