import asyncio, hashlib, hmac, json, os, sqlite3, time
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
APP_URL = os.getenv("WEBAPP_URL") or os.getenv("RENDER_EXTERNAL_URL", "")
DEV = os.getenv("DEV") == "1"                      # faqat mahalliy sinov uchun
AUTO_APPROVE = os.getenv("AUTO_APPROVE") == "1"    # ustalarni avtomatik tasdiqlash (sinov)
ADMIN_KEY = os.getenv("ADMIN_KEY", "")                 # brauzerdan admin panelga kirish kaliti
ADMINS = {x.strip() for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
DB_PATH = os.getenv("DB_PATH", "data.db")
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
TR = ["Elektrik", "Santexnik", "Pardozchi", "Plitkachi", "Duradgor", "Tom yopuvchi", "Payvandchi"]
DI = ["Chilonzor", "Yunusobod", "Mirzo Ulugʻbek", "Sergeli", "Yakkasaroy", "Shayxontohur"]
UNITS = ["dona", "qop", "kg", "m²", "m³", "list"]
NEXT = {"kelishilgan": "jarayonda", "jarayonda": "tugatildi"}

db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("create table if not exists d(c text, i text, j text, primary key(c,i))")


def get(c, i):
    r = db.execute("select j from d where c=? and i=?", (c, str(i))).fetchone()
    return json.loads(r[0]) if r else None


def put(c, i, o):
    db.execute("insert or replace into d values(?,?,?)", (c, str(i), json.dumps(o, ensure_ascii=False)))
    db.commit()


def rm(c, i):
    db.execute("delete from d where c=? and i=?", (c, str(i)))
    db.commit()


def items(c):
    return {i: json.loads(j) for i, j in db.execute("select i,j from d where c=?", (c,))}


# ---------- Telegram bot (xabarnoma va /start) ----------
BOT = None
_tasks = set()


async def notify(uid, text):
    if BOT and uid.startswith("tg"):
        try:
            await BOT.send_message(int(uid[2:].split("-")[0]), text)
        except Exception:
            pass


def push(uid, text):
    t = asyncio.get_running_loop().create_task(notify(uid, text))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def run_bot():
    global BOT
    from aiogram import Bot, Dispatcher
    from aiogram.filters import Command, CommandStart
    from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup,
                               MenuButtonWebApp, WebAppInfo)
    BOT = Bot(BOT_TOKEN)
    dp = Dispatcher()

    @dp.message(CommandStart())
    async def start(m):
        if not APP_URL:
            return await m.answer("Ilova manzili (WEBAPP_URL) sozlanmagan.")
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🔨 Usta Bor’ni ochish", web_app=WebAppInfo(url=APP_URL))]])
        await m.answer("Assalomu alaykum! Usta Bor — qurilish ustalari va mijozlarni bogʻlaydi.\n"
                       "Ilovani ochish uchun tugmani bosing.", reply_markup=kb)

    @dp.message(Command("id"))
    async def my_id(m):
        await m.answer(f"Sizning Telegram ID: {m.from_user.id}")

    @dp.message(Command("admin"))
    async def adm(m):
        if str(m.from_user.id) not in ADMINS or not APP_URL:
            return await m.answer("Ruxsat yoʻq.")
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🛡 Admin panel", web_app=WebAppInfo(url=APP_URL.rstrip("/") + "/admin.html"))]])
        await m.answer("Admin panelni ochish:", reply_markup=kb)

    try:
        if APP_URL:
            await BOT.set_chat_menu_button(menu_button=MenuButtonWebApp(
                text="Usta Bor", web_app=WebAppInfo(url=APP_URL)))
        await dp.start_polling(BOT, handle_signals=False)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        print("Bot xatosi:", e)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(run_bot()) if BOT_TOKEN else None
    yield
    if task:
        task.cancel()


app = FastAPI(lifespan=lifespan)


