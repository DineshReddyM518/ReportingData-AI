"""Agent 2: WhatsApp database -> dashboard JSON + mapping file + alerts. Run after agent1.py."""
import argparse, csv, json, re, sqlite3
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path

GAP_DAYS, STOP_DAYS, NEW_DAYS = 2, 7, 14
HERE = Path(__file__).resolve()
ROOT = HERE.parents[2] if len(HERE.parents) > 2 else HERE.parent
p = argparse.ArgumentParser()
p.add_argument("--db", default=ROOT / "03_data/database/whatsapp.db")
p.add_argument("--json", help="latest JSON saved from the dashboard")
p.add_argument("--out", default=ROOT / "03_data/processed/dashboard")
a = p.parse_args()
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
if not a.json:
    found = list((ROOT / "01_input/dashboard").glob("*.json")) + list(out.glob("store_visit_attendance_*.json"))
    if not found: raise SystemExit("Put your saved dashboard JSON in 01_input\\dashboard")
    a.json = max(found, key=lambda f: f.stat().st_mtime)
data = json.loads(Path(a.json).read_text(encoding="utf-8"))
att = data["att"]; emps = att["emps"]; byid = {e["id"]: e for e in emps}

con = sqlite3.connect(a.db)
msgs = con.execute("SELECT sender,msg_date,category,body FROM messages WHERE category!='system' AND msg_date IS NOT NULL").fetchall()
last = date.fromisoformat(max(m[1] for m in msgs))
done = last - timedelta(1)  # the export day is incomplete
days = defaultdict(lambda: defaultdict(list))
for s, d, c, b in msgs: days[s][d].append((c, b.lower()))

words = lambda s: [w for w in re.findall(r"[a-z]+", str(s).lower()) if len(w) > 2 and w not in ("emp", "mall", "floater", "sjpl")]
like = lambda x, ys: any(SequenceMatcher(None, x, y).ratio() >= .8 for y in ys)
digits = lambda s: re.sub(r"\D", "", str(s))[-10:]
def guess(sender):
    if len(digits(sender)) == 10:
        hit = [e for e in emps if digits(e.get("mob")) == digits(sender)]
        if len(hit) == 1: return hit[0], "phone"
    sw, scored = words(sender), []
    for e in emps:
        nm = any(like(w, sw) for w in words(e.get("name")))
        place = any(like(w, sw) for w in words(f'{e.get("store")} {e.get("city")}'))
        if nm: scored.append((2 + place, e))
    scored.sort(key=lambda x: -x[0])
    if not scored: return None, ""
    sure = scored[0][0] == 3 and (len(scored) == 1 or scored[1][0] < 3)
    return scored[0][1], "name+store" if sure else "CHECK"

mapfile = out / "whatsapp_mapping.csv"
cols = ["sender", "status", "emp_id", "store_code", "store", "employee", "mobile", "matched_by", "last_post"]
old = {}
if mapfile.exists():
    with open(mapfile, encoding="utf-8-sig", newline="") as f: old = {r["sender"]: r for r in csv.DictReader(f)}
mapping = {}
for s in days:
    r = old.get(s, {})
    e, how = byid.get(r.get("emp_id")), r.get("matched_by", "")
    status = r.get("status", "").strip().lower()
    if status != "ignore":
        # you can map by typing store_code (and employee name if the store has two people), then status = ok
        if status == "ok" and r.get("store_code"):
            hit = [x for x in emps if str(x["code"]) == r["store_code"].strip()]
            if len(hit) > 1: hit = [x for x in hit if x["name"].strip().lower() == r.get("employee", "").strip().lower()]
            if len(hit) == 1: e, how = hit[0], "you"
        elif att.get("wmap", {}).get(s) == "-":
            status, how = "ignore", "dashboard"
        elif status != "ok":
            w = byid.get(att.get("wmap", {}).get(s))
            e, how = (w, "dashboard") if w else guess(s)
            status = "ok" if e and how != "CHECK" else "review"
    e = e or {}
    mapping[s] = dict(sender=s, status=status, emp_id=e.get("id", ""), store_code=e.get("code", ""), store=e.get("store", ""),
                      employee=e.get("name", ""), mobile=e.get("mob", ""), matched_by=how, last_post=max(days[s]))
ok = {s: byid[m["emp_id"]] for s, m in mapping.items() if m["status"] == "ok" and m["emp_id"] in byid}

# add missing month tabs (26th to 25th) after the latest one
while att["months"]:
    m = max(att["months"], key=lambda x: x["start"])
    start = date.fromisoformat(m["start"]) + timedelta(m["n"])
    if start > last: break
    end = (start.replace(day=1) + timedelta(32)).replace(day=25)
    att["months"].append(dict(key=f"{end:%Y-%m}", name=f"{end:%b}’{end:%y}", start=str(start), n=(end - start).days + 1, rows={}))

def mark(items):
    for c, b in items:
        if c == "leave_weekoff" and not re.search(r"tomorrow|tmrw|yesterday", b):
            if re.search(r"week\s*of|\bw\.?o\b", b): return "H"
            if "sick" in b: return "SL"
            if "leave" in b: return "PL"
    return "✔" if any(c in ("location_pin", "sale_report", "attendance_note", "media") for c, b in items) else ""

posts = defaultdict(dict)
for s, e in ok.items():
    for d, items in days[s].items(): posts[e["id"]].setdefault(d, []).extend(items)
