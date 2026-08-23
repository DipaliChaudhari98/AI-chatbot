"""
Excel → Supabase ingestion script.

Reads ParcelPilot_Assessment_Data.xlsx and upserts records into:
  - accounts
  - orders
  - tickets

Column mapping is based on the actual Excel workbook structure.
Column names are resolved flexibly (snake_case, CamelCase, spaced variants).

Rules:
  - New record  → INSERT
  - Changed record → UPDATE (upsert)
  - Unchanged record → no duplicate insert
  - Safe to run multiple times (idempotent)
  - Validates account_id foreign-key relationships
  - Logs failures without crashing

Dataset snapshot time: 2026-08-16 11:00 Asia/Kolkata
"""
import sys
import logging
import pandas as pd
from pathlib import Path

# backend/ must be on sys.path so `from app.xxx import yyy` resolves
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.database.supabase import get_supabase_client

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("excel_import")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# parents[3] from backend/app/ingestion/excel_import.py  →  AI chatbot/
REPO_ROOT = Path(__file__).resolve().parents[3]
EXCEL_PATH = REPO_ROOT / "data" / "ParcelPilot_Assessment_Data.xlsx"

log.info("REPO_ROOT resolved to: %s", REPO_ROOT)
log.info("Excel path: %s (exists=%s)", EXCEL_PATH, EXCEL_PATH.exists())


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get(row, *keys):
    """
    Try multiple column name variants in order.
    Returns the first non-null, non-empty value found, or None.
    """
    for key in keys:
        val = row.get(key)
        if val is not None and not (isinstance(val, float) and pd.isna(val)):
            s = str(val).strip()
            if s and s.lower() not in ("nan", "none", ""):
                return val
    return None


def _clean_str(val) -> str | None:
    """Return stripped string or None for NaN/empty."""
    if val is None:
        return None
    if isinstance(val, float) and pd.isna(val):
        return None
    s = str(val).strip()
    return s if s and s.lower() not in ("nan", "none") else None


def _clean_float(val) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _clean_bool(val) -> bool | None:
    """Convert yes/no/true/false/1/0 to bool, or None."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip().lower()
    if s in ("yes", "true", "1"):
        return True
    if s in ("no", "false", "0"):
        return False
    return None


def _to_iso(val) -> str | None:
    """Convert a value to an ISO-8601 string, or None."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        ts = pd.to_datetime(val, utc=True)
        return ts.isoformat()
    except Exception:
        return None


def _upsert(table: str, records: list[dict], on_conflict: str) -> tuple[int, int]:
    """
    Upsert records into the given Supabase table.
    Strips None values so we don't try to write to missing optional columns.
    Returns (ok_count, error_count).
    """
    client = get_supabase_client()
    ok = 0
    err = 0
    for rec in records:
        # Remove keys whose value is None so Supabase uses column defaults
        clean_rec = {k: v for k, v in rec.items() if v is not None}
        try:
            client.table(table).upsert(clean_rec, on_conflict=on_conflict).execute()
            ok += 1
        except Exception as exc:
            log.error("UPSERT FAILED [%s] pk=%s error=%s", table, clean_rec.get(on_conflict), exc)
            err += 1
    return ok, err


def _find_sheet(xl: pd.ExcelFile, keyword: str) -> str | None:
    """Find a sheet whose name contains keyword (case-insensitive)."""
    for name in xl.sheet_names:
        if keyword.lower() in name.lower():
            return name
    return None


# ---------------------------------------------------------------------------
# Sheet parsers
# ---------------------------------------------------------------------------

def parse_accounts(xl: pd.ExcelFile) -> list[dict]:
    """
    Parse the Accounts sheet.

    Expected Excel columns (actual names resolved flexibly):
      account_id, account_name, plan, status, csm,
      contract_file, premium_support, notes
    """
    sheet = _find_sheet(xl, "account")
    if not sheet:
        log.error("No Accounts sheet found. Sheets: %s", xl.sheet_names)
        return []

    df = xl.parse(sheet)
    log.info("Accounts sheet '%s': %d rows  columns=%s", sheet, len(df), df.columns.tolist())

    records = []
    for _, row in df.iterrows():
        row = row.where(pd.notna(row), None)  # replace NaN with None

        account_id = _clean_str(_get(row,
            "account_id", "AccountID", "Account ID", "ID"))
        if not account_id:
            log.warning("Skipping Accounts row — missing account_id: %s", dict(row))
            continue

        records.append({
            "account_id":       account_id,
            # account_name is the primary name field in the actual workbook
            "account_name":     _clean_str(_get(row,
                                    "account_name", "AccountName", "Account Name",
                                    "company_name", "CompanyName", "Company Name", "company")),
            "plan":             _clean_str(_get(row,
                                    "plan", "Plan", "tier", "Tier")),
            "status":           _clean_str(_get(row,
                                    "status", "Status")) or "active",
            "csm":              _clean_str(_get(row,
                                    "csm", "CSM", "customer_success_manager", "CSM Name")),
            "contract_file":    _clean_str(_get(row,
                                    "contract_file", "ContractFile", "Contract File", "contract")),
            "premium_support":  _clean_bool(_get(row,
                                    "premium_support", "PremiumSupport", "Premium Support")),
            "notes":            _clean_str(_get(row,
                                    "notes", "Notes")),
        })

    log.info("Accounts parsed: %d records", len(records))
    return records


