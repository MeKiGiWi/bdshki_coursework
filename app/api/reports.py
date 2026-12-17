from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.schemas import validate_availability_interval
from app.core.auth import employee
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/api/reports", tags=["Reports"], dependencies=[Depends(employee)])

QUERIES = {
    "active-rentals": """SELECT r.id,u.full_name AS client,r.start_at,r.end_at,r.status,r.total_amount,
        GREATEST(0,ceil(extract(epoch FROM now()-r.end_at)/3600)) AS overdue_hours
        FROM rentals r JOIN users u ON u.id=r.client_id WHERE r.status IN ('confirmed','active') ORDER BY r.end_at""",
    "utilization": "SELECT * FROM v_equipment_utilization ORDER BY rental_hours DESC",
    "revenue-ranking": """WITH lines AS (
        SELECT re.equipment_type_id, re.line_amount
        FROM required_equipment re JOIN rental_positions rp ON rp.id=re.rental_position_id
        JOIN rentals r ON r.id=rp.rental_id
        WHERE r.status IN ('confirmed','active','completed')
        ), revenue AS (
        SELECT et.id,et.name,sum(lines.line_amount) AS revenue
        FROM lines JOIN equipment_types et ON et.id=lines.equipment_type_id GROUP BY et.id)
        SELECT id,name,revenue,RANK() OVER (ORDER BY revenue DESC) AS rank FROM revenue ORDER BY rank""",
    "revenue-dynamics": """SELECT day,revenue,LAG(revenue) OVER (ORDER BY day) AS previous_day_revenue,
        SUM(revenue) OVER (ORDER BY day) AS running_total FROM mv_daily_revenue ORDER BY day""",
    "client-liabilities": """SELECT u.id,u.full_name,u.email,count(r.id) FILTER (WHERE r.end_at<now() AND r.status='active') AS overdue_rentals,
        sum(v.rental_balance) AS debt FROM users u JOIN v_rental_financial_status v ON v.client_id=u.id
        JOIN rentals r ON r.id=v.id GROUP BY u.id HAVING sum(v.rental_balance)>0 OR count(r.id) FILTER (WHERE r.end_at<now() AND r.status='active')>0 ORDER BY debt DESC""",
    "maintenance": """SELECT ei.inventory_number,et.name,m.reason,m.started_at,m.ended_at,m.expected_end_at,
        i.damage_amount AS estimated_inspection_damage FROM maintenance m
        JOIN equipment_items ei ON ei.id=m.equipment_item_id
        JOIN equipment_types et ON et.id=ei.equipment_type_id
        LEFT JOIN LATERAL (
            SELECT ins.damage_amount FROM inspections ins
            JOIN equipment_assignments ea ON ea.id=ins.assignment_id
            WHERE ea.equipment_item_id=m.equipment_item_id AND ins.outcome='damaged'
              AND ins.created_at BETWEEN m.started_at - interval '1 minute' AND m.started_at + interval '1 minute'
            ORDER BY abs(extract(epoch FROM ins.created_at - m.started_at)), ins.id DESC LIMIT 1
        ) i ON true ORDER BY m.started_at DESC""",
    "promotions": """SELECT p.code,count(r.id) AS rentals,sum(r.discount_amount) AS discounts,sum(r.total_amount) AS revenue,
        count(DISTINCT r.client_id) FILTER (WHERE (SELECT count(*) FROM rentals r2 WHERE r2.client_id=r.client_id)>1) AS repeat_clients
        FROM promo_codes p LEFT JOIN rentals r ON r.promo_code_id=p.id AND r.status IN ('confirmed','active','completed') GROUP BY p.id ORDER BY revenue DESC NULLS LAST""",
    "kits": """WITH sales AS (
        SELECT rp.kit_id, count(DISTINCT rp.id) AS ordered_count,
               sum(re.line_amount) AS kit_revenue
        FROM rental_positions rp JOIN rentals r ON r.id=rp.rental_id
        JOIN required_equipment re ON re.rental_position_id=rp.id
        WHERE rp.kit_id IS NOT NULL AND r.status IN ('confirmed','active','completed')
        GROUP BY rp.kit_id)
        SELECT k.id,k.name,coalesce(s.ordered_count,0) AS ordered_count,
               coalesce(s.kit_revenue,0) AS kit_revenue
        FROM kits k LEFT JOIN sales s ON s.kit_id=k.id ORDER BY ordered_count DESC,k.id""",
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
    validate_availability_interval(start_at, end_at)
    return [dict(row) for row in db.execute(text("SELECT et.id,et.name,available_quantity(et.id,:start,:end) AS available FROM equipment_types et WHERE et.is_active ORDER BY et.name"), {"start": start_at, "end": end_at}).mappings()]


@router.get("/{report_name}")
def report(report_name: str, db: Session = Depends(get_db)):
    query = QUERIES.get(report_name)
    if query is None:
        return []
    return [dict(row) for row in db.execute(text(query)).mappings()]


@router.post("/refresh-materialized")
def refresh(db: Session = Depends(get_db)):
    db.execute(text("SELECT refresh_daily_revenue()"))
    db.commit()
    return {"status": "refreshed"}


@router.get("/audit/log")
def audit(db: Session = Depends(get_db)):
    return [dict(row) for row in db.execute(text("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100")).mappings()]
