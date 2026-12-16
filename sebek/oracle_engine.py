import json, re, datetime
from pathlib import Path
from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse, JSONResponse

ORACLE_DIR = Path("/opt/sovereign-stack/directives/oracle")
DECK_PATH = ORACLE_DIR / "oracle-deck.json"
DEFAULT_BIRTH = "1978-08-07"
router = APIRouter()

def fnv1a_32(s: str) -> int:
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h

def parse_birth(text: str) -> str:
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text or "")
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})[/\-,\s]+(\d{1,2})[/\-,\s]+(\d{4})", text or "")
    if m:
        return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    return DEFAULT_BIRTH

def suit_key(suit: str) -> str:
    s = (suit or "").lower()
    if "success" in s: return "Success"
    if "failure" in s: return "Failure"
    return "Timing"

def compute_spread(birth_iso: str, date_iso: str = None) -> dict:
    deck = json.loads(DECK_PATH.read_text(encoding="utf-8"))
    today_iso = date_iso or datetime.date.today().isoformat()
    sphere = sum(int(c) for c in birth_iso.replace("-", "")) % 11
    sigs = deck.get("significators_paut_neteru", [])
    sig = next((s for s in sigs if int(s.get("sphere", -1)) == sphere), sigs[0])
    cards = deck.get("metutu_70", [])
    i1 = fnv1a_32(f"{birth_iso}|{today_iso}|METUT_1") % len(cards)
    i2 = fnv1a_32(f"{birth_iso}|{today_iso}|METUT_2") % len(cards)
    if i2 == i1 and len(cards) > 1:
        i2 = (i1 + 1) % len(cards)
    c1, c2 = cards[i1], cards[i2]
    ckey = f"{suit_key(c1.get('suit'))} + {suit_key(c2.get('suit'))}"
    combo = deck.get("combination_rules", {}).get(ckey, "")
    return {"birth": birth_iso, "date": today_iso, "significator": sig, "card1": c1, "card2": c2, "comboKey": ckey, "comboRule": combo}

def format_oracle_markdown(sp: dict, question: str = "") -> str:
    sig, c1, c2 = sp["significator"], sp["card1"], sp["card2"]
    return (
        f"**DAILY METU NETER ALIGNMENT · {sp['date']} · NATAL SEED {sp['birth']}**\n\n"
        f"### Natal Significator: Sphere {sig['sphere']} · {sig['neter']} ({sig['title']})\n"
        f"> *“{sig['hekau']}”*\n\n"
        f"{sig['natal_baseline']}\n\n"
        f"- **METUT I ({c1['code']} · {c1['suit']}):** **{c1['name']} ({c1['neter']})** — {c1['condition']} *Directive:* {c1['directive']}\n"
        f"- **METUT II ({c2['code']} · {c2['suit']}):** **{c2['name']} ({c2['neter']})** — {c2['condition']} *Directive:* {c2['directive']}\n\n"
        f"**Combined Metutu Synthesis ({sp['comboKey']}):** {sp['comboRule']}"
    )

def try_oracle_fast_route(model: str, query: str):
    if model != "sebek-oracle":
        return None
    sp = compute_spread(parse_birth(query))
    return format_oracle_markdown(sp, query)

@router.get("/oracle/{filename}")
async def serve_oracle_asset(filename: str):
    target = (ORACLE_DIR / filename).resolve()
    if ORACLE_DIR.resolve() not in target.parents or not target.exists():
        return JSONResponse({"error": "Not found"}, status_code=404)
    return FileResponse(target, headers={"Cache-Control": "public, max-age=300"})

@router.post("/v1/oracle/read")
async def oracle_read_endpoint(request: Request):
    body = await request.json() if await request.body() else {}
    raw_birth = body.get("birthdate") or request.cookies.get("rfd_oracle_birth") or DEFAULT_BIRTH
    birth_iso = parse_birth(raw_birth)
    sp = compute_spread(birth_iso, body.get("date"))
    resp = JSONResponse({"ok": True, "reading": sp})
    resp.set_cookie("rfd_oracle_birth", birth_iso, max_age=31536000, path="/", domain=".redfeatherdynasty.com", samesite="lax", secure=True)
    return resp
