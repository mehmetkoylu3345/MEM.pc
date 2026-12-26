# -*- coding: utf-8 -*-
"""Telefondan bilgisayarı yönetme (MEM-PC).

Nasıl çalışır:
- PC bir eşleştirme kodu üretir (25 karakter). Telefon aynı kodu girer.
- Kodtan iki gizli kanal adı ve bir AES-256 anahtarı türetilir. Kodun kendisi ağa hiç çıkmaz.
- Komutlar AES-GCM ile şifrelenip ntfy tarzı bir aktarım sunucusundan (varsayılan ntfy.sh) geçer.
  Sunucu yalnızca şifreli metni görür; kodu bilmeyen biri komut üretemez.
- Yalnızca aşağıdaki izinli komutlar çalışır. Rastgele kabuk komutu ya da tuş yazdırma YOKTUR.
"""
import os
import re
import json
import time
import hmac
import base64
import hashlib
import secrets
import socket
import ctypes
import threading
import subprocess
import webbrowser
import collections
import ipaddress
import urllib.parse

import requests
import keyboard
import pyperclip
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import securestore
from screen_agent import BLOCKED_APPS

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 31 karakter; I, L, O, 0, 1 yok
CODE_LEN = 25
DEFAULT_RELAY = "https://ntfy.sh"
TS_WINDOW = 300          # telefon saati ile sunucu saati arasında izin verilen fark (sn)
PC_CLOCK_WINDOW = 600    # telefon saati ile PC saati arasında izin verilen fark (sn)
RATE_LIMIT = 30          # dakikada en fazla komut
SEEN_TTL = 3600          # işlenen komut kimliklerinin saklanma süresi (sn)
AAD_CMD = b"mem1c"
AAD_RES = b"mem1r"
POWER_CMDS = {"sleep", "shutdown", "restart"}


# ---------------------------------------------------------------- kod ve şifreleme
def new_code():
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def normalize(code):
    return re.sub(r"[^A-Za-z0-9]", "", code or "").upper()


def valid(code):
    c = normalize(code)
    return len(c) == CODE_LEN and all(ch in ALPHABET for ch in c)


def pretty(code):
    c = normalize(code)
    return "-".join(c[i:i + 5] for i in range(0, len(c), 5))


def derive(code):
    ikm = normalize(code).encode("ascii")

    def h(label):
        return hmac.new(ikm, label, hashlib.sha256).digest()

    return {
        "topic_c": "mem-" + h(b"mem/topic/cmd").hex()[:32],
        "topic_r": "mem-" + h(b"mem/topic/res").hex()[:32],
        "key": h(b"mem/key/aes256"),
    }


def seal(key, obj, aad):
    nonce = os.urandom(12)
    data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ct = AESGCM(key).encrypt(nonce, data, aad)
    return base64.urlsafe_b64encode(nonce + ct).rstrip(b"=").decode("ascii")


def unseal(key, text, aad):
    s = text.strip()
    raw = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], aad).decode("utf-8"))


def relay_ok(url):
    """Aktarım adresi https olmalı; http yalnızca yerel/özel ağ adreslerinde kabul edilir."""
    try:
        u = urllib.parse.urlparse(url)
        host = u.hostname
    except Exception:
        return False
    if not host:
        return False
    if u.scheme == "https":
        return True
    if u.scheme == "http":
        if host in ("localhost", "127.0.0.1", "::1"):
            return True
        try:
            ip = ipaddress.ip_address(host)
            return ip.is_private or ip.is_loopback
        except ValueError:
            return False
    return False


def clip_text(t, limit=1200):
    t = str(t)
    return t if len(t) <= limit else t[:limit - 1] + "…"