# ---------- yordamchilar ----------
def parse_init(init):
    d = dict(parse_qsl(init, keep_blank_values=True))
    h = d.pop("hash", "")
    chk = "\n".join(f"{k}={v}" for k, v in sorted(d.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(hmac.new(secret, chk.encode(), hashlib.sha256).hexdigest(), h):
        raise HTTPException(401, "Telegram ma’lumoti notoʻgʻri")
    if time.time() - int(d.get("auth_date", "0")) > 86400:
        raise HTTPException(401, "Seans eskirgan. Ilovani qayta oching.")
    u = json.loads(d["user"])
    name = " ".join(filter(None, [u.get("first_name"), u.get("last_name")])) or u.get("username") or "Foydalanuvchi"
    return "tg" + str(u["id"]), name


def who(req):
    role = req.headers.get("x-role", "")
    if role not in ("client", "usta"):
        raise HTTPException(400, "Tizim tanlanmagan")
    init, dev = req.headers.get("x-init-data", ""), req.headers.get("x-dev-user", "")
    if init and BOT_TOKEN:
        base, name = parse_init(init)
    elif DEV and dev:
        base, name = "dev-" + dev[:20], dev[:30]
    else:
        raise HTTPException(401, "Ilovani Telegram orqali oching.")
    uid = base + ("-c" if role == "client" else "-u")   # mijoz va usta — alohida akkaunt
    a = get("acc", uid)
    if not a:
        a = {"id": uid, "name": name, "mode": role, "at": ts(), "usta": None, "shop": None, "fav": []}
        put("acc", uid, a)
    if a.get("blocked"):
        raise HTTPException(403, "Akkauntingiz bloklangan")
    return uid, a


ts = lambda: int(time.time() * 1000)
base_admin = lambda b: (b[2:] if b.startswith("tg") else b) in ADMINS
is_admin = lambda uid: base_admin(uid.rsplit("-", 1)[0])
ck = lambda x, y: "|".join(sorted([x, y]))


def clean(s, n):
    return str(s or "").strip()[:n]


def num(x, lo=0, hi=10**10):
    try:
        v = int(float(x))
    except (TypeError, ValueError):
        raise HTTPException(400, "Son notoʻgʻri")
    if not lo <= v <= hi:
        raise HTTPException(400, "Qiymat chegaradan tashqarida")
    return v


def pick(v, opts):
    if v not in opts:
        raise HTTPException(400, "Notoʻgʻri tanlov")
    return v


def money(n):
    return f"{n:,}".replace(",", " ") + " soʻm"


def own_job(jid, uid):
    j = get("job", jid)
    if not j:
        raise HTTPException(404, "E’lon topilmadi")
    if j["owner"] != uid:
        raise HTTPException(403, "Bu sizning e’loningiz emas")
    return j


def state(uid):
    acc = [a if a["id"] == uid else {k: v for k, v in a.items() if k != "fav"} for a in items("acc").values()]
    jobs = []
    for j in items("job").values():
        if j["owner"] != uid:
            j = {**j, "offers": [o for o in j["offers"] if o["u"] == uid],
                 "invited": [uid] if uid in j["invited"] else []}
        jobs.append(j)
    msgs = {k: v for k, v in items("msg").items() if uid in k.split("|")}
    return {"me": uid, "admin": is_admin(uid), "acc": acc, "jobs": jobs,
            "prod": list(items("prod").values()), "msgs": msgs, "rev": items("rev")}


# ---------- API ----------
@app.get("/api/state")
async def api_state(req: Request):
    uid, _ = who(req)
    return state(uid)


@app.post("/api/me")
async def api_me(req: Request):
    uid, a = who(req)
    b = await req.json()
    if isinstance(b.get("fav"), list):
        a["fav"] = [int(x) for x in b["fav"][:300] if isinstance(x, (int, float))]
    if isinstance(b.get("shop"), dict) and a["mode"] == "usta":
        s = b["shop"]
        a["shop"] = {"name": clean(s.get("name"), 40) or "Doʻkon", "d": pick(s.get("d"), DI)}
    if isinstance(b.get("usta"), dict) and a["mode"] == "usta":
        u, old = b["usta"], a.get("usta")
        status = old["status"] if old and old["status"] != "rad etildi" else ("ok" if AUTO_APPROVE or is_admin(uid) else "kutilmoqda")
        a["usta"] = {"trade": pick(u.get("trade"), TR), "d": pick(u.get("d"), DI),
                     "exp": num(u.get("exp"), 0, 60), "price": num(u.get("price"), 0, 10**8),
                     "bio": clean(u.get("bio"), 300) or "Usta.",
                     "rate": old["rate"] if old else 0, "jobs": old["jobs"] if old else 0, "status": status}
        if status == "kutilmoqda" and (not old or old["status"] == "rad etildi"):
            for adm in ADMINS:
                push("tg" + adm, f"🛠 Yangi usta tasdiqni kutmoqda: {a['name']} ({a['usta']['trade']})")
    put("acc", uid, a)
    return state(uid)


@app.delete("/api/me")
async def api_wipe(req: Request):
    uid, a = who(req)
    for i, j in items("job").items():
        if j["owner"] == uid:
            rm("job", i)
    for i, p in items("prod").items():
        if p["owner"] == uid:
            rm("prod", i)
    rm("acc", uid)
    who(req)  # toza akkaunt qayta yaratiladi
    return state(uid)


@app.post("/api/job")
async def api_job(req: Request):
    uid, a = who(req)
    if a["mode"] != "client":
        raise HTTPException(403, "E’lonni faqat mijoz tizimida joylash mumkin")
    b = await req.json()
    title = clean(b.get("title"), 80)
    if not title:
        raise HTTPException(400, "Sarlavha kerak")
    j = {"id": ts(), "owner": uid, "title": title, "trade": pick(b.get("trade"), TR), "d": pick(b.get("d"), DI),
         "budget": num(b.get("budget"), 1, 10**10), "desc": clean(b.get("desc"), 500),
         "at": ts(), "offers": [], "invited": [], "st": "ochiq"}
    put("job", j["id"], j)
    return state(uid)


@app.post("/api/job/{jid}/offer")
async def api_offer(jid: int, req: Request):
    uid, a = who(req)
    b = await req.json()
    j = get("job", jid)
    if not j or j["st"] != "ochiq":
        raise HTTPException(404, "E’lon ochiq emas")
    if j["owner"] == uid:
        raise HTTPException(400, "Oʻz e’loningizga taklif bera olmaysiz")
    if not a.get("usta") or a["usta"]["status"] != "ok":
        raise HTTPException(403, "Usta profilingiz tasdiqlanmagan")
    if any(o["u"] == uid for o in j["offers"]):
        raise HTTPException(400, "Taklif yuborilgan")
    j["offers"].append({"u": uid, "price": num(b.get("price"), 1), "note": clean(b.get("note"), 300),
                        "st": "kutilmoqda", "at": ts()})
    put("job", jid, j)
    push(j["owner"], f"📨 Yangi taklif: {a['name']} — {money(j['offers'][-1]['price'])}\n«{j['title']}»")
    return state(uid)


@app.post("/api/job/{jid}/respond")
async def api_respond(jid: int, req: Request):
    uid, _ = who(req)
    b = await req.json()
    j = own_job(jid, uid)
    i = num(b.get("i"), 0, len(j["offers"]) - 1 if j["offers"] else 0)
    if j["st"] != "ochiq" or not j["offers"] or j["offers"][i]["st"] != "kutilmoqda":
        raise HTTPException(400, "Bu taklifga javob berib boʻlmaydi")
    if b.get("accept"):
        for k, o in enumerate(j["offers"]):
            o["st"] = "qabul qilindi" if k == i else "rad etildi"
        j["st"] = "kelishilgan"
        push(j["offers"][i]["u"], f"✅ Taklifingiz qabul qilindi: «{j['title']}»")
    else:
        j["offers"][i]["st"] = "rad etildi"
    put("job", jid, j)
    return state(uid)


@app.post("/api/job/{jid}/status")
async def api_status(jid: int, req: Request):
    uid, _ = who(req)
    b = await req.json()
    j = own_job(jid, uid)
    if NEXT.get(j["st"]) != b.get("st"):
        raise HTTPException(400, "Holatni oʻzgartirib boʻlmaydi")
    j["st"] = b["st"]
    put("job", jid, j)
    w = next((o for o in j["offers"] if o["st"] == "qabul qilindi"), None)
    if w:
        push(w["u"], f"ℹ️ «{j['title']}» holati: {j['st']}")
    return state(uid)


@app.post("/api/job/{jid}/rate")
async def api_rate(jid: int, req: Request):
    uid, a = who(req)
    b = await req.json()
    j = own_job(jid, uid)
    w = next((o for o in j["offers"] if o["st"] == "qabul qilindi"), None)
    if j["st"] != "tugatildi" or j.get("rated") or not w:
        raise HTTPException(400, "Baho berib boʻlmaydi")
    s = num(b.get("s"), 1, 5)
    r = get("rev", w["u"]) or []
    r.append({"s": s, "c": clean(b.get("c"), 300), "by": a["name"]})
    put("rev", w["u"], r)
    j["rated"] = s
    put("job", jid, j)
    push(w["u"], f"⭐ Sizga {s} baho berildi: «{j['title']}»")
    return state(uid)


@app.post("/api/job/{jid}/invite")
async def api_invite(jid: int, req: Request):
    uid, a = who(req)
    b = await req.json()
    j = own_job(jid, uid)
    t = get("acc", str(b.get("usta")))
    if j["st"] != "ochiq" or not t or not t.get("usta") or t["usta"]["status"] != "ok":
        raise HTTPException(400, "Taklif qilib boʻlmaydi")
    if t["id"] not in j["invited"]:
        j["invited"].append(t["id"])
        put("job", jid, j)
        push(t["id"], f"🔔 {a['name']} sizni ishga taklif qildi: «{j['title']}»")
    return state(uid)


@app.post("/api/prod")
async def api_prod(req: Request):
    uid, a = who(req)
    b = await req.json()
    if not a.get("shop"):
        raise HTTPException(400, "Avval doʻkon oching")
    name = clean(b.get("name"), 60)
    if not name:
        raise HTTPException(400, "Nom kerak")
    p = {"id": ts(), "owner": uid, "name": name, "price": num(b.get("price"), 1),
         "unit": pick(b.get("unit"), UNITS), "sh": a["shop"]["name"], "d": a["shop"]["d"]}
    put("prod", p["id"], p)
    return state(uid)


@app.delete("/api/prod/{pid}")
async def api_prod_del(pid: int, req: Request):
    uid, _ = who(req)
    p = get("prod", pid)
    if p and p["owner"] == uid:
        rm("prod", pid)
    return state(uid)


@app.post("/api/msg")
async def api_msg(req: Request):
    uid, a = who(req)
    b = await req.json()
    to, t = str(b.get("to")), clean(b.get("t"), 1000)
    if not t or to == uid or not get("acc", to) or get("acc", to)["mode"] == a["mode"]:
        raise HTTPException(400, "Xabar yuborib boʻlmaydi")
    k = ck(uid, to)
    m = get("msg", k) or []
    m.append({"f": uid, "t": t, "at": ts()})
    put("msg", k, m[-500:])
    push(to, f"💬 {a['name']}: {t[:120]}")
    return state(uid)


@app.post("/api/admin/approve")
async def api_approve(req: Request):
    uid, _ = who(req)
    if not is_admin(uid):
        raise HTTPException(403, "Faqat admin")
    b = await req.json()
    t = get("acc", str(b.get("id")))
    if t and t.get("usta"):
        t["usta"]["status"] = "ok"
        put("acc", t["id"], t)
        push(t["id"], "✅ Usta profilingiz tasdiqlandi. Endi takliflar yuborishingiz mumkin.")
    return state(uid)



# ---------- ADMIN ----------
_fails = {}


def admin_who(req):
    ip = req.client.host if req.client else "?"
    n, t0 = _fails.get(ip, (0, time.time()))
    if n >= 10 and time.time() - t0 < 600:
        raise HTTPException(429, "Koʻp urinish. 10 daqiqadan soʻng qayta urining.")
    key = req.headers.get("x-admin-key", "")
    init, dev = req.headers.get("x-init-data", ""), req.headers.get("x-dev-user", "")
    if ADMIN_KEY and key and hmac.compare_digest(key.encode(), ADMIN_KEY.encode()):
        return "key"
    if init and BOT_TOKEN:
        base, _ = parse_init(init)
        if base_admin(base):
            return base
    elif DEV and dev and base_admin("dev-" + dev[:20]):
        return "dev-" + dev[:20]
    _fails[ip] = (n + 1 if time.time() - t0 < 600 else 1, t0 if time.time() - t0 < 600 else time.time())
    raise HTTPException(401, "Admin huquqi kerak")


def admin_data():
    accs, jobs = items("acc"), list(items("job").values())
    prods, revs, msgs = list(items("prod").values()), items("rev"), items("msg")
    nm = lambda i: (accs.get(i) or {}).get("name", "oʻchirilgan")
    users = []
    for a in accs.values():
        r = revs.get(a["id"], [])
        users.append({"id": a["id"], "tg": a["id"].rsplit("-", 1)[0].replace("tg", ""), "name": a["name"], "role": a["mode"],
                      "at": a["at"], "usta": a.get("usta"), "shop": a.get("shop"), "blocked": bool(a.get("blocked")),
                      "jobs": sum(1 for j in jobs if j["owner"] == a["id"]),
                      "offers": sum(1 for j in jobs for o in j["offers"] if o["u"] == a["id"]),
                      "prods": sum(1 for p in prods if p["owner"] == a["id"]), "revs": len(r),
                      "avg": round(sum(x["s"] for x in r) / len(r), 1) if r else 0})
    jl = [{**j, "owner_name": nm(j["owner"]), "offers": [{**o, "name": nm(o["u"])} for o in j["offers"]]} for j in jobs]
    allr = [{"u": u, "uname": nm(u), "i": i, **x} for u, lst in revs.items() for i, x in enumerate(lst)]
    wk = ts() - 7 * 86400000
    st = {"users": len(users), "clients": sum(u["role"] == "client" for u in users),
          "ustas": sum(u["role"] == "usta" for u in users),
          "ustas_ok": sum(bool(u["usta"]) and u["usta"]["status"] == "ok" for u in users),
          "pending": sum(bool(u["usta"]) and u["usta"]["status"] == "kutilmoqda" for u in users),
          "blocked": sum(u["blocked"] for u in users), "new7": sum(u["at"] > wk for u in users),
          "jobs": len(jl), "open": sum(j["st"] == "ochiq" for j in jl),
          "active": sum(j["st"] in ("kelishilgan", "jarayonda") for j in jl), "done": sum(j["st"] == "tugatildi" for j in jl),
          "offers": sum(len(j["offers"]) for j in jl),
          "accepted": sum(o["st"] == "qabul qilindi" for j in jl for o in j["offers"]),
          "prods": len(prods), "revs": len(allr), "avg": round(sum(x["s"] for x in allr) / len(allr), 1) if allr else 0,
          "msgs": sum(len(v) for v in msgs.values()), "chats": len(msgs),
          "by_trade": {t: sum(j["trade"] == t for j in jl) for t in TR},
          "by_dist": {d: sum(j["d"] == d for j in jl) for d in DI}}
    for p in prods:
        p["owner_name"] = nm(p["owner"])
    return {"stats": st, "users": users, "jobs": jl, "prods": prods, "revs": allr}


@app.get("/api/admin/data")
async def adm_data(req: Request):
    admin_who(req)
    return admin_data()


@app.post("/api/admin/user")
async def adm_user(req: Request):
    admin_who(req)
    b = await req.json()
    a = get("acc", str(b.get("id")))
    if not a:
        raise HTTPException(404, "Foydalanuvchi topilmadi")
    act = b.get("action")
    if act in ("approve", "reject"):
        if not a.get("usta"):
            raise HTTPException(400, "Usta profili yoʻq")
        a["usta"]["status"] = "ok" if act == "approve" else "rad etildi"
        push(a["id"], "✅ Usta profilingiz tasdiqlandi." if act == "approve"
             else "❌ Usta profilingiz rad etildi. Ma’lumotlarni tahrirlab qayta yuboring.")
    elif act == "block":
        a["blocked"] = True
    elif act == "unblock":
        a.pop("blocked", None)
    else:
        raise HTTPException(400, "Notoʻgʻri amal")
    put("acc", a["id"], a)
    return admin_data()


@app.post("/api/admin/delete")
async def adm_delete(req: Request):
    admin_who(req)
    b = await req.json()
    k, i = b.get("kind"), str(b.get("id"))
    if k in ("job", "prod"):
        rm(k, i)
    elif k == "rev":
        r = get("rev", i) or []
        n = num(b.get("i"), 0, max(len(r) - 1, 0))
        if r:
            r.pop(n)
            put("rev", i, r)
    else:
        raise HTTPException(400, "Notoʻgʻri tur")
    return admin_data()


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
