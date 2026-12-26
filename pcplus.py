"""Güncelleme bildirimi, ayar yedeği, zamanlı rutinler, pil/disk uyarısı."""
import base64
import ctypes
import hashlib
import json
import os
import re
import shutil
import threading
import time

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# izin anahtarları yedekten geri yüklenmez: elle açılmalı
NO_RESTORE = ("groq_key", "remote_code", "remote_enabled", "remote_allow_close", "agent_enabled", "lan_transfer")


def _dir(app):
    return os.path.dirname(app.cfg_path)


def _schedule(app, data=None):
    path = os.path.join(_dir(app), "schedule.json")
    if data is not None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        return data
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def check_update(app):
    try:
        tag = requests.get(f"https://api.github.com/repos/{app.repo}/releases/latest",
                           timeout=15).json().get("tag_name", "")
        num = lambda v: tuple(int(x) for x in re.findall(r"\d+", v))
        if tag and num(tag) > num(app.version):
            return f"Yeni sürüm var: {tag}\nhttps://github.com/{app.repo}/releases/latest"
        return ""
    except Exception:
        return None


def find_phone(app):
    code = "".join(c for c in str(app.cfg.get("remote_code", "")).upper() if c.isalnum())
    if not code:
        return "Önce telefonu eşleştir."
    sha = lambda s: hashlib.sha256(s.encode()).digest()
    nonce = os.urandom(12)
    body = base64.b64encode(nonce + AESGCM(sha("findkey" + code)).encrypt(nonce, str(int(time.time())).encode(), None))
    relay = (app.cfg.get("remote_relay") or "https://ntfy.sh").strip().rstrip("/")
    try:
        requests.post(f"{relay}/kfind{sha('find' + code)[:16].hex()}", data=body, timeout=15).raise_for_status()
    except Exception:
        return "Telefona ulaşılamadı."
    return "Alarm isteği gönderildi. Telefonda “Telefonumu bul” açıksa birkaç saniyede çalar."


def command(app, t):
    if t in ("telefonumu bul", "telefonu bul"):
        return find_phone(app)
    backup = os.path.join(os.path.expanduser("~"), "Documents", "Karrivan-yedek.json")
    if t in ("güncelleme kontrol", "güncelleme var mı"):
        r = check_update(app)
        return "Güncelleme kontrol edilemedi." if r is None else r or "Sürümün güncel."
    if t == "ayar yedeği al":
        os.makedirs(os.path.dirname(backup), exist_ok=True)
        with open(backup, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in app.cfg.items() if k not in ("groq_key", "remote_code")},
                      f, ensure_ascii=False, indent=1)
        return f"Yedek alındı (anahtarlar hariç): {backup}"
    if t == "ayar yedeğini yükle":
        try:
            with open(backup, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return "Yedek dosyası bulunamadı ya da bozuk."
        for k, v in data.items():
            if k in app.cfg and k not in NO_RESTORE and type(v) is type(app.cfg[k]):
                app.cfg[k] = v
        app.save_settings()
        return "Yedek yüklendi. Uygulamayı yeniden başlat."
    m = re.match(r"^rutin zamanla (.+) ([01]?\d|2[0-3])[:.]([0-5]\d)$", t)
    if m:
        data = _schedule(app)
        data[m[1]] = f"{int(m[2]):02d}:{m[3]}"
        _schedule(app, data)
        return f"“{m[1]}” her gün {data[m[1]]} saatinde çalışacak (uygulama açıkken)."
    if t.startswith("rutin zamanını sil "):
        data = _schedule(app)
        if data.pop(t[19:].strip(), None) is None:
            return "Bu rutin zamanlanmamış."
        _schedule(app, data)
        return "Zamanlama silindi."
    return None


class _Power(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("percent", ctypes.c_ubyte),
                ("saver", ctypes.c_byte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]


def _loop(app):
    say = lambda text: app.ui(lambda: app.add_msg("🔔", text))
    news = check_update(app)
    if news:
        say(news)
    ran, warned = set(), set()
    while True:
        try:
            now, today = time.strftime("%H:%M"), time.strftime("%Y-%m-%d")
            for name, at in _schedule(app).items():
                if at == now and (name, today) not in ran:
                    ran.add((name, today))
                    say(app.routine_command(name) or f"“{name}” adlı rutin bulunamadı.")
            p = _Power()
            low = bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p))) and p.ac == 0 and p.percent <= 20
            full = shutil.disk_usage(os.path.expanduser("~")).free < 5 * 1024 ** 3
            for key, bad, text in (("pil", low, f"Pil azaldı: %{p.percent}"), ("disk", full, "Diskte 5 GB'tan az yer kaldı.")):
                if bad and key not in warned:
                    warned.add(key)
                    say(text)
                elif not bad:
                    warned.discard(key)
        except Exception:
            pass
        time.sleep(20)


def start(app):
    threading.Thread(target=_loop, args=(app,), daemon=True).start()
