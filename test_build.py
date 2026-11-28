import re, json, csv, os, shutil, subprocess, sys, tempfile, urllib.error
from datetime import datetime
PRE = None
HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE); sys.path.insert(0, HERE)
PRE = open("triage.json", "rb").read() if os.path.exists("triage.json") else None
H = "id,created_at,channel,route,rider_id,star_rating,message\n"
NODE = shutil.which("node") and os.path.isdir("node_modules/jsdom")
src = list(csv.DictReader(open("feedback.csv", encoding="utf-8-sig")))
def row(i, msg, rid="R-19001", route="MUM-AND-LBS-01", ts="2026-06-23T08:00:00+05:30", stars="3"):
    return csv.writer(__import__("io").StringIO()) and f'{i},{ts},app_feedback,{route},{rid},{stars},"{msg}"\n'
def sandbox(csv_text, triage=None):
    d = tempfile.mkdtemp()
    for f in ("build.py", "schema.py", "llm.py", "template.html"): shutil.copy(f, d)
    open(d + "/feedback.csv", "w", encoding="utf-8", newline="").write(csv_text)
    if triage is not None: json.dump(triage, open(d + "/triage.json", "w"))
    return d
def run(d, cmd="build.py", env=None):
    return subprocess.run([sys.executable, cmd], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
def data(d):
    h = open(d + "/index.html", encoding="utf-8").read()
    return h, json.loads(re.search(r"const D=(\[.*?\]);\nconst PROMPT", h, re.S).group(1))
def page(d, *untick):
    r = subprocess.run(["node", HERE + "/check_page.js", d + "/index.html", *untick], capture_output=True, text=True, encoding="utf-8", errors="replace"); assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)
def built(csv_text, triage=None):
    d = sandbox(csv_text, triage); r = run(d); assert r.returncode == 0, r.stderr; return d
RAW = open("feedback.csv", encoding="utf-8-sig").read()
raw_ids = {r["rider_id"] for r in src if r["rider_id"]}
def no_leak(*texts):
    for t in texts:
        assert not re.search(r"R-1\d{4}", t) and not any(i in t for i in raw_ids), "raw rider id leaked"
GROUP = {"FB-024", "FB-013", "FB-003", "FB-002", "FB-021"}

# 1. Original dataset: exact group, evidence, exclusions, privacy
d = sandbox(open("feedback.csv", encoding="utf-8-sig").read()); r = run(d); assert r.returncode == 0, r.stderr
h, D = data(d); no_leak(h, r.stdout, r.stderr); g = {x["id"]: x for x in D}
pay = [x for x in D if x["tag"] == "payment"]
assert {x["id"] for x in pay} == GROUP, [x["id"] for x in pay]
assert len({x["h"] for x in pay}) == 4 and len({x["route"] for x in pay}) == 2
ts = sorted(datetime.fromisoformat(x["ts"]) for x in pay); assert round((ts[-1] - ts[0]).total_seconds() / 60) == 832
assert sorted(x["sub"] for x in pay) == ["Charged twice"] + ["Pass inactive after payment"] * 4
assert g["FB-013"]["h"] == g["FB-021"]["h"]
assert g["FB-008"]["tag"] == "payment_followup" and "FB-012" not in g
assert [x["message"] for x in src if x["id"] == "FB-012"][0] not in h
assert g["FB-002"]["tok"] is True
assert {i for i, x in g.items() if x["tag"] == "held_safety"} == {"FB-005", "FB-010", "FB-004"}
assert "Powai" in g["FB-005"]["note"] and "Hyderabad" in g["FB-005"]["note"]
assert len(D) == 29 and "1 resolved and excluded" in r.stdout
# mock is content-based: golden labels for the original data, and NO id-specific logic in the code
for f in ("build.py", "template.html"): assert not re.search(r"FB-\d{3}", open(f, encoding="utf-8").read()), f + " has hardcoded ids"
assert {x["id"]: x["tag"] for x in D if x["tag"] in ("sarcasm",)} == {"FB-014": "sarcasm", "FB-030": "sarcasm"}
print("ok 1: original dataset, exact group, FB-008/FB-012 handling, privacy")
# 2. Unseen messages are classified by content, with new ids
d2 = sandbox(H + row("X-1", "I paid for my pass but the app still says it is not active; money was debited", "R-19101") +
             row("X-2", "the driver was texting on his phone while driving fast", "R-19102") + row("X-3", "nice and clean bus", "R-19103"))
