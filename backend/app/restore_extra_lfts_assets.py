"""Restore the 6 extra Lfts assets removed after the intentional 2-asset cleanup.

Source: server dump /data/asset_tracking.sql (2026-11-02), loaded into
asset_tracking_lfts_restore. Does NOT restore Dell Inspiron 5555 (id 63) or
the mistaken AST-LAPTOP-00073 Lfts row (id 95).

From backend:

    .venv/Scripts/python -m app.restore_extra_lfts_assets --dry-run
    .venv/Scripts/python -m app.restore_extra_lfts_assets --apply
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.asset import Asset, AssetAssignment, AssetHistory, AssetSpecification, AssetType
from app.models.employee import Employee
from app.services.codes import next_asset_code, next_assignment_code

TMP_DB = "asset_tracking_lfts_restore"
# Extra Lfts rows wrongly removed in the second purge. Keep 63 and 95 deleted.
RESTORE_IDS = (88, 89, 91, 94, 96, 100)


def _tmp_session() -> Session:
    s = get_settings()
    url = (
        f"postgresql+psycopg2://{s.db_user}:{s.db_password}"
        f"@{s.db_host}:{s.db_port}/{TMP_DB}"
    )
    return sessionmaker(bind=create_engine(url, pool_pre_ping=True), autoflush=False)()


def _load_source_rows(tmp: Session) -> list[dict]:
    rows = tmp.execute(
        text(
            """
            SELECT a.id AS old_id, a.asset_code AS old_code, a.brand, a.model, a.serial_number,
                   a.location, a.status, a.condition, a.health_status, a.notes,
                   a.created_at, t.code AS type_code,
                   asn.employee_id, asn.assigned_date, asn.assigned_by, asn.condition AS asn_condition,
                   asn.remarks AS asn_remarks,
                   spec.processor, spec.generation, spec.ram, spec.ram_type, spec.storage,
                   spec.storage_type, spec.gpu, spec.gpu_memory, spec.operating_system,
                   spec.screen_size, spec.resolution, spec.panel_type, spec.ports,
                   spec.connection_type, spec.storage_capacity, spec.interface, spec.cable_type,
                   spec.length, spec.connector, spec.other_details
            FROM assets a
            JOIN asset_types t ON t.id = a.asset_type_id
            LEFT JOIN asset_assignments asn
              ON asn.asset_id = a.id AND asn.returned_date IS NULL
            LEFT JOIN asset_specifications spec ON spec.asset_id = a.id
            WHERE a.id = ANY(:ids)
            ORDER BY a.id
            """
        ),
        {"ids": list(RESTORE_IDS)},
    ).mappings().all()
    return [dict(r) for r in rows]


def run(*, apply: bool) -> int:
    tmp = _tmp_session()
    live = SessionLocal()
    try:
        source = _load_source_rows(tmp)
        if len(source) != len(RESTORE_IDS):
            raise SystemExit(
                f"Temp DB {TMP_DB} is missing rows; expected {len(RESTORE_IDS)}, got {len(source)}."
            )

        # Ensure these are not already live.
        for row in source:
            if not row["serial_number"]:
                continue
            clash = live.query(Asset).filter(Asset.serial_number == row["serial_number"]).first()
            if clash:
                raise SystemExit(
                    f"Serial {row['serial_number']!r} already exists as {clash.asset_code}. Abort."
                )

        plan = []
        for row in source:
            asset_type = live.query(AssetType).filter(AssetType.code == row["type_code"]).one()
            new_code = next_asset_code(live, asset_type)
            # Reserve the code in this session so the next loop increments.
            # next_asset_code reads DB; flush a stub? Better compute manually after planning.
            plan.append((row, asset_type, new_code))

        # Recompute codes sequentially per type without inserting yet.
        counters: dict[str, int] = {}
        planned: list[tuple[dict, AssetType, str]] = []
        for row, asset_type, _ in plan:
            prefix = f"AST-{asset_type.code}-"
            if asset_type.code not in counters:
                from app.services.codes import _highest_number

                counters[asset_type.code] = _highest_number(live, Asset.asset_code, prefix)
            counters[asset_type.code] += 1
            code = f"{prefix}{counters[asset_type.code]:05d}"
            planned.append((row, asset_type, code))

        print("Will restore:")
        for row, asset_type, code in planned:
            emp = live.get(Employee, row["employee_id"]) if row["employee_id"] else None
            emp_label = f"{emp.name} ({emp.employee_code})" if emp else f"employee_id={row['employee_id']}"
            print(
                f"  old {row['old_code']} id={row['old_id']} -> {code}  "
                f"{row['brand']} / {row['model']}  serial={row['serial_number']!r}  "
                f"assign -> {emp_label}"
            )
            if row["employee_id"] and emp is None:
                raise SystemExit(f"Missing employee id={row['employee_id']} on live DB.")

        if not apply:
            print("\nDry run only. Nothing was changed. Run again with --apply to write.")
            return 0

        created = []
        for row, asset_type, code in planned:
            asset = Asset(
                asset_code=code,
                asset_type_id=asset_type.id,
                brand=row["brand"],
                model=row["model"],
                serial_number=row["serial_number"],
                location=row["location"],
                status="ASSIGNED" if row["employee_id"] else "AVAILABLE",
                condition=row["condition"] or "New",
                health_status=row["health_status"],
                notes=row["notes"],
            )
            live.add(asset)
            live.flush()

            if row["processor"] or row["generation"]:
                live.add(
                    AssetSpecification(
                        asset_id=asset.id,
                        processor=row["processor"],
                        generation=row["generation"],
                        ram=row["ram"],
                        ram_type=row["ram_type"],
                        storage=row["storage"],
                        storage_type=row["storage_type"],
                        gpu=row["gpu"],
                        gpu_memory=row["gpu_memory"],
                        operating_system=row["operating_system"],
                        screen_size=row["screen_size"],
                        resolution=row["resolution"],
                        panel_type=row["panel_type"],
                        ports=row["ports"],
                        connection_type=row["connection_type"],
                        storage_capacity=row["storage_capacity"],
                        interface=row["interface"],
                        cable_type=row["cable_type"],
                        length=row["length"],
                        connector=row["connector"],
                        other_details=row["other_details"],
                    )
                )

            for action, desc in (
                ("PURCHASED", "Purchased from vendor"),
                ("RECEIVED", "Received into inventory"),
                ("ADDED_TO_INVENTORY", "Added to available inventory"),
            ):
                live.add(
                    AssetHistory(
                        asset_id=asset.id,
                        action=action,
                        description=desc,
                        performed_by="IT Admin",
                    )
                )

            if row["employee_id"]:
                emp = live.get(Employee, row["employee_id"])
                assigned_date = row["assigned_date"] or date.today()
                asn_code = next_assignment_code(live)
                live.add(
                    AssetAssignment(
                        assignment_code=asn_code,
                        asset_id=asset.id,
                        assignment_kind="employee",
                        employee_id=emp.id,
                        assigned_date=assigned_date,
                        assigned_by=row["assigned_by"] or "IT Admin",
                        condition=row["asn_condition"] or asset.condition,
                        remarks=row["asn_remarks"],
                    )
                )
                live.flush()
                live.add(
                    AssetHistory(
                        asset_id=asset.id,
                        action="ASSIGNED",
                        to_employee_id=emp.id,
                        description=f"Assigned to {emp.name} ({emp.employee_code})",
                        performed_by=row["assigned_by"] or "IT Admin",
                        event_date=assigned_date if isinstance(assigned_date, date) else None,
                    )
                )
            created.append((row["old_code"], code, asset.id))

        live.commit()
        print(f"\nRestored {len(created)} asset(s):")
        for old, new, aid in created:
            print(f"  {old} -> {new} (new id={aid})")
        return 0
    except Exception:
        live.rollback()
        raise
    finally:
        tmp.close()
        live.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    return run(apply=args.apply)


if __name__ == "__main__":
    sys.exit(main())
