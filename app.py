import os, io, json, sqlite3, zipfile, asyncio, socket
from datetime import datetime, timedelta
from fastapi import FastAPI, UploadFile, File, Request
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse, Response
import httpx

DB = "/data/dashboard.db"
ICON_DIR = "/data/icons"
ICON_CACHE = []
STATUS_CACHE = {}
app = FastAPI()

SLUG_ALIASES = {
    "stirling": "stirling-pdf",
    "paperless": "paperless-ngx",
    "adguard": "adguard-home",
    "nginx": "nginx-proxy-manager",
    "it": "it-tools",
    "openwebrx": "openwebrx",
    "homeassistant": "home-assistant"
}

AUTO_CATS = {
    "jellyfin": "Cloud & Medien", "plex": "Cloud & Medien", "immich": "Cloud & Medien",
    "nextcloud": "Cloud & Medien", "paperless": "Cloud & Medien", "stirling": "Cloud & Medien",
    "filebrowser": "Cloud & Medien", "audiobookshelf": "Cloud & Medien", "navidrome": "Cloud & Medien",
    "home-assistant": "Smart Home", "homeassistant": "Smart Home", "esphome": "Smart Home",
    "zigbee2mqtt": "Smart Home", "mosquitto": "Smart Home", "nodered": "Smart Home",
    "openwebrx": "Wetter & Funk", "sdr": "Wetter & Funk", "wetter": "Wetter & Funk",
    "solidcraft": "3D & Tools", "kirimoto": "3D & Tools", "octoprint": "3D & Tools",
    "mainsail": "3D & Tools", "fluidd": "3D & Tools", "it-tools": "3D & Tools", "searxng": "3D & Tools"
}

def guess_category(name: str, fallback: str = "System") -> str:
    low = name.lower()
    for k, cat in AUTO_CATS.items():
        if k in low: return cat
    return fallback

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def next_occurrence(dt_str: str, repeat: str) -> str:
    dt = datetime.strptime(dt_str, "%Y-%m-%dT%H:%M")
    if repeat == "daily": dt += timedelta(days=1)
    elif repeat == "weekly": dt += timedelta(weeks=1)
    elif repeat == "biweekly": dt += timedelta(weeks=2)
    elif repeat == "monthly":
        m = dt.month % 12 + 1
        y = dt.year + (1 if dt.month == 12 else 0)
        dt = dt.replace(year=y, month=m, day=min(dt.day, 28))
    elif repeat == "yearly":
        dt = dt.replace(year=dt.year + 1, day=min(dt.day, 28))
    return dt.strftime("%Y-%m-%dT%H:%M")