def tl(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


# ---------------------------------------------------------------- dinleyici
class RemoteAgent:
    def __init__(self, app):
        self.app = app
        self.gen = 0
        self.status = "Kapalı"
        self._times = collections.deque(maxlen=100)
        self._clock_warn = 0.0
        d = getattr(app, "data_dir", None)
        self.seen_path = os.path.join(d, "remote_seen.json") if d else None
        self.audit_path = os.path.join(d, "remote.log") if d else None
        self.seen = {}
        if self.seen_path:
            data = securestore.read_json_safe(self.seen_path, {})
            now = time.time()
            if isinstance(data, dict):
                self.seen = {str(k): float(v) for k, v in data.items() if isinstance(v, (int, float)) and now - v < SEEN_TTL}

    def relay(self):
        return (self.app.cfg.get("remote_relay") or DEFAULT_RELAY).strip().rstrip("/")

    def verify(self):
        return self.app.cfg.get("ssl_verify", True)

    def configure(self):
        """Ayarlar değişince çağrılır: dinleyiciyi (yeniden) başlatır ya da durdurur."""
        self.gen += 1
        cfg = self.app.cfg
        if cfg.get("remote_enabled") and valid(cfg.get("remote_code")) and not relay_ok(self.relay()):
            self.status = "Aktarım adresi https:// ile başlamalı (yerel ağ adresleri hariç)"
        elif cfg.get("remote_enabled") and valid(cfg.get("remote_code")):
            self.status = "Bağlanıyor..."
            threading.Thread(target=self._loop, args=(self.gen,), daemon=True).start()
        else:
            self.status = "Kapalı"

    def _loop(self, gen):
        k = derive(self.app.cfg["remote_code"])
        since = "10s"
        backoff = 3
        while gen == self.gen:
            try:
                url = f"{self.relay()}/{k['topic_c']}/json?since={since}"
                with requests.get(url, stream=True, timeout=(10, 75), verify=self.verify()) as r:
                    if r.status_code != 200:
                        raise RuntimeError(f"HTTP {r.status_code}")
                    if gen == self.gen:
                        self.status = "Bağlı ✅"
                    backoff = 3
                    for line in r.iter_lines(chunk_size=1):
                        if gen != self.gen:
                            return
                        if not line:
                            continue
                        ev = json.loads(line)
                        if ev.get("time"):
                            since = str(int(ev["time"]))
                        if ev.get("event") == "message":
                            self._handle(k, ev.get("message", ""), int(ev.get("time") or 0))
            except Exception as e:
                if gen != self.gen:
                    return
                self.status = f"Bağlantı yok ({type(e).__name__}), yeniden denenecek"
            if gen != self.gen:
                return
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)

    def _handle(self, k, msg, ev_time):
        try:
            d = unseal(k["key"], msg, AAD_CMD)
        except Exception:
            return  # bozuk ya da başkasının mesajı
        mid = str(d.get("id", ""))
        try:
            ts = float(d.get("ts", 0))
        except Exception:
            return
        if not mid or mid in self.seen:
            return
        if ev_time and abs(ev_time - ts) > TS_WINDOW:
            return  # eski (tekrar oynatılmış) komut
        now = time.time()
        if abs(now - ts) > PC_CLOCK_WINDOW:
            if now - self._clock_warn > 60:
                self._clock_warn = now
                self.app.add_msg("⚠️", "Telefon komutu reddedildi: PC ve telefon saatleri 10 dakikadan fazla farklı. Windows saatini senkronize et.")
            return
        self.seen = {m: t for m, t in self.seen.items() if now - t < SEEN_TTL}
        self.seen[mid] = now
        if self.seen_path:
            try:
                securestore.write_json_atomic(self.seen_path, self.seen)
            except Exception:
                pass
        while self._times and now - self._times[0] > 60:
            self._times.popleft()
        if len(self._times) >= RATE_LIMIT:
            self._publish(k, mid, False, "Çok fazla komut gönderildi, biraz bekle.")
            return
        self._times.append(now)
        cmd = str(d.get("cmd", ""))
        args = d.get("args") or {}
        if not isinstance(args, dict):
            args = {}
        self.app.add_msg("📱", f"Telefon komutu: {cmd}" + (f" {args.get('name') or args.get('text') or args.get('url') or args.get('task') or ''}".rstrip()))
        if cmd == "agent":
            self._start_agent(k, mid, args)
            return
        try:
            ok, text = execute(self.app, cmd, args)
        except Exception as e:
            ok, text = False, f"Hata: {e}"
        self.app.add_msg("📱", ("✅ " if ok else "⚠️ ") + ("Pano telefona gönderildi." if cmd == "get_clip" and ok else "Hafıza eşitlendi." if cmd == "mem_sync" and ok else "Wi-Fi aktarımı hazır." if cmd == "lan_start" and ok else "Dosya telefona hazırlandı." if cmd == "pull_file" and ok else "Listeler eşitlendi." if cmd == "list_sync" and ok else clip_text(text, 300)))
        self._audit(cmd, args, ok)
        self._publish(k, mid, ok, text)

    def _audit(self, cmd, args, ok):
        """Çalışan her telefon komutunu remote.log'a yazar (yalnızca komut adı ve kısa hedef; gizli veri yok)."""
        if not self.audit_path:
            return
        try:
            if os.path.exists(self.audit_path) and os.path.getsize(self.audit_path) > 256 * 1024:
                os.replace(self.audit_path, self.audit_path + ".old")
            target = str(args.get("name") or args.get("url") or "")[:60] if cmd not in ("say", "clip", "agent", "find_file") else ""
            with open(self.audit_path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {cmd} {target} {'ok' if ok else 'red/hata'}\n")
        except Exception:
            pass

    def _publish(self, k, mid, ok, text, final=True):
        reply = {"id": mid, "ok": bool(ok), "text": clip_text(text), "ts": int(time.time())}
        if not final:
            reply["final"] = False
        try:
            requests.post(f"{self.relay()}/{k['topic_r']}", data=seal(k["key"], reply, AAD_RES).encode("ascii"),
                          headers={"Content-Type": "text/plain"}, timeout=15, verify=self.verify())
        except Exception as e:
            self.status = f"Cevap gönderilemedi ({type(e).__name__})"

    def _start_agent(self, k, mid, args):
        """Uzun süren ekran ajanı görevi: ilerleme mesajları (final=false), sonunda tek bitiş mesajı."""
        task = str(args.get("task", "")).strip()[:500]
        last = [0.0]

        def progress(text):
            now = time.time()
            if now - last[0] >= 3:
                last[0] = now
                self._publish(k, mid, True, text, final=False)

        def done(text, ok):
            self._publish(k, mid, ok, text)

        started, msg = self.app.agent.start(task, "remote", progress, done)
        if not started:
            self._publish(k, mid, False, msg)


# ---------------------------------------------------------------- komutlar
def _clamp(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except Exception:
        return default


def save_file(name, data):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(name or "dosya")).strip(". ")[-100:] or "dosya"
    folder = os.path.join(os.path.expanduser("~"), "Downloads", "Karrivan")
    os.makedirs(folder, exist_ok=True)
    stem, ext = os.path.splitext(name)
    path, i = os.path.join(folder, name), 1
    while os.path.exists(path):
        path, i = os.path.join(folder, f"{stem} ({i}){ext}"), i + 1
    with open(path, "wb") as f:  # yalnızca kaydedilir, açılmaz
        f.write(data)
    return path


def lan_receive(app, server, key, name):
    """Tek dosya alır; yalnızca doğru anahtarla şifrelenmiş veri kabul edilir."""
    deadline = time.time() + 90
    with server:
        while time.time() < deadline:
            try:
                server.settimeout(max(1, deadline - time.time()))
                conn, peer = server.accept()
                with conn:
                    if not ipaddress.ip_address(peer[0]).is_private:
                        continue
                    conn.settimeout(20)
                    buf = bytearray()
                    while len(buf) <= 31_500_000:
                        part = conn.recv(65536)
                        if not part:
                            break
                        buf += part
                    data = AESGCM(key).decrypt(bytes(buf[:12]), bytes(buf[12:]), b"mem1f")
                    path = save_file(name, data)
                    conn.sendall(("Kaydedildi: " + path).encode("utf-8"))
                app.ui(lambda: app.add_msg("📥", "Dosya alındı: " + path))
                return
            except Exception:
                continue


def execute(app, cmd, args):
    """İzinli komutları çalıştırır. (başarılı_mı, metin) döner."""
    cfg = app.cfg
    if cmd in POWER_CMDS and not cfg.get("remote_allow_power"):
        return False, "Uzaktan kapatma/uyutma PC'de kapalı. PC'deki Ayarlar > Telefon bağlantısı bölümünden açabilirsin."

    if cmd == "agent_stop":
        app.agent.stop()
        return True, "Offhand durduruluyor."
    if cmd == "agent_status":
        return True, ("Offhand çalışıyor: " + app.agent.status) if app.agent.running else "Offhand boşta."
    if cmd == "ping":
        return True, f"{socket.gethostname()} açık ve bağlı."
    if cmd == "status":
        return True, app.sysinfo_command("sistem bilgisi") or "Bilgi alınamadı."
    if cmd == "lock":
        ctypes.windll.user32.LockWorkStation()
        return True, "Bilgisayar kilitlendi."
    if cmd in ("volume_up", "volume_down"):
        n = _clamp(args.get("steps", 5), 1, 25, 5)
        for _ in range(n):
            keyboard.send("volume up" if cmd == "volume_up" else "volume down")
        return True, "Ses artırıldı." if cmd == "volume_up" else "Ses azaltıldı."
    if cmd == "mute":
        keyboard.send("volume mute")
        return True, "Ses açıldı/kapatıldı."
    media = {"play_pause": "play/pause media", "next": "next track", "prev": "previous track", "stop": "stop media"}
    if cmd in media:
        keyboard.send(media[cmd])
        return True, "Medya komutu gönderildi."
    if cmd == "list_apps":
        return True, ", ".join(sorted(cfg["apps"])) or "Liste boş."
    if cmd in ("open_app", "close_app"):
        name = tl(str(args.get("name", ""))).strip()
        best = app.find_app(name) if name else None
        if not best:
            return False, "Bu program listede yok. Kullanılabilir: " + ", ".join(sorted(cfg["apps"]))
        if cmd == "open_app":
            base = best[1].strip().strip('"').replace("/", "\\").split("\\")[-1].lower()
            if best[0] in BLOCKED_APPS or base in BLOCKED_APPS:
                return False, "Komut satırı ve sistem araçları uzaktan açılmaz."
            app.open_target(best[1])
            return True, f"{best[0]} açılıyor."
        if not cfg.get("remote_allow_close", True):
            return False, "Uzaktan program kapatma PC'de kapalı."
        exe = app.proc_name(best[1])
        if not exe:
            return False, f"{best[0]} kapatılamaz."
        r = subprocess.run(["taskkill", "/IM", exe], capture_output=True, creationflags=0x08000000)
        return (r.returncode == 0), (f"{best[0]} kapatıldı." if r.returncode == 0 else f"{best[0]} çalışmıyor ya da kapatılamadı.")
    if cmd == "open_url":
        url = str(args.get("url", "")).strip()
        if not re.match(r"^https?://", url, re.I):
            return False, "Yalnızca http veya https adresleri açılır."
        webbrowser.open(url)
        return True, "Adres açıldı."
    if cmd == "say":
        text = str(args.get("text", "")).strip()[:300]
        if not text:
            return False, "Mesaj boş."
        app.remote_say(text)
        return True, "Mesaj PC'de gösterildi ve okundu."
    if cmd == "clip":
        text = str(args.get("text", ""))[:2000]
        if not text:
            return False, "Metin boş."
        pyperclip.copy(text)
        return True, "Metin PC panosuna kopyalandı."
    if cmd == "get_clip":
        text = str(pyperclip.paste() or "")[:2000]
        return (True, text) if text else (False, "PC panosunda metin yok.")
    if cmd == "mem_sync":
        theirs = [str(x).strip()[:300] for x in (args.get("items") or []) if str(x).strip()]
        mine = list(cfg["memory"])
        for x in theirs:
            if x not in cfg["memory"]:
                cfg["memory"].append(x)
        app.save_settings()
        back = []
        for x in reversed(mine):  # en yeniler önce, cevap sınırına sığdığı kadar
            if x not in theirs and len(json.dumps(back + [x], ensure_ascii=False)) <= 1150:
                back.append(x)
        return True, json.dumps(back, ensure_ascii=False)
    if cmd == "list_sync":
        import extras
        theirs = args.get("lists") or {}
        mine = extras.lists_load(app)
        back = {}
        for name, items in mine.items():
            for x in items:
                if x in theirs.get(name, []):
                    continue
                trial = {k: list(v) for k, v in back.items()}
                trial.setdefault(name, []).append(x)
                if len(json.dumps(trial, ensure_ascii=False)) <= 1150:
                    back = trial
        for name, items in theirs.items():
            dst = mine.setdefault(str(name)[:40], [])
            dst += [str(x)[:200] for x in items if str(x)[:200] not in dst]
        extras.lists_save(app, mine)
        return True, json.dumps(back, ensure_ascii=False)
    if cmd == "notif_show":
        text = str(args.get("text") or "").strip()[:1500]
        if not text:
            return False, "Özet boş."
        app.ui(lambda: app.add_msg("🔔", "Telefon bildirimleri:\n" + text))
        return True, "Özet bilgisayarda gösterildi."
    if cmd == "lan_start":
        if not app.cfg.get("lan_transfer"):
            return False, "Bilgisayarda Wi-Fi ile dosya alımı kapalı (Ayarlar > Telefon)."
        key = base64.b64decode(args.get("key") or "")
        if len(key) != 32:
            return False, "Geçersiz anahtar."
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.168.255.255", 9))
            ip = probe.getsockname()[0]
        server = socket.socket()
        server.bind((ip, 0))
        server.listen(1)
        threading.Thread(target=lan_receive, args=(app, server, key, args.get("name")), daemon=True).start()
        return True, json.dumps({"ip": ip, "port": server.getsockname()[1]})
    if cmd == "pull_file":
        # yalnızca bu klasöre elle konan dosyalar telefona verilir
        folder = os.path.join(os.path.expanduser("~"), "Downloads", "Karrivan", "Gonder")
        os.makedirs(folder, exist_ok=True)
        files = [e for e in os.scandir(folder) if e.is_file(follow_symlinks=False)]
        if not files:
            return False, "Gönderilecek dosya yok. Dosyayı şu klasöre koy: " + folder
        newest = max(files, key=lambda e: e.stat().st_mtime)
        if newest.stat().st_size > 2_000_000:
            return False, "Dosya 2 MB'tan büyük."
        key = base64.b64decode(args.get("key") or "")
        if len(key) != 32:
            return False, "Geçersiz anahtar."
        nonce = os.urandom(12)
        with open(newest.path, "rb") as f:
            body = nonce + AESGCM(key).encrypt(nonce, f.read(), b"mem1f")
        relay = (app.cfg.get("remote_relay") or DEFAULT_RELAY).strip().rstrip("/")
        r = requests.put(f"{relay}/kf{os.urandom(16).hex()}", data=body, headers={"Filename": "veri.bin"},
                         timeout=60, verify=app.cfg.get("ssl_verify", True))
        r.raise_for_status()
        return True, json.dumps({"url": r.json()["attachment"]["url"], "name": newest.name})
    if cmd == "get_file":
        relay = (app.cfg.get("remote_relay") or DEFAULT_RELAY).strip().rstrip("/")
        url = str(args.get("url") or "")
        if not url.startswith(relay + "/file/"):
            return False, "Dosya adresi kabul edilmedi."
        r = requests.get(url, timeout=60, verify=app.cfg.get("ssl_verify", True))
        r.raise_for_status()
        if len(r.content) > 2_100_000:
            return False, "Dosya çok büyük."
        key = base64.b64decode(args.get("key") or "")
        data = AESGCM(key).decrypt(r.content[:12], r.content[12:], b"mem1f")
        path = save_file(args.get("name"), data)
        return True, "Kaydedildi: " + path
    if cmd == "find_file":
        q = str(args.get("text", "")).strip()
        return True, app.remote_find(q) if q else "Ne arayayım?"
    if cmd == "sleep":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=0x08000000)
        return True, "Bilgisayar uyku moduna geçiyor."
    if cmd in ("shutdown", "restart"):
        delay = _clamp(args.get("delay", 30), 10, 600, 30)
        subprocess.run(["shutdown", "/s" if cmd == "shutdown" else "/r", "/t", str(delay)], creationflags=0x08000000)
        return True, f"{delay} sn sonra {'kapanacak' if cmd == 'shutdown' else 'yeniden başlayacak'}. İptal için 'iptal' komutunu gönder."
    if cmd == "cancel_shutdown":
        subprocess.run(["shutdown", "/a"], creationflags=0x08000000)
        return True, "Kapatma/yeniden başlatma iptal edildi."
    return False, "Bilinmeyen komut."
