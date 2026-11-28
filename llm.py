"""Optional live classification (Gemini or Anthropic). The schema and validation live in schema.py. PowerShell:
  $env:GEMINI_API_KEY="..."   (or ANTHROPIC_API_KEY)   ; python llm.py ; python build.py
Sends only id + message text, never rider_id. The reply is strictly validated; on any problem nothing is written.
Standard library only."""
import csv, json, os, sys, urllib.request, urllib.error
from schema import PROMPT, parse, validate
def credentials():
    """(provider, key) from the environment, ignoring blank values; Gemini first. None if neither is set."""
    for name, prov in (("GEMINI_API_KEY", "gemini"), ("ANTHROPIC_API_KEY", "anthropic")):
        k = os.environ.get(name, "").strip()
        if k: return prov, k
    return None
def call(rows):
    payload = json.dumps(rows, ensure_ascii=False)
    prov, key = credentials()
    if prov == "gemini":
        model = os.environ.get("MODEL", "gemini-2.5-flash")
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", method="POST",
            headers={"x-goog-api-key": key, "content-type": "application/json"},
            data=json.dumps({"systemInstruction": {"parts": [{"text": PROMPT}]}, "contents": [{"role": "user", "parts": [{"text": payload}]}],
                             "generationConfig": {"responseMimeType": "application/json"}}).encode())
        return json.load(urllib.request.urlopen(req, timeout=90))["candidates"][0]["content"]["parts"][0]["text"]
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", method="POST",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
        data=json.dumps({"model": os.environ.get("MODEL", "claude-sonnet-5-5"), "max_tokens": 4000, "system": PROMPT,
                         "messages": [{"role": "user", "content": payload}]}).encode())
    return json.load(urllib.request.urlopen(req, timeout=90))["content"][0]["text"]
def err(msg): print("ERROR: " + msg + " Nothing was written; any existing triage.json is unchanged.", file=sys.stderr); return 1
def main():
    if credentials() is None:
        return err("set GEMINI_API_KEY or ANTHROPIC_API_KEY first (blank values do not count).")
    try: rows = [{"id": r["id"], "message": r["message"]} for r in csv.DictReader(open("feedback.csv", encoding="utf-8-sig", newline=""))]
    except (OSError, KeyError) as e: return err(f"cannot read feedback.csv with id and message columns ({e}).")
    try: txt = call(rows)
    except urllib.error.HTTPError as e: return err(f"the API returned HTTP {e.code}: {e.read().decode(errors='replace')[:300]}.")
    except (urllib.error.URLError, TimeoutError, OSError) as e: return err(f"network failure ({e}).")
    except (KeyError, IndexError, TypeError, ValueError) as e: return err(f"unexpected API response shape ({type(e).__name__}).")
    try: res = validate(parse(txt), {r["id"] for r in rows})
    except ValueError as e: return err(f"model reply rejected: {e}.")
    tmp = "triage.json.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f: json.dump(res, f, ensure_ascii=False, indent=1)
        os.replace(tmp, "triage.json")
    except (OSError, TypeError, ValueError) as e:
        try: os.remove(tmp)
        except OSError: pass
        return err(f"could not write triage.json ({e}).")
    print("wrote triage.json", len(res)); return 0
if __name__ == "__main__": sys.exit(main())