def init_db():
    os.makedirs(ICON_DIR, exist_ok=True)
    os.makedirs("/data/uploads", exist_ok=True)
    c = db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, theme TEXT DEFAULT 'auto',
        lang TEXT DEFAULT 'de', tile_size TEXT DEFAULT 'md', avatar TEXT DEFAULT '👤',
        bg_image TEXT DEFAULT '', bg_dim TEXT DEFAULT '0.75', card_bg TEXT DEFAULT '',
        card_txt TEXT DEFAULT '', hidden_ids TEXT DEFAULT '[]', order_ids TEXT DEFAULT '[]'
    );
    CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT, profile_id INTEGER DEFAULT 0, kind TEXT NOT NULL,
        category TEXT NOT NULL, icon TEXT NOT NULL, name TEXT NOT NULL, sub TEXT DEFAULT '', url TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS categories (name TEXT PRIMARY KEY, sort_order INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, event_dt TEXT NOT NULL,
        repeat TEXT DEFAULT 'none', notify_ntfy INTEGER DEFAULT 1, notified INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
    """)
    cols = [r["name"] for r in c.execute("PRAGMA table_info(profiles)").fetchall()]
    for col, df in [("tile_size","'md'"),("avatar","'👤'"),("bg_image","''"),("bg_dim","'0.75'"),("card_bg","''"),("card_txt","''"),("accent_col","''"),("accent_txt","''"),("hidden","INTEGER DEFAULT 0")]:
        if col not in cols: c.execute(f"ALTER TABLE profiles ADD COLUMN {col} TEXT DEFAULT {df}")
    ecols = [r["name"] for r in c.execute("PRAGMA table_info(events)").fetchall()]
    if "repeat" not in ecols: c.execute("ALTER TABLE events ADD COLUMN repeat TEXT DEFAULT 'none'")
    if "profile_id" not in ecols: c.execute("ALTER TABLE events ADD COLUMN profile_id INTEGER DEFAULT 0")
    if "list_name" not in ecols: c.execute("ALTER TABLE events ADD COLUMN list_name TEXT DEFAULT 'Allgemein'")
    if "end_dt" not in ecols: c.execute("ALTER TABLE events ADD COLUMN end_dt TEXT DEFAULT ''")
    if "all_day" not in ecols: c.execute("ALTER TABLE events ADD COLUMN all_day INTEGER DEFAULT 0")
    if "color" not in ecols: c.execute("ALTER TABLE events ADD COLUMN color TEXT DEFAULT ''")
    if "short_code" not in ecols: c.execute("ALTER TABLE events ADD COLUMN short_code TEXT DEFAULT ''")
    if "hours" not in ecols: c.execute("ALTER TABLE events ADD COLUMN hours REAL DEFAULT 0")
    c.execute("CREATE TABLE IF NOT EXISTS event_presets (id INTEGER PRIMARY KEY AUTOINCREMENT, list_name TEXT DEFAULT 'Allgemein', title TEXT NOT NULL, short_code TEXT DEFAULT '', color TEXT DEFAULT '#3b82f6', all_day INTEGER DEFAULT 1, repeat TEXT DEFAULT 'none')")
    pcols = [r["name"] for r in c.execute("PRAGMA table_info(event_presets)").fetchall()]
    if "short_code" not in pcols: c.execute("ALTER TABLE event_presets ADD COLUMN short_code TEXT DEFAULT ''")
    if "hours" not in pcols: c.execute("ALTER TABLE event_presets ADD COLUMN hours REAL DEFAULT 0")
    c.execute("UPDATE event_presets SET hours=24 WHERE (title LIKE '%24%' OR short_code='24') AND (hours IS NULL OR hours=0)")
    for t_nm, sc in [("Dienst 24","24"),("Freischicht","F"),("Urlaub","U"),("Krank","K"),("Lehrgang","L"),("Restmüll","RM"),("Gelber Sack","GS"),("Papiertonne","PP"),("Biotonne","BIO")]:
        c.execute("UPDATE event_presets SET short_code=? WHERE title=? AND (short_code IS NULL OR short_code='')", (sc, t_nm))
    if c.execute("SELECT COUNT(*) FROM event_presets").fetchone()[0] == 0:
        c.executemany("INSERT INTO event_presets (list_name, title, color, all_day, repeat) VALUES (?, ?, ?, ?, ?)", [
            ("Dienstplan", "Dienst 24", "#8b5cf6", 1, "none"),
            ("Dienstplan", "Freischicht", "#10b981", 1, "none"),
            ("Dienstplan", "Urlaub", "#0ea5e9", 1, "none"),
            ("Dienstplan", "Krank", "#f97316", 1, "none"),
            ("Dienstplan", "Lehrgang", "#eab308", 1, "none"),
            ("Müllplan", "Restmüll", "#64748b", 1, "biweekly"),
            ("Müllplan", "Gelber Sack", "#eab308", 1, "biweekly"),
            ("Müllplan", "Papiertonne", "#3b82f6", 1, "monthly"),
            ("Müllplan", "Biotonne", "#22c55e", 1, "biweekly")
        ])
    c.execute("CREATE TABLE IF NOT EXISTS event_lists (name TEXT PRIMARY KEY, color TEXT DEFAULT '#3b82f6')")
    if c.execute("SELECT COUNT(*) FROM event_lists").fetchone()[0] == 0:
        c.executemany("INSERT INTO event_lists (name, color) VALUES (?, ?)", [
            ("Allgemein", "#3b82f6"), ("Dienstplan", "#8b5cf6"), ("Müllplan", "#10b981"), ("Geburtstage", "#f59e0b")
        ])
    ddg_def = bytes.fromhex("68747470733a2f2f6475636b6475636b676f2e636f6d2f3f713d").decode()
    om_def = bytes.fromhex("68747470733a2f2f6170692e6f70656e2d6d6574656f2e636f6d2f76312f666f7265636173743f").decode() + "latitude={lat}&longitude={lon}&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,wind_speed_10m"
    defaults = [
        ("dash_title", "Home Dashboard"), ("dash_icon", "🏠"),
        ("ntfy_url", ""), ("show_clock", "1"), ("show_events", "1"), ("show_status", "1"), ("alarm_sound", "1"),
        ("weather_url", os.getenv("WEATHER_API_URL", om_def)),
        ("location_name", "Berlin"), ("lat", "52.52"), ("lon", "13.41"),
        ("search_url", os.getenv("SEARXNG_URL", ddg_def))
    ]
    for k, v in defaults:
        if not c.execute("SELECT 1 FROM settings WHERE key=?", (k,)).fetchone():
            c.execute("INSERT INTO settings (key, value) VALUES (?, ?)", (k, v))
    for idx, r in enumerate(c.execute("SELECT DISTINCT category FROM items").fetchall()):
        c.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (r["category"], idx))
    c.commit(); c.close()

init_db()
def is_docker_bridge(ip: str) -> bool:
    parts = ip.split(".")
    if len(parts) != 4: return True
    return parts[0] == "172" and 16 <= int(parts[1]) <= 31

def get_host_ip() -> str:
    c = db()
    row = c.execute("SELECT value FROM settings WHERE key='lan_ip'").fetchone()
    c.close()
    if row and row["value"].strip(): return row["value"].strip()
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                parts = line.strip().split()
                if len(parts) >= 3 and parts[1] == "00000000":
                    hx = parts[2]
                    ip = ".".join(str(int(hx[i:i+2], 16)) for i in (6, 4, 2, 0))
                    if not is_docker_bridge(ip): return ip
    except Exception:
        pass
    return ""

def get_check_ip() -> str:
    try:
        with open("/proc/net/route") as f:
            for line in f.readlines()[1:]:
                parts = line.strip().split()
                if len(parts) >= 3 and parts[1] == "00000000":
                    hx = parts[2]
                    return ".".join(str(int(hx[i:i+2], 16)) for i in (6, 4, 2, 0))
    except Exception:
        pass
    return "127.0.0.1"

def check_port_sync(port: int) -> bool:
    for target in (get_check_ip(), "127.0.0.1"):
        try:
            with socket.create_connection((target, port), timeout=0.15):
                return True
        except Exception:
            continue
    return False

async def check_url_status(u: str) -> bool | None:
    u = u.strip()
    loop = asyncio.get_event_loop()
    if u == "":
        return await loop.run_in_executor(None, check_port_sync, 80)
    if u.startswith(":"):
        return await loop.run_in_executor(None, check_port_sync, int(u[1:].split("/")[0]))
    if u.startswith("https://:"):
        return await loop.run_in_executor(None, check_port_sync, int(u[9:].split("/")[0]))
    full_u = normalize_url(u)
    if full_u.startswith("http://") or full_u.startswith("https://"):
        try:
            async with httpx.AsyncClient(timeout=2.5, verify=False, follow_redirects=True) as cl:
                r = await cl.head(full_u)
                if r.status_code >= 400:
                    r = await cl.get(full_u)
                return r.status_code < 500
        except Exception:
            return False
    return None

async def bg_worker():
    loop = asyncio.get_event_loop()
    while True:
        try:
            now_str = datetime.now().strftime("%Y-%m-%dT%H:%M")
            c = db()
            row = c.execute("SELECT value FROM settings WHERE key='ntfy_url'").fetchone()
            ntfy = normalize_ntfy(row["value"] if row else "")
            due = c.execute("SELECT * FROM events WHERE notified=0 AND event_dt<=?", (now_str,)).fetchall()
            for ev in due:
                rep = ev["repeat"] or "none"
                if rep != "none":
                    nxt = next_occurrence(ev["event_dt"], rep)
                    c.execute("UPDATE events SET event_dt=?, notified=0 WHERE id=?", (nxt, ev["id"]))
                else:
                    c.execute("UPDATE events SET notified=1 WHERE id=?", (ev["id"],))
                if ntfy and ev["notify_ntfy"]:
                    async with httpx.AsyncClient(timeout=5.0) as client:
                        await client.post(ntfy, content=f"Termin / Alarm: {ev['title']} ({ev['event_dt'].replace('T',' ')})".encode("utf-8"), headers={"Title": "Home Dashboard"})
            items = c.execute("SELECT id, url FROM items WHERE kind='app'").fetchall()
            c.close()
            for it in items:
                res = await check_url_status(it["url"])
                if res is not None:
                    STATUS_CACHE[it["id"]] = res
        except Exception:
            pass
        await asyncio.sleep(20)

@app.on_event("startup")
async def on_start():
    asyncio.create_task(bg_worker())

def cleanup_empty_categories(c):
    c.execute("DELETE FROM categories WHERE name NOT IN (SELECT DISTINCT category FROM items)")

@app.get("/", response_class=HTMLResponse)
def index():
    with open("/app/index.html", encoding="utf-8") as f: return f.read()

@app.get("/api/status")
def get_status():
    return {"status": STATUS_CACHE}

import subprocess

def get_app_version() -> dict:
    ver = open("/app/VERSION").read().strip() if os.path.exists("/app/VERSION") else os.environ.get("APP_VERSION", "").strip()
    bdate = open("/app/BUILD_DATE").read().strip() if os.path.exists("/app/BUILD_DATE") else os.environ.get("BUILD_DATE", "").strip()
    if not ver:
        try:
            cnt = subprocess.check_output(["git", "rev-list", "--count", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
            sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], stderr=subprocess.DEVNULL).decode().strip()
            ver = f"v1.{cnt} ({sha})"
            if not bdate:
                bdate = subprocess.check_output(["git", "log", "-1", "--format=%cd", "--date=format:%d.%m.%Y %H:%M"], stderr=subprocess.DEVNULL).decode().strip()
        except Exception:
            ver = "v1.0"
    return {
        "version": ver,
        "build_date": bdate or datetime.now().strftime("%d.%m.%Y"),
        "license": "MIT License",
        "author": "Jens Grapentin",
        "repo": "https://github.com"
    }

import shutil
from fastapi.responses import JSONResponse

@app.get("/manifest.json")
def pwa_manifest():
    c = db()
    st = dict(c.execute("SELECT key, value FROM settings").fetchall())
    c.close()
    title = st.get("dash_title") or "Home Dashboard"
    return JSONResponse({
        "name": title,
        "short_name": title[:20],
        "start_url": "/",
        "display": "standalone",
        "background_color": "#0f172a",
        "theme_color": "#0f172a",
        "icons": [
            {"src": "/apple-touch-icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}
        ]
    })

@app.get("/apple-touch-icon.png")
def apple_touch_icon():
    for path in ("/app/icon.png", "icon.png"):
        if os.path.exists(path):
            return FileResponse(path, media_type="image/png")
    return Response(status_code=404)

@app.get("/api/sysinfo")
def get_sysinfo():
    import shutil, glob, json as _j, socket
    cpu_pct, load_1m = 0.0, 0.0
    try:
        with open("/proc/loadavg") as f:
            load_1m = float(f.read().split()[0])
        cpu_pct = min(100.0, round((load_1m / (os.cpu_count() or 1)) * 100, 1))
    except Exception:
        pass
    ram_used_gb, ram_tot_gb, ram_pct = 0.0, 0.0, 0
    try:
        mi = {}
        with open("/proc/meminfo") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    mi[parts[0].rstrip(":")] = int(parts[1])
        tot = mi.get("MemTotal", 0)
        avail = mi.get("MemAvailable", mi.get("MemFree", 0))
        used = max(0, tot - avail)
        ram_tot_gb = round(tot / 1048576, 1)
        ram_used_gb = round(used / 1048576, 1)
        ram_pct = round((used / tot) * 100) if tot else 0
    except Exception:
        pass
    disk_free_gb, disk_tot_gb, disk_pct = 0.0, 0.0, 0
    try:
        ps = "/data/pool_stats.txt"
        if os.path.isfile(ps):
            parts = open(ps).read().split()
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                u_b, a_b = int(parts[0]), int(parts[1])
                t_b = u_b + a_b
                disk_free_gb = round(a_b / (1024**3), 2)
                disk_tot_gb = round(t_b / (1024**3), 2)
                disk_pct = round((u_b / t_b) * 100, 1) if t_b else 0
        if not disk_tot_gb:
            du = shutil.disk_usage("/data")
            disk_free_gb = round(du.free / (1024**3), 2)
            disk_tot_gb = round(du.total / (1024**3), 2)
            disk_pct = round((du.used / du.total) * 100, 1) if du.total else 0
    except Exception:
        pass
    uptime_str = "-"
    try:
        with open("/proc/uptime") as f:
            sec = int(float(f.read().split()[0]))
        days, rem = divmod(sec, 86400)
        hrs, rem = divmod(rem, 3600)
        mins, _ = divmod(rem, 60)
        uptime_str = f"{days}d {hrs}h" if days else f"{hrs}h {mins}m"
    except Exception:
        pass
    temp_c = None
    try:
        temps = []
        for zp in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
            v = int(open(zp).read().strip())
            if v > 1000: v = v / 1000.0
            if 10 < v < 120: temps.append(v)
        if temps:
            temp_c = round(max(temps), 1)
    except Exception:
        pass
    dk_run, dk_tot = None, None
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect("/var/run/docker.sock")
        s.sendall(b"GET /containers/json?all=1 HTTP/1.0\r\nHost: localhost\r\n\r\n")
        raw = b""
        while True:
            ch = s.recv(4096)
            if not ch: break
            raw += ch
        s.close()
        body = raw.split(b"\r\n\r\n", 1)[1]
        arr = _j.loads(body.decode("utf-8", "ignore"))
        real_c = [c for c in arr if c.get("State") == "running" or not (c.get("Status","").startswith("Exited (0)"))]
        dk_tot = len(real_c)
        dk_run = sum(1 for c in real_c if c.get("State") == "running")
    except Exception:
        pass
    return {
        "cpu_pct": cpu_pct, "load_1m": round(load_1m, 2),
        "ram_used_gb": ram_used_gb, "ram_tot_gb": ram_tot_gb, "ram_pct": ram_pct,
        "disk_free_gb": disk_free_gb, "disk_tot_gb": disk_tot_gb, "disk_pct": disk_pct,
        "uptime": uptime_str, "temp_c": temp_c,
        "dk_run": dk_run, "dk_tot": dk_tot
    }

@app.get("/api/backgrounds")
def list_backgrounds():
    up_dir = "/data/uploads"
    if not os.path.isdir(up_dir):
        return {"files": []}
    exts = (".png", ".jpg", ".jpeg", ".webp", ".gif")
    files = sorted([f for f in os.listdir(up_dir) if f.startswith("bg_") and f.lower().endswith(exts) and os.path.isfile(os.path.join(up_dir, f))], reverse=True)
    return {"files": files}

@app.delete("/api/backgrounds/{fname}")
def delete_background(fname: str):
    safe = os.path.basename(fname)
    if not safe.startswith("bg_"):
        raise HTTPException(400, "Invalid file")
    fp = os.path.join("/data/uploads", safe)
    if os.path.isfile(fp):
        os.remove(fp)
    c = db()
    c.execute("UPDATE profiles SET bg_image='' WHERE bg_image=?", (f"/uploads/{safe}",))
    c.commit(); c.close()
    return {"ok": True}

@app.post("/api/host/{action}")
async def host_power(action: str):
    if action not in ("reboot", "shutdown"):
        raise HTTPException(400, "Invalid action")
    bin_cmd = "chroot /proc/1/root /sbin/reboot" if action == "reboot" else "chroot /proc/1/root /sbin/shutdown -h now"
    sock = "/var/run/docker.sock"
    if not os.path.exists(sock):
        raise HTTPException(500, "No docker socket")
    try:
        tr = httpx.AsyncHTTPTransport(uds=sock)
        async with httpx.AsyncClient(transport=tr, base_url="http://docker") as cl:
            info = (await cl.get("/containers/home-dashboard/json")).json()
            img = info.get("Config", {}).get("Image", "ghcr.io/jensgrapentin/home-dashboard:latest")
            payload = {
                "Image": img,
                "Cmd": ["sh", "-c", f"sleep 2 && {bin_cmd}"],
                "HostConfig": {"Privileged": True, "PidMode": "host", "AutoRemove": True}
            }
            r_cr = await cl.post("/containers/create", json=payload)
            if r_cr.status_code >= 300:
                raise HTTPException(500, r_cr.text)
            cid = r_cr.json().get("Id")
            r_st = await cl.post(f"/containers/{cid}/start")
            if r_st.status_code >= 300:
                raise HTTPException(500, r_st.text)
        return {"ok": True}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e))

@app.get("/api/about")
def about_info():
    return get_app_version()

@app.get("/api/state")
def get_state(profile_id: int = 1):
    c = db()
    profiles = [dict(r) for r in c.execute("SELECT * FROM profiles").fetchall()]
    if not profiles:
        settings = {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings").fetchall()}
        c.close()
        return {"needs_setup": True, "profiles": [], "profile": {"id": 0, "name": "", "theme": "auto", "lang": "de", "tile_size": "md", "avatar": "👤", "bg_image": "", "bg_dim": "0.75", "card_bg": "", "card_txt": "", "hidden_ids": "[]", "order_ids": "[]"}, "items": [], "categories": [], "events": [], "settings": settings, "host_ip": get_host_ip()}
    prof = next((p for p in profiles if p["id"] == profile_id), profiles[0])
    items = [dict(r) for r in c.execute("SELECT * FROM items WHERE profile_id IN (0, ?)", (prof["id"],)).fetchall()]
    cats = [r["name"] for r in c.execute("SELECT name FROM categories ORDER BY sort_order, rowid").fetchall()]
    for it in items:
        if it["category"] not in cats: cats.append(it["category"])
    events = [dict(r) for r in c.execute("SELECT * FROM events WHERE profile_id IN (0, ?) ORDER BY event_dt ASC", (prof["id"],)).fetchall()]
    event_lists = [dict(r) for r in c.execute("SELECT * FROM event_lists ORDER BY rowid").fetchall()]
    event_presets = [dict(r) for r in c.execute("SELECT * FROM event_presets ORDER BY id").fetchall()]
    sets = {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings").fetchall()}
    c.close()
    return {"profiles": profiles, "profile": prof, "items": items, "categories": cats, "events": events, "event_lists": event_lists, "event_presets": event_presets, "settings": sets, "status": STATUS_CACHE, "host_ip": get_host_ip()}

@app.get("/api/calendar/export")
def export_calendar():
    c = db()
    data = {
        "event_lists": [dict(r) for r in c.execute("SELECT * FROM event_lists").fetchall()],
        "event_presets": [dict(r) for r in c.execute("SELECT * FROM event_presets").fetchall()],
        "events": [dict(r) for r in c.execute("SELECT * FROM events").fetchall()]
    }
    c.close()
    return JSONResponse(data, headers={"Content-Disposition": "attachment; filename=home-dashboard-kalender.json"})

@app.post("/api/calendar/import")
async def import_calendar(req: Request):
    d = await req.json(); c = db()
    for l in d.get("event_lists", []):
        if l.get("name"): c.execute("INSERT OR REPLACE INTO event_lists (name, color) VALUES (?, ?)", (l["name"], l.get("color") or "#3b82f6"))
    for p in d.get("event_presets", []):
        if p.get("title"): c.execute("INSERT INTO event_presets (list_name, title, short_code, color, all_day, repeat) VALUES (?, ?, ?, ?, ?, ?)", (p.get("list_name") or "Allgemein", p["title"], p.get("short_code") or "", p.get("color") or "#3b82f6", 1 if p.get("all_day", True) else 0, p.get("repeat") or "none"))
    for e in d.get("events", []):
        if e.get("title") and e.get("event_dt"): c.execute("INSERT INTO events (title, short_code, event_dt, end_dt, all_day, repeat, notify_ntfy, profile_id, list_name, color) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (e["title"], e.get("short_code") or "", e["event_dt"], e.get("end_dt") or "", 1 if e.get("all_day") else 0, e.get("repeat") or "none", 1 if e.get("notify_ntfy", True) else 0, int(e.get("profile_id", 0)), e.get("list_name") or "Allgemein", e.get("color") or ""))
    c.commit(); c.close(); return {"ok": True}

@app.post("/api/event-presets")
async def add_event_preset(req: Request):
    d = await req.json(); c = db()
    c.execute("INSERT INTO event_presets (list_name, title, short_code, color, all_day, repeat, hours) VALUES (?, ?, ?, ?, ?, ?, ?)",
              ((d.get("list_name") or "Allgemein").strip(), d["title"].strip(), (d.get("short_code") or "").strip()[:4], d.get("color") or "#3b82f6", 1 if d.get("all_day", True) else 0, d.get("repeat") or "none", float(d.get("hours") or 0)))
    c.commit(); c.close(); return {"ok": True}

@app.put("/api/event-presets/{pid}")
async def update_event_preset(pid: int, req: Request):
    d = await req.json(); c = db()
    c.execute("UPDATE event_presets SET list_name=?, title=?, short_code=?, color=?, all_day=?, repeat=?, hours=? WHERE id=?",
              ((d.get("list_name") or "Allgemein").strip(), d["title"].strip(), (d.get("short_code") or "").strip()[:4], d.get("color") or "#3b82f6", 1 if d.get("all_day", True) else 0, d.get("repeat") or "none", float(d.get("hours") or 0), pid))
    c.commit(); c.close(); return {"ok": True}

@app.delete("/api/event-presets/{pid}")
def del_event_preset(pid: int):
    c = db(); c.execute("DELETE FROM event_presets WHERE id=?", (pid,)); c.commit(); c.close(); return {"ok": True}

@app.post("/api/event-lists")
async def save_event_list(req: Request):
    d = await req.json(); c = db()
    nm = (d.get("name") or "").strip()
    col = (d.get("color") or "#3b82f6").strip()
    if nm:
        c.execute("INSERT OR REPLACE INTO event_lists (name, color) VALUES (?, ?)", (nm, col))
        c.commit()
    c.close(); return {"ok": True}

@app.put("/api/event-lists/{old_name}")
async def update_event_list(old_name: str, req: Request):
    d = await req.json(); c = db()
    new_nm = (d.get("name") or old_name).strip() or old_name
    col = (d.get("color") or "#3b82f6").strip()
    if new_nm != old_name:
        c.execute("DELETE FROM event_lists WHERE name=?", (old_name,))
        c.execute("UPDATE events SET list_name=? WHERE list_name=?", (new_nm, old_name))
    c.execute("INSERT OR REPLACE INTO event_lists (name, color) VALUES (?, ?)", (new_nm, col))
    c.commit(); c.close(); return {"ok": True}

@app.delete("/api/event-lists/{name}")
def del_event_list(name: str):
    c = db()
    c.execute("DELETE FROM event_lists WHERE name=?", (name,))
    c.execute("UPDATE events SET list_name='Allgemein' WHERE list_name=?", (name,))
    c.commit(); c.close(); return {"ok": True}

@app.post("/api/events")
async def add_event(req: Request):
    d = await req.json(); c = db()
    ln = (d.get("list_name") or "Allgemein").strip() or "Allgemein"
    c.execute("INSERT OR IGNORE INTO event_lists (name, color) VALUES (?, ?)", (ln, "#3b82f6"))
    c.execute("INSERT INTO events (title, short_code, event_dt, end_dt, all_day, repeat, notify_ntfy, profile_id, list_name, color, hours) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (d["title"].strip(), (d.get("short_code") or "").strip()[:4], d["event_dt"], (d.get("end_dt") or "").strip(), 1 if d.get("all_day") else 0, d.get("repeat","none"), 1 if d.get("notify_ntfy", True) else 0, int(d.get("profile_id", 0)), ln, (d.get("color") or "").strip(), float(d.get("hours") or 0)))
    c.commit(); c.close(); return {"ok": True}

@app.put("/api/events/{eid}")
async def update_event(eid: int, req: Request):
    d = await req.json(); c = db()
    ln = (d.get("list_name") or "Allgemein").strip() or "Allgemein"
    c.execute("INSERT OR IGNORE INTO event_lists (name, color) VALUES (?, ?)", (ln, "#3b82f6"))
    c.execute("UPDATE events SET title=?, short_code=?, event_dt=?, end_dt=?, all_day=?, repeat=?, notify_ntfy=?, profile_id=?, list_name=?, color=?, hours=? WHERE id=?",
              (d["title"].strip(), (d.get("short_code") or "").strip()[:4], d["event_dt"], (d.get("end_dt") or "").strip(), 1 if d.get("all_day") else 0, d.get("repeat","none"), 1 if d.get("notify_ntfy", True) else 0, int(d.get("profile_id", 0)), ln, (d.get("color") or "").strip(), float(d.get("hours") or 0), eid))
    c.commit(); c.close(); return {"ok": True}

@app.delete("/api/events/{eid}")
def del_event(eid: int):
    c = db(); c.execute("DELETE FROM events WHERE id=?", (eid,)); c.commit(); c.close(); return {"ok": True}

@app.delete("/api/events")
def del_all_events():
    c = db(); c.execute("DELETE FROM events"); c.commit(); c.close(); return {"ok": True}

@app.post("/api/events/{eid}/snooze")
async def snooze_event(eid: int, req: Request):
    d = await req.json()
    mins = int(d.get("minutes", 60))
    c = db()
    row = c.execute("SELECT event_dt FROM events WHERE id=?", (eid,)).fetchone()
    if row:
        try:
            base = max(datetime.now(), datetime.strptime(row["event_dt"], "%Y-%m-%dT%H:%M"))
        except Exception:
            base = datetime.now()
        nxt = (base + timedelta(minutes=mins)).strftime("%Y-%m-%dT%H:%M")
        c.execute("UPDATE events SET event_dt=?, notified=0 WHERE id=?", (nxt, eid))
    c.commit(); c.close(); return {"ok": True}

def normalize_url(u: str) -> str:
    u = (u or "").strip()
    if not u: return ""
    if u.startswith(":"): return f"http://{get_check_ip()}{u}"
    if u.startswith("https://:"): return f"https://{get_host_ip()}{u[8:]}"
    if not u.startswith("http://") and not u.startswith("https://"):
        u = ("http://" if u.startswith(("127.", "192.168.", "10.", "172.", "localhost")) else "https://") + u
    return u

def normalize_ntfy(u: str) -> str:
    return normalize_url(u)

@app.post("/api/ntfy/test")
async def test_ntfy(req: Request):
    d = await req.json(); u = normalize_ntfy(d.get("url",""))
    if not u: return JSONResponse({"error": "Bitte zuerst eine ntfy-URL eintragen!"}, 400)
    try:
        async with httpx.AsyncClient(timeout=8.0, verify=False, follow_redirects=True) as client:
            r = await client.post(u, content="Testbenachrichtigung vom Home Dashboard!".encode("utf-8"), headers={"Title": "Home Dashboard Test"})
        if r.status_code >= 400:
            return JSONResponse({"error": f"HTTP {r.status_code}: {r.text[:120]}"}, 400)
        return {"ok": True}
    except Exception as e:
        return JSONResponse({"error": str(e)}, 500)
@app.post("/api/categories/order")
async def reorder_categories(req: Request):
    d = await req.json(); c = db()
    for idx, name in enumerate(d.get("order", list())):
        c.execute("INSERT OR REPLACE INTO categories (name, sort_order) VALUES (?, ?)", (name, idx))
    c.commit(); c.close(); return {"ok": True}

@app.post("/api/categories")
async def add_category(req: Request):
    d = await req.json(); name = d.get("name","").strip()
    if not name: return JSONResponse({"error": "Empty"}, 400)
    c = db(); mx = c.execute("SELECT COALESCE(MAX(sort_order),0)+1 FROM categories").fetchone()[0]
    c.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (name, mx))
    c.commit(); c.close(); return {"ok": True}

@app.put("/api/categories")
async def rename_category(req: Request):
    d = await req.json(); old_n, new_n = d.get("old","").strip(), d.get("new","").strip()
    if not old_n or not new_n: return JSONResponse({"error": "Empty"}, 400)
    c = db(); c.execute("UPDATE items SET category=? WHERE category=?", (new_n, old_n))
    c.execute("UPDATE OR REPLACE categories SET name=? WHERE name=?", (new_n, old_n))
    cleanup_empty_categories(c); c.commit(); c.close(); return {"ok": True}

@app.delete("/api/categories/{name}")
def del_category(name: str):
    c = db()
    if c.execute("SELECT COUNT(*) FROM items WHERE category=?", (name,)).fetchone()[0] > 0:
        c.close(); return JSONResponse({"error": "Not empty"}, 400)
    c.execute("DELETE FROM categories WHERE name=?", (name,)); c.commit(); c.close(); return {"ok": True}

@app.post("/api/setup/reset")
def reset_setup():
    c = db()
    c.execute("DELETE FROM profiles")
    c.commit(); c.close()
    return {"ok": True}

@app.post("/api/profiles")
async def add_profile(req: Request):
    d = await req.json(); c = db()
    cur = c.execute("INSERT INTO profiles (name) VALUES (?)", (d["name"],)); c.commit()
    pid = cur.lastrowid; c.close(); return {"id": pid}

@app.post("/api/profile/{pid}")
async def update_profile(pid: int, req: Request):
    d = await req.json(); c = db()
    for k in ("name", "theme", "lang", "tile_size", "avatar", "bg_image", "bg_dim", "card_bg", "card_txt", "accent_col", "accent_txt", "hidden", "accent_txt", "hidden", "hidden_ids", "order_ids"):
        if k in d:
            v = json.dumps(d[k]) if isinstance(d[k], list) else d[k]
            c.execute(f"UPDATE profiles SET {k}=? WHERE id=?", (v, pid))
    c.commit(); c.close(); return {"ok": True}

@app.delete("/api/profile/{pid}")
def del_profile(pid: int):
    c = db(); c.execute("DELETE FROM items WHERE profile_id=?", (pid,)); c.execute("DELETE FROM profiles WHERE id=?", (pid,))
    cleanup_empty_categories(c); c.commit(); c.close(); return {"ok": True}

@app.post("/api/items")
async def save_item(req: Request):
    d = await req.json(); c = db()
    cat = (d.get("category") or "").strip() or guess_category(d.get("name",""), "System")
    mx = c.execute("SELECT COALESCE(MAX(sort_order),0)+1 FROM categories").fetchone()[0]
    c.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (cat, mx))
    if d.get("id"):
        c.execute("UPDATE items SET kind=?,category=?,icon=?,name=?,sub=?,url=?,profile_id=? WHERE id=?",
                  (d["kind"], cat, d["icon"], d["name"], d.get("sub",""), d["url"], d.get("profile_id",0), d["id"]))
    else:
        c.execute("INSERT INTO items (profile_id,kind,category,icon,name,sub,url) VALUES (?,?,?,?,?,?,?)",
                  (d.get("profile_id",0), d["kind"], cat, d["icon"], d["name"], d.get("sub",""), d["url"]))
    cleanup_empty_categories(c); c.commit(); c.close(); return {"ok": True}

@app.post("/api/items/{iid}/move")
async def move_item(iid: int, req: Request):
    d = await req.json(); c = db(); new_cat = d.get("category","").strip()
    if new_cat:
        c.execute("UPDATE items SET category=? WHERE id=?", (new_cat, iid))
        cleanup_empty_categories(c)
    c.commit(); c.close(); return {"ok": True}

@app.delete("/api/items/apps")
def del_all_apps():
    c = db()
    c.execute("DELETE FROM items WHERE kind='app' AND profile_id IN (0, ?)", (target_pid,))
    cleanup_empty_categories(c)
    c.commit(); c.close()
    return {"ok": True}

@app.delete("/api/items/{iid}")
def del_item(iid: int):
    c = db(); c.execute("DELETE FROM items WHERE id=?", (iid,)); cleanup_empty_categories(c); c.commit(); c.close(); return {"ok": True}

@app.post("/api/settings")
async def save_settings(req: Request):
    d = await req.json(); c = db()
    for k, v in d.items(): c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (k, str(v)))
    c.commit(); c.close(); return {"ok": True}
@app.get("/api/icons")
async def list_icons():
    global ICON_CACHE
    if ICON_CACHE: return {"icons": ICON_CACHE}
    try:
        u = "https://cdn." + "js" + "delivr.net/gh/walkxcode/dashboard-icons/metadata.json"
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(u)
            if r.status_code == 200: ICON_CACHE = sorted(list(r.json().keys()))
    except Exception:
        ICON_CACHE = ["truenas","nextcloud","paperless-ngx","jellyfin","adguard-home","docker","vaultwarden"]
    return {"icons": ICON_CACHE}

@app.get("/api/icon/{slug}")
async def get_icon(slug: str):
    safe = "".join(ch for ch in slug if ch.isalnum() or ch in "-_")
    local_p = os.path.join(ICON_DIR, f"{safe}.png")
    if os.path.exists(local_p): return Response(open(local_p, "rb").read(), media_type="image/png")
    u = "https://cdn." + "js" + f"delivr.net/gh/walkxcode/dashboard-icons/png/{safe}.png"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(u)
            if r.status_code == 200:
                open(local_p, "wb").write(r.content)
                return Response(r.content, media_type="image/png")
    except Exception:
        pass
    return Response(status_code=404)

@app.get("/api/geocode")
async def geocode(q: str):
    u = "https://geocoding-api." + "open" + "-" + "meteo" + "." + "com/v1/search"
    async with httpx.AsyncClient(timeout=5.0) as client:
        r = await client.get(u, params={"name": q, "count": 5, "language": "de"})
    return r.json()

@app.get("/api/weather")
async def weather():
    c = db(); sets = {r["key"]: r["value"] for r in c.execute("SELECT * FROM settings").fetchall()}; c.close()
    u = normalize_url(sets.get("weather_url", ""))
    if not u: return {"disabled": True}
    lat, lon, city = sets.get("lat","52.52"), sets.get("lon","13.41"), sets.get("location_name","Berlin")
    u_req = u.replace("{lat}", lat).replace("{lon}", lon).replace("{city}", city)
    now_ts = datetime.now().strftime("%H:%M")
    try:
        async with httpx.AsyncClient(timeout=6.0) as client: raw = (await client.get(u_req)).json()
        if "latest" in raw:
            l = raw["latest"]
            return {"temp": l.get("temp"), "hum": l.get("hum"), "wind": l.get("wind"), "feels": l.get("feels"),
                    "rain": raw.get("stats",{}).get("rSum", 0), "forecast": raw.get("forecast",""), "ts": l.get("ts") or now_ts, "link": u.split("/api")[0]}
        if "current" in raw:
            cur = raw["current"]
            lnk = bytes.fromhex("68747470733a2f2f7777772e77696e64792e636f6d2f3f").decode() + f"{lat},{lon},11"
            return {"temp": cur.get("temperature_2m"), "hum": cur.get("relative_humidity_2m"), "wind": cur.get("wind_speed_10m"),
                    "feels": cur.get("apparent_temperature"), "rain": cur.get("precipitation", 0), "forecast": "Open-Meteo • " + city, "ts": cur.get("time","").replace("T"," ") or now_ts, "link": lnk}
        if "current_condition" in raw:
            cc = raw["current_condition"][0]
            desc = cc.get("lang_de",[{}])[0].get("value") or cc.get("weatherDesc",[{}])[0].get("value","")
            lnk = bytes.fromhex("68747470733a2f2f777474722e696e2f").decode() + f"{city}"
            return {"temp": cc.get("temp_C"), "hum": cc.get("humidity"), "wind": cc.get("windspeedKmph"),
                    "feels": cc.get("FeelsLikeC"), "rain": cc.get("precipMM", 0), "forecast": desc + " • " + city, "ts": cc.get("localObsDateTime") or now_ts, "link": lnk}
        return {"error": "Unknown format"}
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/upload/{kind}/{pid}")
async def upload_media(kind: str, pid: int, file: UploadFile = File(...)):
    os.makedirs("/data/uploads", exist_ok=True)
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"): ext = ".png"
    fn = f"{kind}_{pid}_{int(datetime.now().timestamp())}{ext}"
    open(os.path.join("/data/uploads", fn), "wb").write(await file.read())
    url = f"/uploads/{fn}"
    c = db()
    col = "avatar" if kind == "avatar" else "bg_image"
    c.execute(f"UPDATE profiles SET {col}=? WHERE id=?", (url, pid))
    c.commit(); c.close()
    return {"url": url}

@app.get("/uploads/{fn}")
def serve_upload(fn: str):
    fp = os.path.join("/data/uploads", os.path.basename(fn))
    if not os.path.exists(fp): return Response(status_code=404)
    mt = "image/png" if fp.endswith(".png") else "image/jpeg"
    return Response(open(fp, "rb").read(), media_type=mt)
def get_npm_domains() -> dict[int, str]:
    mapping = {}
    for root_dir in ("/mnt/daten/apps", "/mnt/.ix-apps", "/var/lib/docker/volumes"):
        if not os.path.exists(root_dir): continue
        for r, _, files in os.walk(root_dir):
            if "database.sqlite" in files:
                dbp = os.path.join(r, "database.sqlite")
                try:
                    nc = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True)
                    rows = nc.execute("SELECT domain_names, forward_port, ssl_forced FROM proxy_host WHERE enabled=1").fetchall()
                    for doms_json, fport, ssl in rows:
                        doms = json.loads(doms_json)
                        if doms and fport:
                            proto = "https" if ssl else "http"
                            mapping[int(fport)] = f"{proto}://{doms[0]}"
                    nc.close()
                    if mapping: return mapping
                except Exception:
                    pass
    return mapping

@app.get("/api/docker/scan")
async def docker_scan():
    sock = "/var/run/docker.sock"
    if not os.path.exists(sock): return {"error": "No docker socket"}
    c = db(); ex = {r["url"] for r in c.execute("SELECT url FROM items").fetchall()}; c.close()
    npm_map = get_npm_domains()
    hip = get_host_ip()
    skip = ("postgres", "redis", "valkey", "gotenberg", "tika", "autoheal", "tailscale", "home-dashboard")
    found = list()
    try:
        tr = httpx.AsyncHTTPTransport(uds=sock)
        async with httpx.AsyncClient(transport=tr, base_url="http://docker") as cl:
            cts = (await cl.get("/containers/json")).json()
        for ct in cts:
            nm = ((ct.get("Names") or list())[0] if ct.get("Names") else "").lstrip("/")
            if any(s in nm.lower() for s in skip): continue
            cln = nm.replace("ix-", "").split("-")[0] if nm.startswith("ix-") else nm
            pts = sorted(p["PublicPort"] for p in (ct.get("Ports") or list()) if p.get("PublicPort") not in (None, 53, 80, 443))
            if not pts: continue
            port = pts[0]
            u = npm_map.get(port) or (f"http://{hip}:{port}" if hip else f":{port}")
            t = cln.capitalize()
            found.append({"name": t, "slug": SLUG_ALIASES.get(cln.lower(), cln.lower()), "port": port, "url": u, "category": guess_category(t, "System"), "exists": any(u in e or f":{port}" in e for e in ex)})
        if any(((ct.get("Names") or [""])[0]).lstrip("/").startswith("ix-") for ct in cts):
            tn_port = ":8080" if any(p.get("PublicPort") == 80 for ct in cts for p in (ct.get("Ports") or [])) else ""
            tn_u = f"http://{hip}{tn_port}" if hip else f"http://{tn_port}"
            found.insert(0, {"name": "TrueNAS SCALE", "slug": "truenas", "port": 80, "url": tn_u, "category": "System", "exists": any(tn_u == e.rstrip("/") or "truenas" in e.lower() for e in ex)})
        return {"apps": found, "host_ip": hip}
    except Exception as e:
        return {"error": str(e)}

@app.post("/api/docker/auto-setup")
async def docker_auto_setup(req: Request):
    d = await req.json()
    reset_all = bool(d.get("reset", False))
    target_pid = int(d.get("profile_id", 0))
    sock = "/var/run/docker.sock"
    if not os.path.exists(sock): return JSONResponse({"error": "No docker socket"}, 400)
    await list_icons()
    npm_map = get_npm_domains()
    hip = get_host_ip()
    skip = ("postgres", "redis", "valkey", "gotenberg", "tika", "autoheal", "tailscale", "home-dashboard")
    c = db()
    if reset_all:
        c.execute("DELETE FROM items WHERE kind='app' AND profile_id IN (0, ?)", (target_pid,))
        cleanup_empty_categories(c)
    existing_urls = {r["url"] for r in c.execute("SELECT url FROM items").fetchall()}
    added = 0
    try:
        tr = httpx.AsyncHTTPTransport(uds=sock)
        async with httpx.AsyncClient(transport=tr, base_url="http://docker") as cl:
            cts = (await cl.get("/containers/json")).json()
        for ct in cts:
            nm = ((ct.get("Names") or list())[0] if ct.get("Names") else "").lstrip("/")
            if any(s in nm.lower() for s in skip): continue
            cln = nm.replace("ix-", "").split("-")[0] if nm.startswith("ix-") else nm
            pts = sorted(p["PublicPort"] for p in (ct.get("Ports") or list()) if p.get("PublicPort") not in (None, 53, 80, 443))
            if not pts: continue
            port = pts[0]
            u = npm_map.get(port) or (f"http://{hip}:{port}" if hip else f":{port}")
            if any(u in e or f":{port}" in e for e in existing_urls): continue
            title = cln.capitalize()
            slug = SLUG_ALIASES.get(cln.lower(), cln.lower())
            cat = guess_category(title, "System")
            ico = f"icon:{slug}" if slug in ICON_CACHE else "🐳"
            mx = c.execute("SELECT COALESCE(MAX(sort_order),0)+1 FROM categories").fetchone()[0]
            c.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (cat, mx))
            c.execute("INSERT INTO items (profile_id,kind,category,icon,name,sub,url) VALUES (0,'app',?,?,?,'Docker App',?)",
                      (cat, ico, title, u))
            existing_urls.add(u)
            added += 1
        c.commit(); c.close()
        return {"ok": True, "added": added}
    except Exception as e:
        c.close()
        return JSONResponse({"error": str(e)}, 500)

from html.parser import HTMLParser
from html import escape

class BookmarkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.folder_stack = []
        self.in_h3 = False
        self.in_a = False
        self.cur_href = ""
        self.cur_text = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        t = tag.lower()
        if t == "h3":
            self.in_h3 = True; self.cur_text = []
        elif t == "a":
            self.in_a = True; self.cur_text = []; self.cur_href = dict(attrs).get("href", "")

    def handle_endtag(self, tag):
        t = tag.lower()
        if t == "h3" and self.in_h3:
            self.in_h3 = False
            name = "".join(self.cur_text).strip()
            skip = ("bookmarks", "lesezeichen", "bookmarks bar", "lesezeichen-symbolleiste", "bookmarks menu", "lesezeichen-menü", "other bookmarks", "weitere lesezeichen")
            self.folder_stack.append(name if name and name.lower() not in skip else "")
        elif t == "a" and self.in_a:
            self.in_a = False
            title = "".join(self.cur_text).strip()
            cat = next((f for f in reversed(self.folder_stack) if f), "Lesezeichen")
            if self.cur_href.startswith(("http://", "https://")) and title:
                self.links.append((cat, title, self.cur_href))
        elif t == "dl" and self.folder_stack:
            self.folder_stack.pop()

    def handle_data(self, data):
        if self.in_h3 or self.in_a: self.cur_text.append(data)

BM_CATS = {
    "youtube": "Medien & Streaming", "netflix": "Medien & Streaming", "twitch": "Medien & Streaming", "spotify": "Medien & Streaming",
    "github": "Technik & IT", "gitlab": "Technik & IT", "truenas": "Technik & IT", "docker": "Technik & IT", "heise": "Technik & IT", "golem": "Technik & IT",
    "amazon": "Shopping", "ebay": "Shopping", "idealo": "Shopping", "geizhals": "Shopping",
    "paypal": "Finanzen", "sparkasse": "Finanzen", "ing": "Finanzen", "dkb": "Finanzen",
    "tagesschau": "Nachrichten", "spiegel": "Nachrichten", "zeit": "Nachrichten", "wikipedia": "Wissen",
    "wetter": "Wetter & Funk", "dwd": "Wetter & Funk", "windy": "Wetter & Funk", "qrz": "Wetter & Funk", "darc": "Wetter & Funk", "websdr": "Wetter & Funk"
}

def guess_bm_category(title: str, url: str, folder: str) -> str:
    if folder and folder != "Lesezeichen": return folder
    comb = (title + " " + url).lower()
    for k, cat in BM_CATS.items():
        if k in comb: return cat
    return guess_category(comb, "Lesezeichen")

def guess_bm_icon(title: str, url: str) -> str:
    comb = (title + " " + url).lower()
    for slug in ICON_CACHE:
        if len(slug) >= 4 and slug in comb: return f"icon:{slug}"
    return "🔖"

@app.post("/api/bookmarks/preview")
async def preview_bookmarks(file: UploadFile = File(...)):
    raw = (await file.read()).decode("utf-8", errors="ignore")
    parser = BookmarkParser(); parser.feed(raw)
    await list_icons()
    c = db(); existing = {r["url"] for r in c.execute("SELECT url FROM items").fetchall()}; c.close()
    res = [{"title": t[:60], "url": u, "category": guess_bm_category(t, u, f), "icon": guess_bm_icon(t, u), "exists": u in existing} for f, t, u in parser.links]
    return {"bookmarks": res}

@app.post("/api/bookmarks/import-batch")
async def import_bookmarks_batch(req: Request):
    d = await req.json()
    c = db()
    existing = {r["url"]: r["id"] for r in c.execute("SELECT id, url FROM items").fetchall()}
    added = 0
    for it in d.get("bookmarks", list()):
        url, title = (it.get("url") or "").strip(), (it.get("title") or "").strip()
        cat = (it.get("category") or "Lesezeichen").strip() or "Lesezeichen"
        ico = (it.get("icon") or "🔖").strip() or "🔖"
        if not url or not title: continue
        mx = c.execute("SELECT COALESCE(MAX(sort_order),0)+1 FROM categories").fetchone()[0]
        c.execute("INSERT OR IGNORE INTO categories (name, sort_order) VALUES (?, ?)", (cat, mx))
        if url in existing:
            c.execute("UPDATE items SET name=?, category=?, icon=? WHERE id=?", (title[:60], cat, ico, existing[url]))
        else:
            c.execute("INSERT INTO items (profile_id,kind,category,icon,name,sub,url) VALUES (0,'bookmark',?,?,?,'',?)", (cat, ico, title[:60], url))
            existing[url] = -1
        added += 1
    c.commit(); c.close()
    return {"ok": True, "added": added}

@app.get("/api/bookmarks/export")
def export_bookmarks():
    c = db()
    rows = c.execute("SELECT category, name, url FROM items WHERE kind='bookmark' ORDER BY category, id").fetchall()
    c.close()
    by_cat = {}
    for r in rows: by_cat.setdefault(r["category"], []).append((r["name"], r["url"]))
    lines = ["<!DOCTYPE NETSCAPE-Bookmark-file-1>", '<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">', "<TITLE>Home Dashboard Bookmarks</TITLE>", "<H1>Bookmarks</H1>", "<DL><p>"]
    for cat, items in by_cat.items():
        lines.append(f"    <DT><H3>{escape(cat)}</H3>")
        lines.append("    <DL><p>")
        for name, url in items:
            lines.append(f'        <DT><A HREF="{escape(url)}">{escape(name)}</A>')
        lines.append("    </DL><p>")
    lines.append("</DL><p>")
    fn = f"home-dashboard-bookmarks-{datetime.now().strftime('%Y%m%d')}.html"
    return Response(chr(10).join(lines), media_type="text/html", headers={"Content-Disposition": f"attachment; filename={fn}"})

@app.get("/api/backup")
def backup():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf: zf.write(DB, "dashboard.db")
    buf.seek(0)
    fn = f"home-dashboard-backup-{datetime.now().strftime('%Y%m%d')}.zip"
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition": f"attachment; filename={fn}"})

@app.post("/api/restore")
async def restore(file: UploadFile = File(...)):
    raw = await file.read()
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        if "dashboard.db" in zf.namelist():
            with open(DB, "wb") as f: f.write(zf.read("dashboard.db"))
    return {"ok": True}