assert run(d2).returncode == 0; _, D2 = data(d2); t = {x["id"]: x["tag"] for x in D2}
assert t == {"X-1": "payment", "X-2": "held_safety", "X-3": "routine"}, t
print("ok 2: unseen ids classified by message content")
# 3. Script break-out regression
evil = 'bad </script><script>window.PWNED=1</script> \u2028 <img src=x onerror=window.PWNED=1> &amp; end'
d3 = sandbox(H + f'FB-001,2026-06-23T08:00:00+05:30,app_feedback,MUM-AND-LBS-01,R-19201,3,"{evil}"\n')
assert run(d3).returncode == 0; h3, D3 = data(d3)
assert "</script><script>window.PWNED" not in h3 and "\u2028" not in h3 and h3.count("<script>") == 1
assert D3[0]["msg"] == evil, "message must round-trip unchanged"
if NODE: p = page(d3); assert p["pwned"] is False and p["errors"] == [], p
print("ok 3: </script> payload escaped" + ("; executed in jsdom, no script ran" if NODE else "; (jsdom check skipped)"))
# 4. Placeholder injection regression
ph = "/*DATA*/ /*SRC*/ /*RESOLVED*/ /*REVIEWED*/ /*BUILT*/ /*PROMPT*/"
d4 = sandbox(H + f'FB-001,2026-06-23T08:00:00+05:30,app_feedback,MUM-AND-LBS-01,R-19301,3,"{ph}"\n')
assert run(d4).returncode == 0; assert data(d4)[1][0]["msg"] == ph
print("ok 4: placeholder-looking text is preserved verbatim")
# 5. triage.json validation in build.py: reject, never repair; index.html untouched
ids = [x["id"] for x in src]; good = {i: ["routine", "", False] for i in ids}
def bad(mut, needle):
    t = json.loads(json.dumps(good)); mut(t); d = sandbox(open("feedback.csv", encoding="utf-8-sig").read(), t)
    open(d + "/index.html", "w").write("OLD"); r = run(d)
    assert r.returncode == 1 and needle in r.stderr and "index.html was NOT updated" in r.stderr, (needle, r.stderr)
    assert open(d + "/index.html").read() == "OLD" and not os.path.exists(d + "/index.html.tmp")
bad(lambda t: t.update({"FB-003": ["urgent", "x", False]}), "invalid tag")
bad(lambda t: t.update({"FB-003": ["payment", "x", "false"]}), "flag")
bad(lambda t: t.pop("FB-003"), "missing ids")
bad(lambda t: t.update({"ZZ-9": ["payment", "x", False]}), "unexpected ids")
bad(lambda t: t.update({"FB-003": ["payment", "x"]}), "record must be")
bad(lambda t: t.update({"FB-003": ["payment", 5, False]}), "'why'")
d5 = sandbox(open("feedback.csv", encoding="utf-8-sig").read()); open(d5 + "/triage.json", "w").write("[1,2]"); r = run(d5); assert r.returncode == 1
open(d5 + "/triage.json", "w").write("not json"); r = run(d5); assert r.returncode == 1 and "triage.json is invalid" in r.stderr
# a model that tags FB-002/FB-008 as payments and FB-012 as routine: still same group, FB-012 still excluded
sim = {i: ["routine", "", False] for i in ids}
for i in GROUP | {"FB-008"}: sim[i] = ["payment", "x", False]
d5b = sandbox(open("feedback.csv", encoding="utf-8-sig").read(), sim); assert run(d5b).returncode == 0
_, D5 = data(d5b); assert {x["id"] for x in D5 if x["tag"] == "payment"} == GROUP and "FB-012" not in {x["id"] for x in D5}
print("ok 5: triage.json rejected on invalid tag/flag/missing/unexpected/shape; guards hold")
# 6. Input robustness
def fails(csv_text, needle):
    d = sandbox(csv_text); r = run(d); assert r.returncode == 1 and needle in r.stderr and not os.path.exists(d + "/index.html"), (needle, r.stderr, r.returncode); return d
