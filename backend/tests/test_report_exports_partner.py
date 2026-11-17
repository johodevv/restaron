import io
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import pytest
from fastapi import HTTPException
from app.services.report_exports import export_report


def sample(name='=SUM(A1:A2)'):
    return {'title':'Hisobot Ўзбекча','report_type':'dishes','period':{'from_at':'2026-11-15T19:00:00Z','to_at':'2026-11-16T19:00:00Z'},
        'data_status':'partial','calculation_version':'1','warnings':['Tarix qisman'],
        'totals':{'sales_amount':'100.00'},'rows':[{'name':name,'quantity':'2','sales_amount':'100.00'}]}


def test_spreadsheet_formula_input_is_text_and_xml_is_valid():
    response=export_report(sample(), 'xlsx')
    with ZipFile(io.BytesIO(response.body)) as archive:
        for name in archive.namelist():
            ET.fromstring(archive.read(name))
        sheet=ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        assert not any(element.tag.endswith('}f') for element in sheet.iter())
        assert '=SUM(A1:A2)' in ''.join(sheet.itertext())
    csv=export_report(sample(),'csv').body.decode('utf-8-sig')
    assert "'=SUM(A1:A2)" in csv
    assert '100.00' in csv and 'Tarix qisman' in csv


def test_invalid_export_and_oversize_excel_cell_fail_explicitly():
    with pytest.raises(HTTPException) as error:
        export_report(sample(),'html')
    assert error.value.status_code==400
    with pytest.raises(HTTPException) as error:
        export_report(sample('a'*33000),'xlsx')
    assert error.value.status_code==413
