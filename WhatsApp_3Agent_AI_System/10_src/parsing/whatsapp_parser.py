"""Parser for WhatsApp .zip/.txt exports (iOS & Android formats)."""
import hashlib
import re
import zipfile
from datetime import datetime
from pathlib import Path

# iOS:     [12/06/26, 7:35:48 PM] Sender Name: message
IOS_PAT = re.compile(
    r"^[\u200e\u200f]*\[(\d{1,2}/\d{1,2}/\d{2,4}),\s*"
    r"(\d{1,2}:\d{2}(?::\d{2})?[\s\u202f]?[AaPp][Mm])\]\s*([^:]+):\s?(.*)$"
)
# Android: 12/06/2026, 7:35 pm - Sender Name: message
AND_PAT = re.compile(
    r"^[\u200e\u200f]*(\d{1,2}/\d{1,2}/\d{2,4}),\s*"
    r"(\d{1,2}:\d{2}(?::\d{2})?[\s\u202f]?[AaPp][Mm]?)\s*-\s*([^:]+):\s?(.*)$"
)

ATTACH_PAT = re.compile(r"<attached:\s*([^>]+)>", re.I)
GPS_PAT = re.compile(r"maps\.google\.com/\?q=(-?\d+\.\d+),\s*(-?\d+\.\d+)", re.I)
MAP_URL_PAT = re.compile(r"(https?://(?:maps\.google\.com|goo\.gl/maps|maps\.app\.goo\.gl)\S*)", re.I)

SYSTEM_HINTS = (
    "end-to-end encrypted",
    "created this group",
    "requested to join",
    "changed the subject",
    "changed this group",
    "security code changed",
    "you added",
    "added ",
    "removed ",
    "left",
    "joined using",
    "pinned a message",
)

DELETED_HINTS = (
    "this message was deleted",
    "you deleted this message",
)

DATE_FORMATS = ("%d/%m/%y", "%d/%m/%Y", "%d-%m-%y", "%d-%m-%Y")


def _clean_text(text):
    return text.replace("\u200e", "").replace("\u200f", "").replace("\u202f", " ").strip()


def _parse_date(raw):
    raw = raw.strip().replace(".", "/")
    for fmt in DATE_FORMATS:
        try:
            d = datetime.strptime(raw, fmt)
            if 2020 <= d.year <= 2035:
                return d.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def _parse_ts(date_str, time_str):
    t = time_str.replace("\u202f", " ").strip().upper()
    iso_d = _parse_date(date_str)
    if not iso_d:
        return None, None, None
    for fmt in ("%I:%M:%S %p", "%I:%M %p", "%H:%M:%S", "%H:%M"):
        try:
            tm = datetime.strptime(t, fmt)
            return f"{iso_d} {tm.strftime('%H:%M:%S')}", iso_d, tm.strftime("%H:%M:%S")
        except ValueError:
            pass
    return iso_d, iso_d, t


def _parse_number(raw):
    if raw is None:
        return None
    cleaned = re.sub(r"[^\d.]", "", str(raw).replace(",", ""))
    if not cleaned or cleaned.count(".") > 1:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def read_chat_text(path):
    """Read chat text directly from .txt or inside .zip (without extracting media)."""
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path, "r") as z:
            txts = [n for n in z.namelist() if n.lower().endswith(".txt")]
            if not txts:
                raise ValueError(f"No .txt chat file found inside {path.name}")
            # Prefer _chat.txt (iOS) or largest txt entry
            chosen = next((n for n in txts if Path(n).name.lower() == "_chat.txt"),
                          max(txts, key=lambda n: z.getinfo(n).file_size))
            return z.read(chosen).decode("utf-8-sig", errors="replace"), chosen
    return path.read_text(encoding="utf-8-sig", errors="replace"), path.name