ok_row = row("FB-001", "hello")
fails(H.replace(",message", "") + "FB-001,2026-06-23T08:00:00+05:30,a,MUM,R-1,3\n", "missing column(s): message")
fails(H, "no data rows")
fails(H + ok_row + ok_row, "duplicate ids: FB-001")
fails(H + row("FB-001", "x", ts="notadate"), "invalid timestamp")
fails(H + row("FB-001", "x", ts="2026-06-23T08:00:00"), "no UTC offset")
fails(H + row("FB-001", "x", stars="9"), "star_rating must be")
fails(H + "FB-001,2026-06-23T08:00:00+05:30\n", "too few columns")
d6 = sandbox("\ufeff" + H + ok_row.replace("R-19001", "")); r = run(d6); assert r.returncode == 0, r.stderr  # BOM + blank rider id
assert data(d6)[1][0]["h"] == "Anonymous"
assert run(sandbox(H + ok_row), "build.py").returncode == 0
d6b = sandbox(H + ok_row); os.remove(d6b + "/feedback.csv"); r = run(d6b); assert r.returncode == 1 and "cannot open feedback.csv" in r.stderr
print("ok 6: BOM, missing column, empty file, duplicate id, bad timestamp/offset/stars, short row, missing file")
# 7. Rule NOT met: clear failure state
d7 = sandbox(H + row("A-1", "money debited but my pass is not active", "R-19401", "KOL-SLT-SEC-02") + row("A-2", "amount deducted, still no pass", "R-19402", "KOL-SLT-SEC-02", "2026-06-23T09:00:00+05:30"))
assert run(d7).returncode == 0
if NODE:
    p = page(d7); assert p["verdict"][0] == "verdict fail" and "NOT met" in p["verdict"][1] and "2 riders (need at least 3)" in p["verdict"][1], p["verdict"]
    assert p["eyebrow"].startswith("Rule not met") and "take to leadership" not in p["eyebrow"].lower() and "not enough to escalate" in p["title"], (p["eyebrow"], p["title"])
    p = page(d7, "A-1", "A-2"); assert p["title"] == "No messages qualify for escalation" and p["verdict"][0] == "verdict fail"
    full = page(built(RAW)); assert full["verdict"][0] == "verdict pass" and full["stats"] == ["5messages", "4different riders", "2routes"]
    assert "13 h 52 min" in full["ev"] and set(full["evidence"]) == GROUP and full["errors"] == [], full
    assert page(built(RAW), "FB-003")["verdict"][0] == "verdict pass"  # 4 riders, 1 spare
    p = page(built(RAW), "FB-003", "FB-002"); assert p["verdict"][0] == "verdict fail"
    assert set(p["subs"]) == {"3 × Pass inactive after payment"} and p["tabs"] == ["Pass inactive after payment"]
    assert "Powai" in " ".join(full["notes"]) and set(full["safety"]) == {"FB-005", "FB-010", "FB-004"} and full["followup"] == ["FB-008"]
    assert "FB-012" not in full["text"] and "seats fine" not in full["text"]
    print("ok 7: page checked in jsdom: pass state, fail state, untick recalculation, no script errors")
else: print("ok 7: (skipped: needs node + jsdom)")
# 8. llm.py: schema validation, missing key, network failure, no partial output
_src = open("llm.py", encoding="utf-8-sig").read()
_missing = [m for m in ("from schema import", "def main", '__name__ == "__main__"', "GEMINI_API_KEY", "generativelanguage.googleapis.com") if m not in _src]
assert not _missing, (f"llm.py is not the packaged version: it is missing {_missing}. Your file has {len(_src.splitlines())} lines and starts with "
    f"{(_src.splitlines() or [''])[0][:70]!r}. Delete it and copy llm.py from the zip (the packaged one supports Gemini and Anthropic). "
    "Replace llm.py, schema.py, build.py and test_build.py together.")