def parse_orders(xl: pd.ExcelFile, valid_account_ids: set) -> list[dict]:
    """
    Parse the Orders sheet.

    Expected Excel columns (resolved flexibly):
      order_id, account_id, carrier, status,
      booked_at, pickup_window_start, pickup_window_end, pickup_actual_at,
      shipment_fee_inr, carrier_fault, customer_fault,
      cancellation_requested_at, notes
    """
    sheet = _find_sheet(xl, "order")
    if not sheet:
        log.error("No Orders sheet found. Sheets: %s", xl.sheet_names)
        return []

    df = xl.parse(sheet)
    log.info("Orders sheet '%s': %d rows  columns=%s", sheet, len(df), df.columns.tolist())

    records = []
    skipped = 0
    for _, row in df.iterrows():
        row = row.where(pd.notna(row), None)

        order_id = _clean_str(_get(row,
            "order_id", "OrderID", "Order ID", "ID"))
        account_id = _clean_str(_get(row,
            "account_id", "AccountID", "Account ID"))

        if not order_id:
            log.warning("Skipping Orders row — missing order_id")
            skipped += 1
            continue
        if not account_id:
            log.warning("Skipping order %s — missing account_id", order_id)
            skipped += 1
            continue
        if account_id not in valid_account_ids:
            log.warning("Skipping order %s — account_id '%s' not in accounts table",
                        order_id, account_id)
            skipped += 1
            continue

        records.append({
            "order_id":                  order_id,
            "account_id":                account_id,
            "carrier":                   _clean_str(_get(row,
                                             "carrier", "Carrier")),
            "status":                    _clean_str(_get(row,
                                             "status", "Status")) or "unknown",
            "booked_at":                 _to_iso(_get(row,
                                             "booked_at", "BookedAt", "Booked At",
                                             "booked_date", "BookedDate")),
            "pickup_window_start":       _to_iso(_get(row,
                                             "pickup_window_start", "PickupWindowStart",
                                             "Pickup Window Start", "scheduled_pickup",
                                             "ScheduledPickup", "Scheduled Pickup")),
            "pickup_window_end":         _to_iso(_get(row,
                                             "pickup_window_end", "PickupWindowEnd",
                                             "Pickup Window End")),
            "pickup_actual_at":          _to_iso(_get(row,
                                             "pickup_actual_at", "PickupActualAt",
                                             "Pickup Actual At", "actual_pickup",
                                             "ActualPickup", "Actual Pickup")),
            "shipment_fee_inr":          _clean_float(_get(row,
                                             "shipment_fee_inr", "ShipmentFeeINR",
                                             "Shipment Fee INR", "shipment_fee",
                                             "fee", "Fee")),
            "carrier_fault":             _clean_bool(_get(row,
                                             "carrier_fault", "CarrierFault",
                                             "Carrier Fault")),
            "customer_fault":            _clean_bool(_get(row,
                                             "customer_fault", "CustomerFault",
                                             "Customer Fault")),
            "cancellation_requested_at": _to_iso(_get(row,
                                             "cancellation_requested_at",
                                             "CancellationRequestedAt",
                                             "Cancellation Requested At")),
            "notes":                     _clean_str(_get(row,
                                             "notes", "Notes")),
        })

    if skipped:
        log.warning("Orders: skipped %d rows", skipped)
    log.info("Orders parsed: %d records", len(records))
    return records


