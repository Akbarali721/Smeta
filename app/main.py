"""Smeta veb-sayti: Excel materiallar ro'yxatidan smeta va tijorat taklifi (KP)."""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote, urlparse

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import auth, db, plans
from .i18n import COOKIE, LANGS, lang_of, tr
from .services.smeta_audit import MAX_BYTES as AUDIT_MAX_BYTES, AuditError, audit_estimate, build_corrected
from .domain.calculator import calculate, client_price
from .domain.models import money
from .domain.norms import DEFAULT_MARKUP, DEFAULT_REGION, brigade_quote, NORMS, NORMS_BY_CODE, RATES_PERIOD, REGION_RATES, calculate_work
from .domain.words import amount_in_words
from .services.excel_reader import ExcelError, lines_template, parse_decimal, prices_template, read_lines, read_prices
from .services.exporters import SOURCE_LABELS, build_estimate_xlsx
from .services.price_book import PriceBook

APP_DIR = Path(__file__).resolve().parent
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
STATUS_LABELS = {"draft": "Qoralama", "calculated": "Hisoblangan", "approved": "Tasdiqlangan"}

@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    with db.connect() as con:
        auth.init(con)
    yield


app = FastAPI(title="Narxon", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
ROLE_LABELS = {"prorab": "Prorab / brigadir", "pto": "PTO / smetachi", "rahbar": "Rahbar (firma egasi)"}
ROLE_HINTS = {
    "prorab": "Ish narxini ShNK bo'yicha hisoblash, brigada narxini tekshirish",
    "pto": "Smetani tekshirish va tuzatish, smeta va KP tayyorlash",
    "rahbar": "Barcha bo'limlar va xodimlarni boshqarish",
}


def _admin(request: Request) -> bool:
    user = getattr(request.state, "user", None)
    return bool(user) and plans.is_admin(user["username"])


def _pro(request: Request) -> bool:
    """Firmaning pullik tarifi faolmi (sayt egasiga hamma narsa ochiq)."""
    user = getattr(request.state, "user", None)
    return bool(user) and (_admin(request) or plans.is_active(user["plan"] or "free", user["plan_until"] or ""))


def _i18n_context(request: Request) -> dict:
    lang = lang_of(request)
    return {"lang": lang, "_": lambda text: tr(text, lang), "norm_name": lambda n: n.title(lang),
            "user": getattr(request.state, "user", None),
            "ROLE_LABELS": ROLE_LABELS, "ROLE_HINTS": ROLE_HINTS,
            "pro": _pro(request), "admin": _admin(request), "plans": plans,
            "can": lambda path: bool(getattr(request.state, "user", None)) and allowed(request.state.user["role"], path),
            "translate_params": lambda params: {k: tr(v, lang) if isinstance(v, str) else v for k, v in params.items()}}


templates = Jinja2Templates(directory=APP_DIR / "templates", context_processors=[_i18n_context])


def fmt_money(value) -> str:
    if value is None:
        return "—"
    q = Decimal(value).quantize(Decimal("0.01"))
    whole, frac = f"{q:.2f}".split(".")
    sign = "-" if whole.startswith("-") else ""
    whole = whole.lstrip("-")
    groups = []
    while whole:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    return f"{sign}{' '.join(groups)},{frac}"


def fmt_qty(value) -> str:
    text = format(Decimal(value).normalize(), "f")
    return text.replace(".", ",")


def fmt_sum(value) -> str:
    """Butun so'm: 39000 -> 39 000."""
    return f"{int(Decimal(value)):,}".replace(",", " ")


templates.env.filters["money"] = fmt_money
templates.env.filters["sum0"] = fmt_sum
templates.env.filters["qty"] = fmt_qty
templates.env.globals["STATUS_LABELS"] = STATUS_LABELS
templates.env.globals["SOURCE_LABELS"] = SOURCE_LABELS


def _download(data: bytes, filename: str) -> Response:
    return Response(data, media_type=XLSX, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"})


def _cid(request: Request) -> int:
    return request.state.user["company_id"]


def _load(con, request: Request, estimate_id: int):
    estimate = db.get_estimate(con, _cid(request), estimate_id)
    if not estimate:
        raise HTTPException(404, "Smeta topilmadi")
    lines = db.estimate_lines(con, estimate_id)
    rates = db.estimate_rates(estimate)
    return estimate, lines, rates, calculate(lines, rates)


# --- Bosh sahifa va smeta yaratish -------------------------------------------

@app.get("/smetalar", response_class=HTMLResponse)
def index(request: Request):
    with db.connect() as con:
        return templates.TemplateResponse(request, "index.html", {
            "estimates": db.list_estimates(con, _cid(request)),
            "price_count": len(db.active_prices(con, _cid(request))),
            "errors": [], "object_name": "",
        })


@app.get("/shablon/materiallar.xlsx")
def download_lines_template():
    return _download(lines_template(), "materiallar_shablon.xlsx")


@app.get("/shablon/narxlar.xlsx")
def download_prices_template():
    return _download(prices_template(), "narxlar_shablon.xlsx")


@app.post("/smeta", response_class=HTMLResponse)
async def create_estimate(request: Request, object_name: str = Form(...), file: UploadFile = File(...)):
    data = await file.read()
    try:
        lines, errors = read_lines(data)
    except ExcelError as exc:
        lines, errors = [], [str(exc)]
    with db.connect() as con:
        if errors:
            return templates.TemplateResponse(request, "index.html", {
                "estimates": db.list_estimates(con, _cid(request)),
                "price_count": len(db.active_prices(con, _cid(request))),
                "errors": errors, "object_name": object_name,
            }, status_code=400)
        priced = PriceBook(db.price_items(con, _cid(request))).price_lines(lines)
        rates = db.current_rates(con, _cid(request))
        totals = calculate(priced, rates)
        estimate_id = db.create_estimate(con, _cid(request), object_name.strip() or "Nomsiz obyekt", priced, rates, totals.status)
    return RedirectResponse(f"/smeta/{estimate_id}", status_code=303)


@app.get("/smeta/{estimate_id}", response_class=HTMLResponse)
def show_estimate(request: Request, estimate_id: int):
    with db.connect() as con:
        estimate, lines, rates, totals = _load(con, request, estimate_id)
        return templates.TemplateResponse(request, "estimate.html", {
            "e": estimate, "lines": lines, "rates": rates, "t": totals,
            "words": amount_in_words(totals.total, lang_of(request)),
        })


@app.post("/smeta/{estimate_id}/narxlar")
async def update_prices(request: Request, estimate_id: int):
    form = await request.form()
    with db.connect() as con:
        estimate, lines, rates, _ = _load(con, request, estimate_id)
        if estimate["status"] == "approved":
            raise HTTPException(400, "Tasdiqlangan smetani o'zgartirib bo'lmaydi")
        ids = {line.id for line in lines}
        for key, value in form.items():
            if not key.startswith("price_") or not str(value).strip():
                continue
            line_id = int(key.removeprefix("price_"))
            price = parse_decimal(value)
            if line_id in ids and price is not None and price >= 0:
                db.set_line_price(con, estimate_id, line_id, price)
        new_totals = calculate(db.estimate_lines(con, estimate_id), rates)
        db.set_status(con, estimate_id, new_totals.status)
    return RedirectResponse(f"/smeta/{estimate_id}", status_code=303)


@app.post("/smeta/{estimate_id}/tasdiqlash")
def approve(request: Request, estimate_id: int):
    with db.connect() as con:
        estimate, _, _, totals = _load(con, request, estimate_id)
        if totals.status != "calculated":
            raise HTTPException(400, "Avval barcha narxlarni kiriting")
        db.set_status(con, estimate_id, "approved")
    return RedirectResponse(f"/smeta/{estimate_id}", status_code=303)


@app.post("/smeta/{estimate_id}/nusxa")
def copy_estimate(request: Request, estimate_id: int):
    with db.connect() as con:
        estimate, lines, rates, totals = _load(con, request, estimate_id)
        new_id = db.create_estimate(con, _cid(request), estimate["object_name"] + " (nusxa)", lines, rates, totals.status)
    return RedirectResponse(f"/smeta/{new_id}", status_code=303)


@app.get("/smeta/{estimate_id}/smeta.xlsx")
def download_estimate(estimate_id: int, request: Request):
    with db.connect() as con:
        estimate, lines, rates, totals = _load(con, request, estimate_id)
        data = build_estimate_xlsx(estimate, db.get_settings(con, _cid(request)), lines, totals, rates, lang_of(request))
    return _download(data, f"smeta_{estimate_id}.xlsx")


# --- Tijorat taklifi (KP) -------------------------------------------------

@app.get("/smeta/{estimate_id}/kp", response_class=HTMLResponse)
def commercial_offer(request: Request, estimate_id: int, client: str = "", days: int = 15,
                     payment: str = "", delivery: str = ""):
    with db.connect() as con:
        estimate, lines, rates, totals = _load(con, request, estimate_id)
        settings = db.get_settings(con, _cid(request))
    if not client:
        return templates.TemplateResponse(request, "kp_form.html", {"e": estimate, "t": totals})
    if totals.status == "draft":
        raise HTTPException(400, "Narxi topilmagan materiallar bor: avval smetani to'ldiring")
    kp_lines = []
    subtotal = Decimal(0)
    for line in lines:
        price = client_price(line.price, rates)
        amount = money(line.qty * price)
        subtotal += amount
        kp_lines.append({"name": line.name, "unit": line.unit, "qty": line.qty, "price": price, "amount": amount})
    vat = money(subtotal * rates.vat_pct / 100)
    total = (subtotal + vat).quantize(Decimal("1"))
    today = date.today()
    return templates.TemplateResponse(request, "kp.html", {
        "e": estimate, "s": settings, "client": client, "lines": kp_lines, "subtotal": subtotal,
        "vat": vat, "vat_pct": rates.vat_pct, "total": total, "words": amount_in_words(total, lang_of(request)),
        "today": today.strftime("%d.%m.%Y"), "valid_until": (today + timedelta(days=days)).strftime("%d.%m.%Y"),
        "payment": payment, "delivery": delivery,
    })


# --- Login ------------------------------------------------------------------

PUBLIC_PREFIXES = ("/kirish", "/royxat", "/sozlash", "/static/", "/til/")
PUBLIC_PATHS = ("/", "/shnk", "/tariflar")     # bepul, login so'ralmaydi
# Qaysi bo'lim qaysi rollarga ochiq (qolganlari — hammaga)
ROLE_PATHS = (
    ("/tekshirish", ("pto", "rahbar")),
    ("/smetalar", ("pto", "rahbar")),
    ("/smeta", ("pto", "rahbar")),
    ("/shablon", ("pto", "rahbar")),
    ("/narxlar", ("pto", "rahbar")),
    ("/xodimlar", ("rahbar",)),
)
throttle = auth.LoginThrottle()
signup_throttle = auth.LoginThrottle(limit=5, window=3600)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def _safe_next(target: str) -> str:
    return target if target.startswith("/") and not target.startswith("//") and "\\" not in target else "/"


def _login_response(request: Request, user_id: int, target: str) -> RedirectResponse:
    with db.connect() as con:
        token = auth.make_session(con, user_id)
    target = _safe_next(target)
    response = RedirectResponse("/shnk" if target == "/" else target, status_code=303)
    response.set_cookie(auth.SESSION_COOKIE, token, max_age=auth.SESSION_DAYS * 24 * 3600,
                        httponly=True, samesite="lax", secure=_is_https(request))
    return response


def allowed(role: str, path: str) -> bool:
    for prefix, roles in ROLE_PATHS:
        if path == prefix or path.startswith(prefix + "/") or path.startswith(prefix + "."):
            return role in roles
    return True


@app.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    request.state.user = None
    with db.connect() as con:
        user_id = auth.read_session(con, request.cookies.get(auth.SESSION_COOKIE))
        if user_id:
            request.state.user = auth.get_user(con, user_id)
    public = path.startswith(PUBLIC_PREFIXES) or path in PUBLIC_PATHS
    if not public and request.state.user is None:
        target = path + (("?" + request.url.query) if request.url.query else "")
        return RedirectResponse("/kirish?next=" + quote(target, safe=""), status_code=303)
    if not public and not allowed(request.state.user["role"], path):
        return RedirectResponse("/shnk", status_code=303)
    if not public and plans.needs_plan(request.method, path) and not _pro(request):
        return RedirectResponse("/tariflar?kerak=1", status_code=303)
    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    return response


@app.get("/sozlash")
def old_setup_page():
    return RedirectResponse("/royxat", status_code=303)


@app.get("/royxat", response_class=HTMLResponse)
def signup_page(request: Request):
    return templates.TemplateResponse(request, "signup.html", {"errors": [], "f": {"role": "pto"}, "roles": db.ROLES})


@app.post("/royxat", response_class=HTMLResponse)
def signup_submit(request: Request, company: str = Form(""), full_name: str = Form(""), role: str = Form("pto"),
                  username: str = Form(""), password: str = Form(""), password2: str = Form("")):
    f = {"company": company, "full_name": full_name, "role": role, "username": username}
    ip = _client_ip(request)
    problem = None
    if signup_throttle.blocked(ip):
        problem = "Juda ko'p urinish. 10 daqiqadan keyin qayta urinib ko'ring."
    elif not company.strip() or len(company.strip()) > 120:
        problem = "Firma nomini kiriting"
    elif role not in db.ROLES:
        problem = "Rol noto'g'ri tanlangan"
    else:
        problem = auth.password_problem(username, password, password2)
    with db.connect() as con:
        if not problem and (auth.username_taken(con, username) or plans.is_admin(username.strip())):
            problem = "Bu login band, boshqasini tanlang"
        if problem:
            return templates.TemplateResponse(request, "signup.html", {
                "errors": [problem], "f": f, "roles": db.ROLES}, status_code=400)
        company_id = db.create_company(con, company)
        user_id = auth.create_user(con, username, password, db._now(), company_id, role, full_name)
    signup_throttle.fail(ip)          # bitta IP dan soatiga 5 tadan ko'p ro'yxat bo'lmasin
    return _login_response(request, user_id, "/tekshirish" if role == "pto" else "/shnk")


@app.get("/kirish", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/"):
    return templates.TemplateResponse(request, "login.html", {
        "mode": "login", "errors": [], "username": "", "next": _safe_next(next)})


@app.post("/kirish", response_class=HTMLResponse)
def login_submit(request: Request, username: str = Form(""), password: str = Form(""), next: str = Form("/")):
    ip = _client_ip(request)
    ctx = {"mode": "login", "username": username, "next": _safe_next(next)}
    if throttle.blocked(ip):
        return templates.TemplateResponse(request, "login.html", {
            **ctx, "errors": ["Juda ko'p urinish. 10 daqiqadan keyin qayta urinib ko'ring."]}, status_code=429)
    with db.connect() as con:
        user_id = auth.authenticate(con, username, password)
    if user_id is None:
        throttle.fail(ip)
        return templates.TemplateResponse(request, "login.html", {
            **ctx, "errors": ["Login yoki parol noto'g'ri"]}, status_code=401)
    throttle.reset(ip)
    return _login_response(request, user_id, next)


@app.post("/chiqish")
def logout():
    response = RedirectResponse("/kirish", status_code=303)
    response.delete_cookie(auth.SESSION_COOKIE)
    return response


@app.post("/parol", response_class=HTMLResponse)
def change_password(request: Request, current: str = Form(""), password: str = Form(""), password2: str = Form("")):
    user = request.state.user
    with db.connect() as con:
        ok = auth.authenticate(con, user["username"], current) == user["id"]
        problem = None if ok else "Joriy parol noto'g'ri"
        problem = problem or auth.password_problem(user["username"], password, password2)
        if problem:
            return templates.TemplateResponse(request, "settings.html", {
                **_settings_ctx(con, request), "saved": 0, "errors": [problem]}, status_code=400)
        auth.set_password(con, user["id"], password)
    return _login_response(request, user["id"], "/sozlamalar?pw=1")


# --- Til ---------------------------------------------------------------------

@app.get("/til/{lang}")
def set_language(lang: str, request: Request):
    if lang not in LANGS:
        raise HTTPException(404)
    back = urlparse(request.headers.get("referer", "/"))
    target = back.path or "/"
    if back.query:
        target += "?" + back.query
    if not target.startswith("/") or target.startswith("//"):
        target = "/"
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(COOKIE, lang, max_age=365 * 24 * 3600, samesite="lax")
    return response


# --- ShNK kalkulyator ------------------------------------------------------

def _finite(d):
    return d if d is not None and d.is_finite() else None


@app.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    if "code" in request.query_params:          # eski kalkulyator havolalari
        return RedirectResponse("/shnk?" + request.url.query, status_code=307)
    return templates.TemplateResponse(request, "home.html", {
        "contact": plans.contact(), "norm_count": len(NORMS), "region_count": len(REGION_RATES) - 1,
        "period": RATES_PERIOD, "norms": NORMS, "regions": list(REGION_RATES)[1:]})


@app.get("/shnk", response_class=HTMLResponse)
def norms_page(request: Request, region: str = DEFAULT_REGION, code: str = "", volume: str = "",
               measure: str = "m2", thickness: str = "", markup: str = "", offered: str = "",
               concrete_price: str = "", rebar_price: str = "", steel_price: str = ""):
    f = {"region": region, "code": code, "volume": volume, "measure": measure, "thickness": thickness,
         "markup": markup if markup.strip() else fmt_qty(DEFAULT_MARKUP), "offered": offered,
         "concrete_price": concrete_price,
         "rebar_price": rebar_price, "steel_price": steel_price}
    errors, calc, norm_qty, conversion, brigade = [], None, {}, "", None
    if code and "volume" in request.query_params:
        amount = _finite(parse_decimal(volume))
        vol, conversion = amount, ""
        norm = NORMS_BY_CODE.get(code)
        if norm and norm.unit == "t":
            f["measure"] = "t"
        elif norm and measure == "t":
            errors.append("Beton ishlari m² yoki m³ da kiritiladi")
        if norm and amount is not None and amount > 0 and norm.unit == "m³" and measure == "m2":
            th = _finite(parse_decimal(thickness)) if thickness.strip() else (
                Decimal(norm.thickness_mm) if norm.thickness_mm else None)
            if th is None or th <= 0:
                errors.append("Maydon m² da kiritilganda qalinlikni (mm) yozing")
                vol = None
            else:
                vol = (amount * th / 1000).quantize(Decimal("0.001"))
                f["thickness"] = fmt_qty(th)
                L = lang_of(request)
                conversion = (f"{fmt_qty(amount)} {tr('m²', L)} × {fmt_qty(th)} {tr('mm', L)} = "
                              f"{fmt_qty(vol)} {tr('m³', L)}")
        prices = {}
        for key, label in (("concrete_price", "Beton narxi"), ("rebar_price", "Armatura narxi"),
                           ("steel_price", "Po'lat narxi")):
            raw = f[key].strip()
            if not raw:
                prices[key] = None
                continue
            d = _finite(parse_decimal(raw))
            if d is None or d < 0:
                errors.append(f"{label} son bo'lishi kerak")
            prices[key] = d
        mk = _finite(parse_decimal(f["markup"]))
        if mk is None or mk < 0 or mk > 500:
            errors.append("Brigadir ustamasi 0 dan 500 gacha foiz bo'lishi kerak")
        off = None
        if offered.strip():
            off = _finite(parse_decimal(offered))
            if off is None or off <= 0:
                errors.append("Taklif qilingan narx musbat son bo'lishi kerak")
        if code not in NORMS_BY_CODE:
            errors.append("Ish turi topilmadi")
        if region not in REGION_RATES:
            errors.append("Hudud topilmadi")
        if amount is None or amount <= 0:
            errors.append("Hajm noldan katta son bo'lishi kerak")
        elif vol is not None and vol <= 0:
            errors.append("Hajm juda kichik")
        if not errors:
            calc = calculate_work(code, region, vol, **prices)
            in_unit = "m²" if conversion else calc.norm.unit
            brigade = brigade_quote(calc.labor_cost, amount, in_unit, mk, off)
            n = calc.norm
            norm_qty = {"Beton (sinfi loyiha bo'yicha)": n.concrete, "Armatura": n.rebar,
                        "Po'lat konstruksiyalar": n.steel}
    return templates.TemplateResponse(request, "norms.html", {
        "norms": NORMS, "regions": REGION_RATES, "period": RATES_PERIOD, "f": f,
        "errors": errors, "calc": calc, "norm_qty": norm_qty,
        "conversion": conversion if calc else "", "brigade": brigade,
        "thick_defaults": {n.code: n.thickness_mm for n in NORMS if n.thickness_mm}}, status_code=400 if errors else 200)


# --- Tayyor smetani tekshirish ----------------------------------------------

@app.get("/tekshirish", response_class=HTMLResponse)
def audit_page(request: Request):
    with db.connect() as con:
        history = db.list_audits(con, _cid(request))
    return templates.TemplateResponse(request, "audit.html", {
        "result": None, "error": None, "filename": "", "audit_id": None, "history": history,
        "unlocked": False, "requested": False})


@app.post("/tekshirish", response_class=HTMLResponse)
async def audit_upload(request: Request, file: UploadFile = File(...)):
    data = await file.read(AUDIT_MAX_BYTES + 1)
    filename = (file.filename or "smeta.xlsx")[:200]
    audit_id = None
    try:
        result = audit_estimate(data)
        error = None
    except AuditError as exc:
        result, error = None, str(exc)
    with db.connect() as con:
        if result:
            audit_id = db.save_audit(con, _cid(request), request.state.user["id"], filename, data,
                                     len(result.errors), result.money_diff, unlocked=_pro(request))
        history = db.list_audits(con, _cid(request))
    return templates.TemplateResponse(request, "audit.html", {
        "result": result, "error": error, "filename": filename, "audit_id": audit_id, "history": history,
        "unlocked": _pro(request), "requested": False},
        status_code=400 if error else 200)


@app.get("/tekshirish/{audit_id}", response_class=HTMLResponse)
def audit_show(request: Request, audit_id: int):
    with db.connect() as con:
        row = db.get_audit(con, _cid(request), audit_id)
        if not row:
            raise HTTPException(404)
        history = db.list_audits(con, _cid(request))
        requested = db.pending_request(con, _cid(request), audit_id)
    return templates.TemplateResponse(request, "audit.html", {
        "result": audit_estimate(row["data"]), "error": None, "filename": row["filename"],
        "audit_id": audit_id, "history": history,
        "unlocked": bool(row["unlocked"]) or _pro(request), "requested": requested})


@app.get("/tekshirish/{audit_id}/tuzatilgan.xlsx")
def audit_corrected(request: Request, audit_id: int):
    with db.connect() as con:
        row = db.get_audit(con, _cid(request), audit_id)
    if not row:
        raise HTTPException(404)
    if not (row["unlocked"] or _pro(request)):
        return RedirectResponse(f"/tekshirish/{audit_id}", status_code=303)
    lang = lang_of(request)
    result = audit_estimate(row["data"])
    data, _ = build_corrected(row["data"], result, lambda text: tr(text, lang))
    stem = re.sub(r"[^\w\- ]+", "", row["filename"].rsplit(".", 1)[0]).strip() or "smeta"
    suffix = "исправлено" if lang == "ru" else "tuzatilgan"
    return _download(data, f"{stem} - {suffix}.xlsx")


# --- Narx bazasi va sozlamalar -------------------------------------------

@app.get("/narxlar", response_class=HTMLResponse)
def prices_page(request: Request, ok: int = 0):
    with db.connect() as con:
        return templates.TemplateResponse(request, "prices.html", {
            "prices": db.active_prices(con, _cid(request)), "errors": [], "ok": ok})


@app.post("/narxlar", response_class=HTMLResponse)
async def upload_prices(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    try:
        rows, errors = read_prices(data)
    except ExcelError as exc:
        rows, errors = [], [str(exc)]
    with db.connect() as con:
        if errors:
            return templates.TemplateResponse(request, "prices.html", {
                "prices": db.active_prices(con, _cid(request)), "errors": errors, "ok": 0}, status_code=400)
        db.replace_prices(con, _cid(request), rows)
    return RedirectResponse(f"/narxlar?ok={len(rows)}", status_code=303)


def _settings_ctx(con, request: Request) -> dict:
    user = request.state.user
    return {"s": db.get_settings(con, _cid(request)),
            "users": auth.company_users(con, _cid(request)) if user["role"] == "rahbar" else [],
            "roles": db.ROLES, "pw": 0, "staff_errors": [], "staff_ok": 0}


@app.get("/sozlamalar", response_class=HTMLResponse)
def settings_page(request: Request, saved: int = 0, pw: int = 0, staff: int = 0):
    with db.connect() as con:
        return templates.TemplateResponse(request, "settings.html", {
            **_settings_ctx(con, request), "saved": saved, "pw": pw, "staff_ok": staff, "errors": []})


@app.post("/sozlamalar", response_class=HTMLResponse)
async def save_settings(request: Request):
    if request.state.user["role"] not in ("pto", "rahbar"):
        raise HTTPException(403)
    form = await request.form()
    values = {f: str(form.get(f, "")).strip() for f in db.SETTING_FIELDS}
    errors = []
    for f, label in (("transport_pct", "Transport"), ("markup_pct", "Ustama"), ("vat_pct", "QQS")):
        d = parse_decimal(values[f])
        if d is None or d < 0 or d > 100:
            errors.append(f"{label} foizi 0 dan 100 gacha son bo'lishi kerak")
        else:
            values[f] = str(d)
    if errors:
        with db.connect() as con:
            return templates.TemplateResponse(request, "settings.html", {
                **_settings_ctx(con, request), "s": values, "saved": 0, "errors": errors}, status_code=400)
    with db.connect() as con:
        db.save_settings(con, _cid(request), values)
    return RedirectResponse("/sozlamalar?saved=1", status_code=303)


@app.post("/xodimlar", response_class=HTMLResponse)
def add_staff(request: Request, full_name: str = Form(""), username: str = Form(""), role: str = Form("pto"),
              password: str = Form(""), password2: str = Form("")):
    if request.state.user["role"] != "rahbar":
        raise HTTPException(403)
    with db.connect() as con:
        problem = auth.password_problem(username, password, password2)
        if not problem and role not in db.ROLES:
            problem = "Rol noto'g'ri tanlangan"
        if not problem and (auth.username_taken(con, username) or plans.is_admin(username.strip())):
            problem = "Bu login band, boshqasini tanlang"
        if not problem and not _admin(request):
            user = request.state.user
            if not (plans.is_active(user["plan"], user["plan_until"]) and user["plan"] == "firma"):
                problem = "Xodim qo'shish Firma tarifida ochiladi"
            elif len(auth.company_users(con, _cid(request))) >= plans.FIRMA_MAX_USERS:
                problem = "Firma tarifida 5 tagacha foydalanuvchi bo'ladi"
        if problem:
            return templates.TemplateResponse(request, "settings.html", {
                **_settings_ctx(con, request), "saved": 0, "errors": [], "staff_errors": [problem]}, status_code=400)
        auth.create_user(con, username, password, db._now(), _cid(request), role, full_name)
    return RedirectResponse("/sozlamalar?staff=1#xodimlar", status_code=303)


@app.post("/xodimlar/{user_id}/ochirish")
def remove_staff(request: Request, user_id: int):
    me = request.state.user
    if me["role"] != "rahbar" or user_id == me["id"]:
        raise HTTPException(403)
    with db.connect() as con:
        con.execute("DELETE FROM users WHERE id = ? AND company_id = ?", (user_id, me["company_id"]))
    return RedirectResponse("/sozlamalar#xodimlar", status_code=303)


# --- Tariflar, so'rovlar va sayt egasi paneli ---------------------------------

@app.get("/tariflar", response_class=HTMLResponse)
def plans_page(request: Request, kerak: int = 0, yuborildi: int = 0):
    return templates.TemplateResponse(request, "plans.html", {
        "need": kerak, "sent": yuborildi, "error": None, "contact": plans.contact()})


@app.post("/sorov", response_class=HTMLResponse)
def request_access(request: Request, kind: str = Form(""), phone: str = Form(""), audit_id: int | None = Form(None)):
    """Pullik bo'limni ochish so'rovi. To'lovni sayt egasi qabul qilib, /admin da ochadi."""
    if kind not in plans.REQUEST_LABELS or (kind == "check") != (audit_id is not None):
        raise HTTPException(400)
    digits = re.sub(r"\D", "", phone)
    if not 9 <= len(digits) <= 15:
        return templates.TemplateResponse(request, "plans.html", {
            "need": 0, "sent": 0, "error": "Telefon raqamini to'liq kiriting", "contact": plans.contact()},
            status_code=400)
    with db.connect() as con:
        if audit_id is not None and not db.get_audit(con, _cid(request), audit_id):
            raise HTTPException(404)
        db.add_request(con, _cid(request), request.state.user["id"], kind, audit_id, phone.strip()[:30])
    return RedirectResponse("/tariflar?yuborildi=1" if audit_id is None else f"/tekshirish/{audit_id}", status_code=303)


def _require_admin(request: Request) -> None:
    if not _admin(request):
        raise HTTPException(404)


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    _require_admin(request)
    with db.connect() as con:
        return templates.TemplateResponse(request, "admin.html", {
            "requests": db.new_requests(con), "companies": db.all_companies(con)})


@app.post("/admin/sorov/{request_id}/{action}")
def admin_request(request: Request, request_id: int, action: str):
    _require_admin(request)
    with db.connect() as con:
        if action == "ochish":
            db.approve_request(con, request_id)
        elif action == "rad":
            db.reject_request(con, request_id)
        else:
            raise HTTPException(404)
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/firma/{company_id}")
def admin_company(request: Request, company_id: int, plan: str = Form(...), days: int = Form(plans.PERIOD_DAYS)):
    """Tarifni qo'lda belgilash: muddat bugundan boshlab hisoblanadi."""
    _require_admin(request)
    if plan not in plans.PLANS or not 1 <= days <= 3660:
        raise HTTPException(400)
    with db.connect() as con:
        db.set_plan(con, company_id, plan, "" if plan == "free" else plans.extended("", days))
    return RedirectResponse("/admin", status_code=303)