wsyn = att.setdefault("wsyn", {}); cell = {}; alerts = []; filled = 0
def alert(kind, detail, e=None, who=""):
    e = e or {}
    alerts.append(dict(type=kind, store_code=e.get("code", ""), store=e.get("store", ""), person=e.get("name") or who, detail=detail, cn=e.get("cn", "LF")))
for m in att["months"]:
    start = date.fromisoformat(m["start"])
    for eid, per in posts.items():
        for i in range(m["n"]):
            d = str(start + timedelta(i)); v = mark(per.get(d, []))
            row = m["rows"].get(eid)
            cur = row["d"][i] if row else ""
            if v and cur != v:
                key = f'{m["key"]}|{eid}|{i}'
                if not cur or wsyn.get(key) == cur:
                    row = m["rows"].setdefault(eid, dict(d=[""] * m["n"], st="", rm="", fb="", bal="", sale="", exp=""))
                    row["d"][i] = cur = v; wsyn[key] = v; filled += 1
                else: alert("CONFLICT", f"{d}: dashboard has {cur}, WhatsApp suggests {v}", byid[eid])
    for eid, row in m["rows"].items():
        for i, v in enumerate(row["d"]): cell[eid, str(start + timedelta(i))] = v

gone = lambda e: e.get("doe") and e["doe"] <= str(last)
for e in emps:
    if e.get("cn") == "HO" or not e.get("name") or e.get("elig") in ("No employee", "Store Closed", "Need to Hire"): continue
    per = posts.get(e["id"])
    if str(last - timedelta(NEW_DAYS)) <= e.get("doj", "") <= str(last): alert("NEW JOINER", f'DOJ {e["doj"]}', e)
    if gone(e):
        if per and max(per) > e["doe"]: alert("POSTING AFTER EXIT", f'DOE {e["doe"]}, last post {max(per)}', e)
        continue
    if not per:
        alert("NO SENDER MAPPED", "Add this person in whatsapp_mapping.csv", e); continue
    quiet = (done - date.fromisoformat(max(per))).days
    if quiet >= STOP_DAYS: alert("STOPPED POSTING", f"Last post {max(per)} ({quiet} days)", e); continue
    gap, d = [], done
    while str(d) not in per and cell.get((e["id"], str(d)), "") in ("", "NS") and len(gap) < quiet:
        gap.append(str(d)); d -= timedelta(1)
    if len(gap) >= GAP_DAYS: alert("MISSING DATA", f"No posts {gap[-1]} to {gap[0]} ({len(gap)} days)", e)
for s, m in mapping.items():
    recent = m["last_post"] >= str(last - timedelta(30))
    if m["status"] == "review" and recent:
        alert("UNMAPPED SENDER", f'Last post {m["last_post"]}' + (f', maybe {m["employee"]} ({m["store_code"]})' if m["employee"] else ""), who=s)
    if min(days[s]) >= str(last - timedelta(NEW_DAYS)): alert("NEW SENDER", f"First post {min(days[s])}", who=s)

sales = con.execute("SELECT report_date,sender,store_code,store_name,brand,qty,amount,parse_status FROM sale_reports WHERE report_date BETWEEN ? AND ?",
                    (str(last - timedelta(60)), str(last))).fetchall()
codes = {str(e["code"]) for e in emps}
for code, n in Counter(str(r[2]) for r in sales if r[2] and str(r[2]) not in codes).items():
    alert("UNKNOWN STORE CODE", f"Code {code} appears in {n} sale reports")

def tab(key, name, fields, rows):
    info = att.setdefault("info", {"sheets": [], "n": 0})
    info["sheets"] = [s for s in info["sheets"] if s["key"] != key]
    info["sheets"].append(dict(key=key, name=name, kind="gen", fields=[{"k": k, "l": l} for k, l in fields],
                               rows=[dict({"cn": "LF"}, id=f"{key}{i}", **r) for i, r in enumerate(rows)]))
F = lambda *k: [(x, x.replace("_", " ").title()) for x in k]
alerts.sort(key=lambda x: x["type"])
tab("wa_alerts", "WhatsApp Alerts", F("type", "store_code", "store", "person", "detail"), alerts)
stores = {str(e["code"]): e.get("store", "") for e in emps if e.get("code")}
sale_rows = []
for day, sender, code, store, brand, qty, amount, status in sorted(sales, key=str, reverse=True):
    emp = ok.get(sender, {})          # only senders with status "ok" in the mapping
    code, source = str(code or ""), "message"
    if not code:
        code = str(emp.get("code") or "")
        source = "mapping" if code else "missing"
    sale_rows.append(dict(date=day, sender=sender, store_code=code, store=stores.get(code) or store or "",
                          brand=brand or "", qty="" if qty is None else qty, amount="" if amount is None else amount,
                          status=status, code_from=source, cn=emp.get("cn", "LF")))
tab("wa_sales", "WhatsApp Sales (60 days)",
    F("date", "sender", "store_code", "store", "brand", "qty", "amount", "status", "code_from"), sale_rows)

def write(path, fields, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
write(mapfile, cols, sorted(mapping.values(), key=lambda r: (r["status"] != "review", r["sender"])))
write(out / "alerts.csv", ["type", "store_code", "store", "person", "detail"], alerts)
data["saved"] = datetime.now().isoformat()
result = out / f"store_visit_attendance_{last}.json"
result.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
print(f"Data up to {last} | mapped senders {len(ok)} | cells filled {filled}")
print(dict(Counter(x["type"] for x in alerts))); print("Open in dashboard:", result)
