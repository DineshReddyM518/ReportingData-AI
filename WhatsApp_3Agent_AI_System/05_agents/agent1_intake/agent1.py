"""Agent 1 (Intake & Parsing) for WhatsApp_3Agent_AI_System.

Reads WhatsApp .zip or .txt exports from 01_input\\ (never modifies originals),
deduplicates messages, parses structured sale reports & attendance/location events,
and stores everything locally in 03_data\\database\\whatsapp.db.

Run:
    .venv\\Scripts\\python.exe 05_agents\\agent1_intake\\agent1.py --preview
    .venv\\Scripts\\python.exe 05_agents\\agent1_intake\\agent1.py
"""
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "10_src"))

from database.db import DB_PATH, connect
from parsing.whatsapp_parser import (
    classify_attendance,
    extract_sale_report,
    parse_chat_messages,
    read_chat_text,
)

INPUT_DIR = ROOT / "01_input"
PROCESSED_DIR = ROOT / "03_data" / "processed"
LOG_PATH = ROOT / "08_logs" / "agent1.log"


def log(msg):
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def process_file(con, path, preview):
    raw_text, inner_name = read_chat_text(path)
    messages = parse_chat_messages(raw_text, path.name)
    cats = Counter(m["category"] for m in messages)
    dates = sorted(m["msg_date"] for m in messages if m["msg_date"])
    senders = len({m["sender"] for m in messages})

    log(f"{path.name} ({inner_name}): {len(messages):,} messages, "
        f"{senders} senders, {dates[0] if dates else '?'} to {dates[-1] if dates else '?'}")
    log(f"  categories: {dict(cats.most_common())}")

    sale_status = Counter()
    att_types = Counter()
    parsed_sales = []
    parsed_att = []

    for m in messages:
        if m["category"] == "sale_report":
            sr = extract_sale_report(m["body"], m["msg_date"])
            sale_status[sr["parse_status"]] += 1
            parsed_sales.append((m["msg_hash"], m, sr))
        elif m["category"] in ("location_pin", "leave_weekoff", "attendance_note"):
            et = classify_attendance(m["category"], m["body"])
            att_types[et] += 1
            parsed_att.append((m["msg_hash"], m, et))

    log(f"  sale reports: {len(parsed_sales):,} {dict(sale_status)}")
    log(f"  attendance events: {len(parsed_att):,} {dict(att_types)}")

    if preview:
        return 0, 0

    now = datetime.now().isoformat(timespec="seconds")
    new_count = dup_count = sr_count = att_count = 0

    with con:
        cur = con.cursor()
        for m in messages:
            cur.execute(
                "INSERT OR IGNORE INTO messages ("
                "msg_hash, source_file, msg_ts, msg_date, msg_time, sender, category, "
                "body, attachment_name, attachment_ext, latitude, longitude, map_url"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    m["msg_hash"], m["source_file"], m["msg_ts"], m["msg_date"],
                    m["msg_time"], m["sender"], m["category"], m["body"],
                    m["attachment_name"], m["attachment_ext"],
                    m["latitude"], m["longitude"], m["map_url"],
                ),
            )
            if cur.rowcount:
                new_count += 1
            else:
                dup_count += 1

        for msg_hash, m, sr in parsed_sales:
            row = cur.execute("SELECT id FROM messages WHERE msg_hash = ?", (msg_hash,)).fetchone()
            if not row:
                continue
            cur.execute(
                "INSERT OR IGNORE INTO sale_reports ("
                "message_id, report_date, msg_date, msg_ts, sender, store_name, "
                "store_code, brand, staff_name, qty, amount, target, achieve, parse_status"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row[0], sr["report_date"], m["msg_date"], m["msg_ts"], m["sender"],
                    sr["store_name"], sr["store_code"], sr["brand"], sr["staff_name"],
                    sr["qty"], sr["amount"], sr["target"], sr["achieve"], sr["parse_status"],
                ),
            )
            if cur.rowcount:
                sr_count += 1

        for msg_hash, m, et in parsed_att:
            row = cur.execute("SELECT id FROM messages WHERE msg_hash = ?", (msg_hash,)).fetchone()
            if not row:
                continue
            cur.execute(
                "INSERT OR IGNORE INTO attendance_events ("
                "message_id, event_date, event_time, msg_ts, sender, event_type, "
                "latitude, longitude, map_url, note"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row[0], m["msg_date"], m["msg_time"], m["msg_ts"], m["sender"],
                    et, m["latitude"], m["longitude"], m["map_url"], m["body"][:300],
                ),
            )
            if cur.rowcount:
                att_count += 1

        cur.execute(
            "INSERT INTO imports ("
            "source_file, file_size, imported_at, total_messages, new_messages, "
            "duplicates_skipped, sale_reports_extracted, attendance_events_extracted"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (path.name, path.stat().st_size, now, len(messages), new_count,
             dup_count, sr_count, att_count),
        )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "imported_at": now,
        "source_file": path.name,
        "total_messages": len(messages),
        "new_messages": new_count,
        "duplicates_skipped": dup_count,
        "sale_reports_added": sr_count,
        "sale_report_status": dict(sale_status),
        "attendance_events_added": att_count,
        "attendance_types": dict(att_types),
        "categories": dict(cats),
        "date_range": [dates[0] if dates else None, dates[-1] if dates else None],
        "unique_senders": senders,
    }
    (PROCESSED_DIR / "agent1_last_run.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    log(f"  SAVED: {new_count:,} new, {dup_count:,} duplicates skipped, "
        f"{sr_count:,} sale reports, {att_count:,} attendance events.")
    return new_count, dup_count


def main():
    preview = "--preview" in sys.argv
    files = sorted(
        p for p in INPUT_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".zip", ".txt")
    )
    if not files:
        print(f"No .zip or .txt WhatsApp exports found in {INPUT_DIR}")
        return

    con = None if preview else connect(DB_PATH)
    failed = 0
    try:
        for path in files:
            try:
                process_file(con, path, preview)
            except Exception as err:
                failed += 1
                log(f"FAILED {path.name}: {err}")
    finally:
        if con is not None:
            con.close()

    if preview:
        print("Preview only. No data was changed.")
    else:
        print(f"Database ready: {DB_PATH}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
