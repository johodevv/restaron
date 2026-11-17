"""Exercise additive reporting/inventory tables on a scratch copy, never the source."""
import argparse
from pathlib import Path
import sqlite3
import sys
from contextlib import closing

ROOT=Path(__file__).resolve().parents[1]


def migrate_copy(source,output):
    source=Path(source).resolve(strict=True)
    output=Path(output).resolve()
    scratch=(ROOT/'scratch').resolve()
    if not output.is_relative_to(scratch) or output==source:
        raise ValueError('Nusxa faqat loyiha scratch papkasiga yoziladi')
    if output.exists():
        raise FileExistsError('Nusxa mavjud; yangi fayl nomini tanlang')
    output.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as original:
        with closing(sqlite3.connect(output)) as target:
            original.backup(target)
    from sqlalchemy import create_engine, URL
    from app.core.database import Base
    import app.models
    from app.models.report_snapshot import ReportSnapshot
    from app.models.inventory import InventoryItem,InventoryDocument,InventoryMovement,RecipeVersion
    engine=create_engine(URL.create('sqlite',database=str(output)))
    tables=[ReportSnapshot.__table__,InventoryItem.__table__,InventoryDocument.__table__,InventoryMovement.__table__,RecipeVersion.__table__]
    try:
        with engine.begin() as connection:
            Base.metadata.create_all(connection,tables=tables,checkfirst=True)
            if connection.exec_driver_sql('PRAGMA integrity_check').scalar()!='ok':
                raise ValueError('Nusxa integrity tekshiruvidan o‘tmadi')
            if connection.exec_driver_sql('PRAGMA foreign_key_check').fetchall():
                raise ValueError('Nusxada foreign key xatosi mavjud')
    finally:
        engine.dispose()
    return output


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    sys.path.insert(0,str(ROOT))
    from partner_tools.start_local import configure
    configure(8000)
    print(migrate_copy(args.source,args.output))