def classify_message(body, attachment_name, map_url):
    b = _clean_text(body).lower()
    if any(h in b for h in DELETED_HINTS):
        return "deleted"
    if attachment_name or "image omitted" in b or "video omitted" in b or "audio omitted" in b or "sticker omitted" in b:
        return "media"
    if any(h in b for h in SYSTEM_HINTS) and len(b) < 220 and not ("sale" in b and "qty" in b):
        return "system"
    if ("sale report" in b or "sales report" in b or
            (re.search(r"\b(qty|quantity|qyt|pcs)\b", b) and
             re.search(r"\b(amount|sale\s*value|sales\s*value|total\s*value|value|amt|not)\b", b))):
        return "sale_report"
    if map_url:
        return "location_pin"
    if re.search(r"\b(week\s*off|week\s*of|w\.?o\.?|leave|absent|sick|half\s*day|holiday)\b", b):
        return "leave_weekoff"
    if re.search(r"\b(in\s*time|out\s*time|log\s*in|log\s*out|punch|login|logout|late|reporting|present|closing)\b", b):
        return "attendance_note"
    return "other_text"


def extract_sale_report(body, fallback_date):
    """Extract structured sale report fields tolerating typos & inline spacing."""
    text = _clean_text(body)
    # Split wide multi-space gaps into separate lines (e.g. 'Staff name - X     qty - 4')
    normalized_lines = []
    for raw_line in text.splitlines():
        parts = re.split(r"\s{4,}|\t+", raw_line.strip())
        normalized_lines.extend(p.strip() for p in parts if p.strip())

    fields = {
        "report_date": None,
        "store_name": None,
        "store_code": None,
        "brand": None,
        "staff_name": None,
        "qty": None,
        "amount": None,
        "target": None,
        "achieve": None,
    }

    kv_rules = [
        ("report_date", r"^(?:date|dt)\s*[:=\-/\.]+\s*(.+)$"),
        ("store_code", r"^(?:store\s*code|site\s*code|code|ba\s*code)\s*[:=\-/\.]+\s*(.+)$"),
        ("store_name", r"^(?:store\s*name|store|location|mall\s*name|mall)\s*[:=\-/\.]+\s*(.+)$"),
        ("brand", r"^(?:brand\s*name|barnd\s*name|brand)\s*[:=\-/\.]+\s*(.+)$"),
        ("staff_name", r"^(?:staff\s*name|emp(?:loyee)?\s*name|name)\s*[:=\-/\.]+\s*(.+)$"),
        ("qty", r"^(?:quantity|qau?ntity|qty|qyt|pcs|total\s*qty|sale\s*qty|sold\s*qty)\s*[:=\-/\. ]*\s*([\d,]+(?:\.\d+)?)\b"),
        ("amount", r"^(?:sale(?:s)?\s*val(?:ue|u)?|amount|amt|total\s*amount|total\s*sale|total\s*value|net\s*value|sale)\s*[:=\-/\. ]*\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\b"),
        ("target", r"^(?:monthly\s*target|today(?:'s)?\s*target|target|tgt)\s*[:=\-/\. ]*\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\b"),
        ("achieve", r"^(?:achieve(?:d|ment)?|ach|mtd|till\s*date|total\s*achieve(?:d)?)\s*[:=\-/\. ]*\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\b"),
    ]

    for ln in normalized_lines:
        clean_ln = re.sub(r"^[\-\*\u2022]+\s*", "", ln).strip()
        for field, pattern in kv_rules:
            if fields[field] is not None:
                continue
            m = re.match(pattern, clean_ln, re.I)
            if m:
                val = m.group(1).strip()
                if field == "report_date":
                    dm = re.search(r"(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})", val)
                    fields[field] = _parse_date(dm.group(1)) if dm else None
                elif field in ("qty", "amount", "target", "achieve"):
                    fields[field] = _parse_number(val)
                elif field == "store_code":
                    cm = re.search(r"\b(\d{4})\b", val)
                    fields[field] = cm.group(1) if cm else val
                else:
                    fields[field] = val
                break

    # Fallback inline regexes for unstructured lines
    if fields["report_date"] is None:
        dm = re.search(r"\b(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4})\b", text)
        fields["report_date"] = _parse_date(dm.group(1)) if dm else fallback_date
    if fields["store_code"] is None:
        cm = re.search(r"\b(?:store\s*code|site|code)\s*[:=\-/\.]*\s*(\d{4})\b", text, re.I)
        if cm:
            fields["store_code"] = cm.group(1)
    if fields["qty"] is None:
        qm = re.search(r"\b(?:qty|quantity|qyt|pcs)\s*[:=\-/\. ]*\s*([\d,]+)\b", text, re.I)
        if qm:
            fields["qty"] = _parse_number(qm.group(1))
    if fields["amount"] is None:
        am = re.search(
            r"\b(?:sale(?:s)?\s*val(?:ue|u)?|amount|amt|total\s*value)\s*[:=\-/\. ]*\s*(?:rs\.?|inr|₹)?\s*([\d,]+(?:\.\d+)?)\b",
            text, re.I,
        )
        if am:
            fields["amount"] = _parse_number(am.group(1))

    if fields["qty"] is not None and fields["amount"] is not None:
        fields["parse_status"] = "parsed"
    elif fields["qty"] is not None or fields["amount"] is not None:
        fields["parse_status"] = "partial"
    else:
        fields["parse_status"] = "needs_review"
    return fields


