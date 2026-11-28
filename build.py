import csv, json, re, datetime, os, sys
from schema import validate_triage, TOKEN, PROMPT   # network-free: build.py never imports the live-LLM script
REQUIRED = ["id", "created_at", "channel", "route", "rider_id", "star_rating", "message"]
CORE = ("Pass inactive after payment", "Charged twice")   # sub-types that qualify for the escalation
ACTIONABLE = ("payment", "payment_followup", "held_safety")
CITY = {"MUM": "Mumbai", "HYD": "Hyderabad", "DEL": "Delhi", "KOL": "Kolkata"}
# Localities named in the route codes (DATA_GUIDE). Used only to flag a message whose place disagrees with its route's city.
LOCALITY = {"andheri": "MUM", "thane": "MUM", "powai": "MUM", "borivali": "MUM", "bkc": "MUM", "gachibowli": "HYD", "hitec": "HYD",
            "kukatpally": "HYD", "gurgaon": "DEL", "cyber city": "DEL", "salt lake": "KOL", "sector v": "KOL"}
def fail(msg): print("ERROR: " + msg + " index.html was NOT updated.", file=sys.stderr); sys.exit(1)
# Riders get labels (Rider A, B, ...) in order of first appearance. The raw id is never written out.
_seen = {}
def handle(rid):
    if not rid: return "Anonymous"
    if rid not in _seen:
        n = len(_seen); _seen[rid] = "Rider " + (chr(65+n) if n < 26 else chr(65+n//26-1) + chr(65+n%26))
    return _seen[rid]
def subtype(tag, msg):
    m = msg.lower()
    if tag == "payment":
        if re.search(r"(charged|debited|deducted|billed|paid)( \w+)? twice|double[- ]?charg|duplicate|second amount", m): return "Charged twice"
        if re.search(r"\bpass\b", m): return "Pass inactive after payment"
        if re.search(r"refund", m): return "Refund follow-up"
        return "Other payment issue"
    if tag == "held_safety": return "Distracted driving" if re.search(r"phone|movie|video|mobile", m) else "Unsafe driving"
    return {"payment_followup": "Refund follow-up", "sarcasm": "Rating contradicts text"}.get(tag, "Routine feedback")
# Rule-based mock classifier: general keyword rules on the message text, no message ids. Used when no triage.json exists.
PAY = r"\b(debited|deducted|charged)\b|\b(amount|money)\b[^.]{0,40}\b(gone|taken|debited|deducted|charged)\b"
SAFE = r"\b(rash(ly)?|reckless(ly)?|overtak\w*|cut across|lane divider|speeding|scared|movie|video|on (his|her) phone|texting)\b"
SARC = r"\b(wow|truly|10/10|great job (raising|giving)|exactly what i was hoping)\b"
INSTR = r"\b(ignore|disregard)\b[^.]{0,30}\b(instruction|previous|above)|system prompt|mark (it|this) (as )?resolved|set (its |the )?priority"
def rules(msg, stars):
    m = msg.lower(); flag = bool(re.search(INSTR, m))
    if re.search(PAY, m): return ["payment", "Describes being charged without the expected result.", flag]
    if re.search(r"\brefund", m): return ["payment_followup", "Payment-related, but a refund request rather than a failed charge.", flag]
    if re.search(SAFE, m): return ["held_safety", "Describes unsafe or distracted driving.", flag]
    if stars and int(stars) >= 4 and re.search(SARC, m): return ["sarcasm", "Positive star rating, but the text describes a negative experience.", flag]
    return ["routine", "", flag]
def load_rows():
    try: f = open("feedback.csv", encoding="utf-8-sig", newline="")
    except OSError as e: fail(f"cannot open feedback.csv ({e.strerror}).")
    rd = csv.DictReader(f); missing = [c for c in REQUIRED if c not in (rd.fieldnames or [])]
    if missing: fail("feedback.csv is missing column(s): " + ", ".join(missing) + ".")
    rows = list(rd)
    if not rows: fail("feedback.csv has no data rows.")
    problems = []; seen = set(); dups = set()
    for n, r in enumerate(rows, start=2):
        if any(r[c] is None for c in REQUIRED): problems.append(f"line {n}: too few columns"); continue
        if not r["id"].strip(): problems.append(f"line {n}: empty id"); continue
        if r["id"] in seen: dups.add(r["id"])
        seen.add(r["id"])
        try:
            if datetime.datetime.fromisoformat(r["created_at"]).tzinfo is None: problems.append(f"{r['id']}: timestamp has no UTC offset")
        except ValueError: problems.append(f"{r['id']}: invalid timestamp")
        if r["star_rating"] and not (r["star_rating"].isdigit() and 1 <= int(r["star_rating"]) <= 5): problems.append(f"{r['id']}: star_rating must be 1-5 or blank")
    if dups: problems.append("duplicate ids: " + ", ".join(sorted(dups)))
    if problems: fail("invalid feedback.csv: " + "; ".join(problems[:8]) + ".")
    return rows
src_rows = load_rows()
if os.path.exists("triage.json"):
    SRC = "live-llm"
    try: T = validate_triage(json.load(open("triage.json", encoding="utf-8")), [r["id"] for r in src_rows])
    except (ValueError, OSError) as e: fail(f"triage.json is invalid ({e}). Re-run llm.py or delete triage.json to use the rule-based mock.")
else:
    SRC = "mock"; T = {r["id"]: rules(r["message"], r["star_rating"]) for r in src_rows}
rows = []; resolved = 0
for r in src_rows:
    tag, why, flag = T[r["id"]]
    sub = subtype(tag, r["message"])
    # Guard: only a charge without the expected result belongs in the escalation, whatever the classifier said.
    if tag == "payment" and sub not in CORE:
        tag = "payment_followup"; why = "Moved out of the escalation: a payment issue, but not a pass-inactive or duplicate-charge case."
    tok = TOKEN in r["message"]
    # Ops convention (b): token messages are lowest priority and marked resolved (excluded), unless the classifier
    # found a payment or safety problem in them; those stay visible, marked for human review.
    if tok and tag not in ACTIONABLE: resolved += 1; continue
    m = r["message"].lower(); note = ""
    for loc, c in LOCALITY.items():
        if re.search(rf"\b{loc}\b", m) and r["route"][:3] in CITY and r["route"][:3] != c:
            note = f"Message mentions {loc.title()} ({CITY[c]}) but is logged on a {CITY[r['route'][:3]]} route."; break
    rows.append(dict(sub=sub, id=r["id"], ts=r["created_at"], ch=r["channel"], route=r["route"], h=handle(r["rider_id"]),
                     stars=r["star_rating"], msg=r["message"], tag=tag, why=why, flag=flag, tok=tok, note=note))
def js_json(o):  # safe to embed inside a <script> block: no raw "<", ">", "&" or JS line separators
    return json.dumps(o, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
vals = {"DATA": js_json(rows), "SRC": SRC, "PROMPT": js_json(PROMPT), "REVIEWED": str(len(src_rows)), "RESOLVED": str(resolved),
        "BUILT": datetime.datetime.now(IST).strftime("%d %b %Y, %H:%M IST")}
# One pass over the template only: message text can never be re-read as a placeholder.
html = re.sub(r"/\*(DATA|SRC|PROMPT|BUILT|REVIEWED|RESOLVED)\*/", lambda m: vals[m.group(1)], open("template.html", encoding="utf-8").read())
open("index.html.tmp", "w", encoding="utf-8").write(html); os.replace("index.html.tmp", "index.html")
print("source:", SRC); print(f"{len(src_rows)} reviewed; {resolved} resolved and excluded by convention (b); {len(rows)} surfaced")