import llm, schema
ids2 = {"FB-001", "FB-002"}; ok = [{"id": "FB-001", "tag": "payment", "why": "w", "flag": False}, {"id": "FB-002", "tag": "routine", "why": "w", "flag": True}]
assert schema.validate(ok, ids2)["FB-002"][2] is True
for b in ([{**ok[0], "flag": "false"}, ok[1]], [{**ok[0], "tag": "urgent"}, ok[1]], [ok[0]], [{k: v for k, v in ok[0].items() if k != "flag"}, ok[1]], {"a": 1}, [ok[0], ok[0]], [ok[0], ok[1], {**ok[1], "id": "FB-9"}], [{**ok[0], "why": None}, ok[1]]):
    try: schema.validate(b, ids2); raise SystemExit("validation accepted bad input")
    except ValueError: pass
env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY")}
d8 = sandbox(open("feedback.csv", encoding="utf-8-sig").read()); r = run(d8, "llm.py", env)
assert r.returncode == 1 and "set GEMINI_API_KEY or ANTHROPIC_API_KEY" in r.stderr and not os.path.exists(d8 + "/triage.json"), \
    f"missing-key check failed: rc={r.returncode} message_present={'set GEMINI_API_KEY or ANTHROPIC_API_KEY' in r.stderr} triage_written={os.path.exists(d8 + '/triage.json')} stderr={r.stderr[-300:]!r}"
cwd = os.getcwd(); os.chdir(d8); os.environ["GEMINI_API_KEY"] = "test-key-not-real"
try:
    llm.call = lambda rows: (_ for _ in ()).throw(urllib.error.URLError("no route to host")); assert llm.main() == 1
    llm.call = lambda rows: "this is not json"; assert llm.main() == 1
    llm.call = lambda rows: json.dumps([{"id": "FB-003", "tag": "payment", "why": "x", "flag": False}]); assert llm.main() == 1
    llm.call = lambda rows: (_ for _ in ()).throw(urllib.error.HTTPError("u", 400, "bad", {}, __import__("io").BytesIO(b'{"error":"bad model"}'))); assert llm.main() == 1
    assert not os.path.exists("triage.json") and not os.path.exists("triage.json.tmp"), "partial output written"
    llm.call = lambda rows: json.dumps([{"id": x["id"], "tag": "routine", "why": "", "flag": False} for x in rows]); assert llm.main() == 0 and os.path.exists("triage.json")
    assert set(json.load(open("triage.json", encoding="utf-8"))) == {x["id"] for x in src}