def parse_tickets(xl: pd.ExcelFile, valid_account_ids: set) -> list[dict]:
    """
    Parse the Tickets sheet.

    Maps ONLY the 10 actual Excel columns — no invented or derived values:
      ticket_id, account_id, created_at, status, subject, description,
      channel, assigned_to, last_customer_message_at, historical_resolution

    NOTE: historical_resolution is stored as TEXT for historical context only.
          The AI agent must NOT treat it as authoritative policy.
    """
    sheet = _find_sheet(xl, "ticket")
    if not sheet:
        log.error("No Tickets sheet found. Sheets: %s", xl.sheet_names)
        return []

    df = xl.parse(sheet)
    log.info("Tickets sheet '%s': %d rows  columns=%s", sheet, len(df), df.columns.tolist())

    records = []
    skipped = 0
    for _, row in df.iterrows():
        row = row.where(pd.notna(row), None)

        ticket_id  = _clean_str(_get(row, "ticket_id",  "TicketID",  "Ticket ID",  "ID"))
        account_id = _clean_str(_get(row, "account_id", "AccountID", "Account ID"))

        if not ticket_id:
            log.warning("Skipping Tickets row — missing ticket_id")
            skipped += 1
            continue
        if not account_id:
            log.warning("Skipping ticket %s — missing account_id", ticket_id)
            skipped += 1
            continue
        if account_id not in valid_account_ids:
            log.warning("Skipping ticket %s — account_id '%s' not in accounts table",
                        ticket_id, account_id)
            skipped += 1
            continue

        records.append({
            "ticket_id":                ticket_id,
            "account_id":               account_id,
            "created_at":               _to_iso(_get(row, "created_at", "CreatedAt", "Created At")),
            "status":                   _clean_str(_get(row, "status", "Status")) or "open",
            "subject":                  _clean_str(_get(row, "subject", "Subject")),
            "description":              _clean_str(_get(row, "description", "Description")),
            "channel":                  _clean_str(_get(row, "channel", "Channel")),
            "assigned_to":              _clean_str(_get(row, "assigned_to", "AssignedTo", "Assigned To")),
            "last_customer_message_at": _to_iso(_get(row, "last_customer_message_at",
                                                     "LastCustomerMessageAt",
                                                     "Last Customer Message At")),
            "historical_resolution":    _clean_str(_get(row, "historical_resolution",
                                                        "HistoricalResolution",
                                                        "Historical Resolution")),
        })

    if skipped:
        log.warning("Tickets: skipped %d rows", skipped)
    log.info("Tickets parsed: %d records", len(records))
    return records



# ---------------------------------------------------------------------------
# Introspection helper — prints actual Excel columns (for debugging)
# ---------------------------------------------------------------------------

def print_workbook_schema(excel_path: Path = EXCEL_PATH) -> None:
    """Print every sheet's column names — useful for schema debugging."""
    xl = pd.ExcelFile(excel_path)
    print(f"\n=== Workbook: {excel_path} ===")
    for sheet in xl.sheet_names:
        df = xl.parse(sheet, nrows=3)
        print(f"\nSheet: {sheet}  ({len(xl.parse(sheet))} rows)")
        print(f"  Columns: {df.columns.tolist()}")
        print(f"  Sample row 1: {df.iloc[0].to_dict() if len(df) else '(empty)'}")


# ---------------------------------------------------------------------------
# Main import function
# ---------------------------------------------------------------------------

def run_import(excel_path: Path = EXCEL_PATH) -> dict:
    """
    Main import entry point.  Safe to run multiple times.
    Returns a summary dict with counts.
    """
    if not excel_path.exists():
        log.error("Excel file not found: %s", excel_path)
        return {"error": f"File not found: {excel_path}"}

    log.info("Opening workbook: %s", excel_path)
    xl = pd.ExcelFile(excel_path)
    log.info("Sheets found: %s", xl.sheet_names)

    # --- Accounts first (needed for FK validation) ---
    account_records = parse_accounts(xl)
    acc_ok, acc_err = _upsert("accounts", account_records, on_conflict="account_id")
    log.info("Accounts: %d upserted, %d errors", acc_ok, acc_err)

    valid_account_ids = {r["account_id"] for r in account_records}

    # --- Orders ---
    order_records = parse_orders(xl, valid_account_ids)
    ord_ok, ord_err = _upsert("orders", order_records, on_conflict="order_id")
    log.info("Orders: %d upserted, %d errors", ord_ok, ord_err)

    # --- Tickets ---
    ticket_records = parse_tickets(xl, valid_account_ids)
    tkt_ok, tkt_err = _upsert("tickets", ticket_records, on_conflict="ticket_id")
    log.info("Tickets: %d upserted, %d errors", tkt_ok, tkt_err)

    summary = {
        "accounts": {"upserted": acc_ok, "errors": acc_err, "total_parsed": len(account_records)},
        "orders":   {"upserted": ord_ok, "errors": ord_err, "total_parsed": len(order_records)},
        "tickets":  {"upserted": tkt_ok, "errors": tkt_err, "total_parsed": len(ticket_records)},
    }
    log.info("Import complete. Summary: %s", summary)
    return summary


if __name__ == "__main__":
    import sys

    # Pass --schema to just print columns without importing
    if "--schema" in sys.argv:
        print_workbook_schema()
        raise SystemExit(0)

    result = run_import()
    print("\n=== IMPORT SUMMARY ===")
    for table, counts in result.items():
        print(f"  {table}: {counts}")
