"""Import new inventory units from a UTF-8 CSV in one transaction."""

import argparse
import csv
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.schemas import EquipmentItemRequest
from app.db import SessionLocal
from app.models import EquipmentItem, EquipmentType


def import_inventory(path: Path, db: Session) -> int:
    items = []
    lines_by_number = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        fields = {"equipment_type_id", "inventory_number"}
        if set(reader.fieldnames or ()) != fields or len(reader.fieldnames) != len(fields):
            raise ValueError("Ожидаются столбцы equipment_type_id и inventory_number")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Строка {reader.line_num}: неверное количество полей")
            try:
                item = EquipmentItemRequest(
                    equipment_type_id=row["equipment_type_id"],
                    inventory_number=row["inventory_number"].strip(),
                    status="available",
                )
            except ValidationError as exc:
                field = exc.errors()[0]["loc"][0]
                raise ValueError(f"Строка {reader.line_num}: неверное поле {field}") from exc
            if item.inventory_number in lines_by_number:
                raise ValueError(f"Строка {reader.line_num}: инвентарный номер повторяется в файле")
            lines_by_number[item.inventory_number] = reader.line_num
            items.append(item.model_dump())

    if not items:
        raise ValueError("В CSV нет записей для импорта")

    with db.begin():
        type_ids = {item["equipment_type_id"] for item in items}
        existing_types = set(db.scalars(
            select(EquipmentType.id).where(EquipmentType.id.in_(type_ids))
        ))
        for item in items:
            if item["equipment_type_id"] not in existing_types:
                line = lines_by_number[item["inventory_number"]]
                raise ValueError(f"Строка {line}: тип инвентаря не найден")

        statement = insert(EquipmentItem).on_conflict_do_nothing(
            index_elements=[EquipmentItem.inventory_number]
        ).returning(EquipmentItem.inventory_number)
        inserted = set(db.scalars(statement, items))
        for number, line in lines_by_number.items():
            if number not in inserted:
                raise ValueError(f"Строка {line}: инвентарный номер уже существует")
    return len(items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    args = parser.parse_args()
    try:
        with SessionLocal() as db:
            count = import_inventory(args.csv_file, db)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"Импорт отменён: {exc}\n")
    except SQLAlchemyError:
        parser.exit(1, "Импорт отменён: ошибка базы данных\n")
    print(f"Импортировано единиц инвентаря: {count}")


if __name__ == "__main__":
    main()