def classify_attendance(category, body):
    b = _clean_text(body).lower()
    if category == "location_pin":
        if re.search(r"\b(out|closing|bye|left)\b", b):
            return "location_out"
        if re.search(r"\b(in|login|present|opening|reached)\b", b):
            return "location_in"
        return "location_pin"
    if category == "leave_weekoff":
        if re.search(r"\b(week\s*off|week\s*of|w\.?o\.?)\b", b):
            return "week_off"
        if "half" in b:
            return "half_day"
        if "sick" in b or "hospital" in b:
            return "sick_leave"
        return "leave"
    if category == "attendance_note":
        if re.search(r"\b(out\s*time|log\s*out|logout|closing)\b", b):
            return "check_out"
        if re.search(r"\b(in\s*time|log\s*in|login|present|punch\s*in)\b", b):
            return "check_in"
        if "late" in b:
            return "late_arrival"
        return "attendance_note"
    return None


def parse_chat_messages(raw_text, source_file):
    """Parse raw chat export text into deduplicated message dicts."""
    raw_msgs = []
    for line in raw_text.splitlines():
        m = IOS_PAT.match(line) or AND_PAT.match(line)
        if m:
            raw_msgs.append([m.group(1), m.group(2), _clean_text(m.group(3)), m.group(4)])
        elif raw_msgs:
            raw_msgs[-1][3] += "\n" + line

    parsed = []
    seen_in_file = {}
    for date_s, time_s, sender, body in raw_msgs:
        msg_ts, msg_date, msg_time = _parse_ts(date_s, time_s)
        clean_body = _clean_text(body)
        att_match = ATTACH_PAT.search(clean_body)
        att_name = att_match.group(1).strip() if att_match else None
        att_ext = Path(att_name).suffix.lower() if att_name else None
        gps_match = GPS_PAT.search(clean_body)
        lat = float(gps_match.group(1)) if gps_match else None
        lon = float(gps_match.group(2)) if gps_match else None
        url_match = MAP_URL_PAT.search(clean_body)
        map_url = url_match.group(1).rstrip(").,;") if url_match else None

        # Stable hash allowing identical repeated messages within same second if distinct occurrence
        base_sig = f"{msg_ts}|{sender}|{clean_body}"
        occ = seen_in_file.get(base_sig, 0)
        seen_in_file[base_sig] = occ + 1
        msg_hash = hashlib.sha256(f"{base_sig}|{occ}".encode("utf-8")).hexdigest()

        category = classify_message(clean_body, att_name, map_url)
        parsed.append({
            "msg_hash": msg_hash,
            "source_file": source_file,
            "msg_ts": msg_ts,
            "msg_date": msg_date,
            "msg_time": msg_time,
            "sender": sender,
            "category": category,
            "body": clean_body,
            "attachment_name": att_name,
            "attachment_ext": att_ext,
            "latitude": lat,
            "longitude": lon,
            "map_url": map_url,
        })
    return parsed
