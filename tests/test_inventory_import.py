import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import EquipmentItem
from scripts.import_inventory import import_inventory


def test_inventory_import_rolls_back_on_duplicate(client, tmp_path):
    csv_file = tmp_path / "inventory.csv"
    csv_file.write_text(
        "equipment_type_id,inventory_number\n1,IMPORT-001\n1,EQ-01-001\n",
        encoding="utf-8",
    )
    with SessionLocal() as db:
        with pytest.raises(ValueError, match="Строка 3"):
            import_inventory(csv_file, db)
        assert db.scalar(select(EquipmentItem.id).where(
            EquipmentItem.inventory_number == "IMPORT-001"
        )) is None

    csv_file.write_text("equipment_type_id,inventory_number\n1,IMPORT-001\n", encoding="utf-8")
    with SessionLocal() as db:
        assert import_inventory(csv_file, db) == 1
        item = db.scalar(select(EquipmentItem).where(EquipmentItem.inventory_number == "IMPORT-001"))
        assert (item.equipment_type_id, item.status) == (1, "available")