finally: os.chdir(cwd); os.environ.pop("GEMINI_API_KEY", None)
# 8b. blank keys count as missing; failures never leave partial/temporary output or touch an existing triage.json
for blank in ({"GEMINI_API_KEY": "  "}, {"GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "\t"}):
    r = run(sandbox(RAW), "llm.py", {**env, **blank}); assert r.returncode == 1 and "set GEMINI_API_KEY or ANTHROPIC_API_KEY" in r.stderr, (blank, r.stderr[-200:])
os.environ.update({"GEMINI_API_KEY": " ", "ANTHROPIC_API_KEY": "k2"}); assert llm.credentials() == ("anthropic", "k2")
os.environ.pop("ANTHROPIC_API_KEY"); os.environ.pop("GEMINI_API_KEY")
d8b = sandbox(RAW); cwd = os.getcwd(); os.chdir(d8b); os.environ["GEMINI_API_KEY"] = "test-key-not-real"; real_replace = os.replace
try:
    open("triage.json", "w").write('{"previous": "good run"}'); llm.call = lambda rows: (_ for _ in ()).throw(urllib.error.URLError("down"))
    assert llm.main() == 1 and open("triage.json").read() == '{"previous": "good run"}', "failed run must not touch an existing triage.json"
    os.remove("triage.json"); llm.call = lambda rows: json.dumps([{"id": x["id"], "tag": "routine", "why": "", "flag": False} for x in rows])
    def boom(a, b): raise OSError("disk full")
    os.replace = boom; assert llm.main() == 1; os.replace = real_replace
    assert not os.path.exists("triage.json") and not os.path.exists("triage.json.tmp"), "write failure left output behind"
finally: os.replace = real_replace; os.chdir(cwd); os.environ.pop("GEMINI_API_KEY", None)
# 8c. Live request shape for BOTH providers with urlopen stubbed: right endpoint + key header, only id+message sent, key never leaked
import importlib, io, contextlib
saved_env = dict(os.environ); real_open = urllib.request.urlopen; cwd = os.getcwd()
all_ok = json.dumps([{"id": x["id"], "tag": "routine", "why": "", "flag": False} for x in src])
try:
    os.chdir(sandbox(RAW))
    for prov, key_env, reply, url, hdr, model in (
        ("gemini", "GEMINI_API_KEY", {"candidates": [{"content": {"parts": [{"text": all_ok}]}}]}, "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent", "x-goog-api-key", "gemini-3.6-flash"),
        ("anthropic", "ANTHROPIC_API_KEY", {"content": [{"text": all_ok}]}, "https://api.anthropic.com/v1/messages", "x-api-key", "claude-test")):
        for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "MODEL"): os.environ.pop(k, None)
        os.environ[key_env] = "SECRET-KEY-123"; os.environ["MODEL"] = model
        seen = []; urllib.request.urlopen = lambda req, timeout=None: (seen.append(req), io.BytesIO(json.dumps(reply).encode()))[1]
        importlib.reload(llm); out, er = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(er): rc = llm.main()
        assert rc == 0 and len(seen) == 1, (prov, rc, er.getvalue())
        req = seen[0]; hd = {k.lower(): v for k, v in req.header_items()}; body = req.data.decode()
        assert req.full_url == url, (prov, req.full_url); assert hd[hdr] == "SECRET-KEY-123", prov
        assert "rider_id" not in body and not any(i in body for i in raw_ids), prov + ": rider ids must never be sent"
        assert all(x["id"] in body for x in src), prov + ": every message id should be sent"
        assert "SECRET-KEY-123" not in out.getvalue() + er.getvalue() + open("triage.json", encoding="utf-8").read(), prov + ": key leaked"
        assert set(json.load(open("triage.json", encoding="utf-8"))) == {x["id"] for x in src}; os.remove("triage.json")
finally:
    urllib.request.urlopen = real_open; os.chdir(cwd); os.environ.clear(); os.environ.update(saved_env); importlib.reload(llm)
print("ok 8c: Gemini and Anthropic request shape correct (stubbed): endpoint, key header, no rider ids, key not leaked")
print("ok 8: llm.py schema, missing key, network/HTTP failure, bad reply -> no partial output (API calls stubbed, not live)")
# 9. Reproducible: two clean builds identical apart from the generated-at time
def norm(d): return re.sub(r"\d{2} \w{3} \d{4}, \d{2}:\d{2} IST", "T", open(d + "/index.html", encoding="utf-8").read())
a, b = sandbox(open("feedback.csv", encoding="utf-8-sig").read()), sandbox(open("feedback.csv", encoding="utf-8-sig").read()); run(a); run(b); assert norm(a) == norm(b)
print("ok 9: reproducible build")
# 10. Integration: build.py validates triage.json on its own, with no live-LLM module present and no API call.
import ast
imp = [n for n in ast.walk(ast.parse(open("build.py").read())) if isinstance(n, ast.ImportFrom)]
assert [n.module for n in imp] == ["schema"], "build.py must import shared validation from schema.py only"
assert {a.name for a in imp[0].names} >= {"validate_triage", "TOKEN", "PROMPT"} and all(hasattr(schema, a.name) for a in imp[0].names)
assert "def validate_triage" not in open("llm.py").read() and "def validate_triage" not in open("build.py").read(), "validation must live in one place"
d10 = sandbox(RAW, {i: ["routine", "", False] for i in ids}); os.remove(d10 + "/llm.py")
assert run(d10).returncode == 0, "build must not need llm.py"
open(d10 + "/triage.json", "w").write(json.dumps({**{i: ["routine", "", False] for i in ids}, "FB-003": ["urgent", "x", False]}))
r = run(d10); assert r.returncode == 1 and "invalid tag" in r.stderr
stale = sandbox(RAW); open(stale + "/llm.py", "w").write("# old standalone script, no schema functions\n"); assert run(stale).returncode == 0
print("ok 10: build.py imports only schema.py, validates triage.json without llm.py, one copy of the validation")
assert (open("triage.json", "rb").read() if os.path.exists("triage.json") else None) == PRE, "the test run changed triage.json in the project folder"
print("all checks passed")
