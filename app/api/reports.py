from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import employee
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/api/reports", tags=["Reports"], dependencies=[Depends(employee)])

QUERIES = {
    "active-rentals": """SELECT r.id,u.full_name AS client,r.start_at,r.end_at,r.status,r.total_amount,
        GREATEST(0,ceil(extract(epoch FROM now()-r.end_at)/3600)) AS overdue_hours
        FROM rentals r JOIN users u ON u.id=r.client_id WHERE r.status IN ('confirmed','active') ORDER BY r.end_at""",
    "utilization": "SELECT * FROM v_equipment_utilization ORDER BY rental_hours DESC",
    "revenue-ranking": """WITH revenue AS (SELECT et.id,et.name,sum(fe.amount) AS revenue FROM financial_entries fe
        JOIN rentals r ON r.id=fe.rental_id JOIN rental_positions rp ON rp.rental_id=r.id
        JOIN equipment_types et ON et.id=rp.equipment_type_id
        WHERE fe.entry_type IN ('rental_charge','additional_charge','late_fee','damage_charge','charge_reversal') GROUP BY et.id)
        SELECT id,name,revenue,RANK() OVER (ORDER BY revenue DESC) AS rank FROM revenue ORDER BY rank""",
    "revenue-dynamics": """WITH daily AS (SELECT created_at::date AS day,sum(amount) AS revenue FROM financial_entries
        WHERE entry_type IN ('rental_charge','additional_charge','late_fee','damage_charge','charge_reversal') GROUP BY day)
        SELECT day,revenue,LAG(revenue) OVER (ORDER BY day) AS previous_day_revenue,
        SUM(revenue) OVER (ORDER BY day) AS running_total FROM daily ORDER BY day""",
    "client-liabilities": """SELECT u.id,u.full_name,u.email,count(r.id) FILTER (WHERE r.end_at<now() AND r.status='active') AS overdue_rentals,
        sum(v.rental_balance) AS debt FROM users u JOIN v_rental_financial_status v ON v.client_id=u.id
        JOIN rentals r ON r.id=v.id GROUP BY u.id HAVING sum(v.rental_balance)>0 OR count(r.id) FILTER (WHERE r.end_at<now() AND r.status='active')>0 ORDER BY debt DESC""",
    "maintenance": """SELECT ei.inventory_number,et.name,m.reason,m.started_at,m.ended_at,m.expected_end_at,
        COALESCE(sum(i.damage_amount),0) AS damage_compensation FROM maintenance m JOIN equipment_items ei ON ei.id=m.equipment_item_id
        JOIN equipment_types et ON et.id=ei.equipment_type_id LEFT JOIN inspections i ON i.assignment_id IN (SELECT id FROM equipment_assignments WHERE equipment_item_id=ei.id)
        GROUP BY ei.id,et.name,m.id ORDER BY m.started_at DESC""",
    "promotions": """SELECT p.code,count(r.id) AS rentals,sum(r.discount_amount) AS discounts,sum(r.total_amount) AS revenue,
        count(DISTINCT r.client_id) FILTER (WHERE (SELECT count(*) FROM rentals r2 WHERE r2.client_id=r.client_id)>1) AS repeat_clients
        FROM promo_codes p LEFT JOIN rentals r ON r.promo_code_id=p.id AND r.status IN ('confirmed','active','completed') GROUP BY p.id ORDER BY revenue DESC NULLS LAST""",
    "kits": """SELECT k.id,k.name,count(rp.id) AS ordered_count,sum(r.total_amount) AS rental_revenue
        FROM kits k LEFT JOIN rental_positions rp ON rp.kit_id=k.id JOIN rentals r ON r.id=rp.rental_id
        GROUP BY k.id ORDER BY ordered_count DESC""",
    "financial": """WITH totals AS (SELECT
        COALESCE(sum(amount) FILTER (WHERE entry_type IN ('rental_charge','additional_charge','late_fee','damage_charge','charge_reversal')),0) AS ns,
        COALESCE(sum(amount) FILTER (WHERE entry_type IN ('rental_charge','charge_reversal')),0) AS net_rental
        FROM financial_entries)
        SELECT ns,round(ns*.20,2) AS estimated_tax,round(net_rental*.01,2) AS depreciation,
        round(ns-ns*.20-net_rental*.01,2) AS gross_profit,
        CASE WHEN ns=0 THEN 0 ELSE round((ns-ns*.20-net_rental*.01)/ns*100,2) END AS gp_margin_percent FROM totals""",
}


@router.get("/availability")
def report_availability(start_at: datetime, end_at: datetime, db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text("SELECT et.id,et.name,available_quantity(et.id,:start,:end) AS available FROM equipment_types et WHERE et.is_active ORDER BY et.name"), {"start": start_at, "end": end_at}).mappings()]


@router.get("/{report_name}")
def report(report_name: str, db: Session = Depends(get_db)):
    query = QUERIES.get(report_name)
    if query is None:
        return []
    return [dict(row) for row in db.execute(text(query)).mappings()]


@router.post("/refresh-materialized")
def refresh(db: Session = Depends(get_db)):
    db.execute(text("REFRESH MATERIALIZED VIEW mv_daily_revenue"))
    db.commit()
    return {"status": "refreshed"}


@router.get("/audit/log")
def audit(db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100")).mappings()]
