# -*- coding: utf-8 -*-
"""Karrivan Personal Assistant - Windows sürümü"""
import pcplus
import os, sys, io, re, json, time, wave, queue, ctypes, datetime, threading, webbrowser, subprocess, traceback, html, socket, zipfile

import numpy as np
import requests
import sounddevice as sd
import pyperclip
import psutil
import keyboard
import pystray
import customtkinter as ctk
from tkinter import messagebox, filedialog
from PIL import Image, ImageDraw, ImageGrab

# Windows sertifika deposunu kullan (okul/iş ağlarındaki SSL denetimi için)
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import extras
import remote
import screen_agent
import securestore

APP = "MEM-PC"
SR = 16000
CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP)
os.makedirs(DATA_DIR, exist_ok=True)
CFG_PATH = os.path.join(DATA_DIR, "settings.json")
HIST_PATH = os.path.join(DATA_DIR, "history.json")
CRASH_PATH = os.path.join(DATA_DIR, "crash.log")


def res(name, default=""):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(base, name), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return default


VERSION = res("version.txt", "1.0.0")
REPO = res("repo.txt", "")


def log_crash(*a):
    try:
        if os.path.exists(CRASH_PATH) and os.path.getsize(CRASH_PATH) > 512 * 1024:
            os.replace(CRASH_PATH, CRASH_PATH + ".old")
        with open(CRASH_PATH, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.datetime.now()}]\n" + "".join(traceback.format_exception(*a)))
    except Exception:
        pass


sys.excepthook = lambda *a: log_crash(*a)
threading.excepthook = lambda args: log_crash(args.exc_type, args.exc_value, args.exc_traceback)

DEFAULTS = {
    "groq_key": "",
    "model": "openai/gpt-oss-120b",
    "backup_model": "openai/gpt-oss-20b",
    "stt_model": "whisper-large-v3-turbo",
    "language": "tr",
    "translate_to": "İngilizce",
    "hotkey": "ctrl+alt+m",
    "mode": "kısayol",
    "wake_word": "mem",
    "mic_device": "Varsayılan",
    "mic_threshold": 500,
    "speak": True,
    "tts_rate": 0,
    "autostart": False,
    "start_minimized": False,
    "tray": True,
    "on_top": False,
    "confirm_danger": True,
    "ssl_verify": True,
    "theme": "dark",
    "accent": "blue",
    "apps": {
        "chrome": "chrome", "krom": "chrome", "edge": "msedge",
        "not defteri": "notepad", "hesap makinesi": "calc", "paint": "mspaint",
        "dosya gezgini": "explorer", "ayarlar": "ms-settings:",
        "görev yöneticisi": "taskmgr", "komut istemi": "cmd",
        "word": "winword", "excel": "excel", "spotify": "spotify",
    },
    "memory": [],
    "lists": {},
    "reminders": [],
    "remote_enabled": False,
    "lan_transfer": False,
    "remote_code": "",
    "remote_relay": "https://ntfy.sh",
    "remote_allow_power": False,
    "remote_allow_close": False,
    "city": "",
    "country": "Turkey",
    "prayer_alerts": False,
    "prayer_lead": 0,
    "save_history": True,
    "open_executables": True,
    "agent_enabled": False,
    "agent_vision": False,
    "agent_vision_model": "qwen/qwen3.8-27b",
    "agent_max_steps": 15,
    "agent_timeout": 240,
    "remote_allow_agent": False,
}

FOLDERS = {"indirilenler": "Downloads", "belgeler": "Documents", "masaüstü": "Desktop",
           "resimler": "Pictures", "müzik": "Music", "videolar": "Videos"}
DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def tl(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


TR_NAMES = {"Desktop": "Masaüstü", "Documents": "Belgeler", "Downloads": "İndirilenler",
            "Pictures": "Resimler", "Music": "Müzik", "Videos": "Videolar"}
DANGEROUS_EXT = {".exe", ".bat", ".cmd", ".com", ".scr", ".msi", ".msp", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse",
                 ".wsf", ".wsh", ".hta", ".jar", ".lnk", ".reg", ".dll", ".cpl", ".pif", ".gadget", ".appx", ".msix", ".apk"}
SKIP_DIRS = {"appdata", "node_modules", ".git", "__pycache__", "$recycle.bin", "windows",
             "program files", "program files (x86)"}
TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".log", ".py", ".js", ".html", ".xml",
            ".ini", ".cfg", ".yaml", ".yml", ".srt"}
CLOSE_MAP = {"calc": "CalculatorApp.exe"}
ORD = {"birinci": 1, "ilk": 1, "ikinci": 2, "üçüncü": 3, "dördüncü": 4, "beşinci": 5}
MAXC = 12000
NUMW = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7, "sekiz": 8,
        "dokuz": 9, "on": 10, "on beş": 15, "yirmi": 20, "yirmi beş": 25, "otuz": 30,
        "kırk": 40, "kırk beş": 45, "elli": 50, "altmış": 60}
UNIT = {"saniye": 1, "sn": 1, "dakika": 60, "dk": 60, "saat": 3600}
SUFFIX_RE = re.compile(r"(ları|leri|dan|den|tan|ten|nın|nin|nun|nün|yı|yi|yu|yü|ın|in|un|ün|nı|ni|nu|nü|lar|ler|da|de|ta|te|ya|ye|ı|i|u|ü|a|e)$")


def stem(w):
    m = SUFFIX_RE.search(w)
    if m and len(w) - len(m.group(1)) >= 3:
        return w[:-len(m.group(1))]
    return w


def parse_duration(t):
    """'10 dakika', 'yarım saat', 'iki saat' -> (saniye, eşleşen metin)"""
    if "yarım saat" in t:
        return 1800, "yarım saat"
    words = "|".join(sorted(NUMW, key=len, reverse=True))
    m = re.search(r"(?<!\w)(\d+(?:[.,]\d+)?|" + words + r")\s*(saniye|sn|dakika|dk|saat)\w*", t)
    if not m:
        return None, ""
    n = m.group(1)
    val = float(n.replace(",", ".")) if n[0].isdigit() else NUMW[n]
    return int(val * UNIT[m.group(2)]), m.group(0)


def parse_clock(t, exact=False):
    """'saat 15:30', 'yarın saat 9' -> (epoch, eşleşen metin).
    exact=True (alarm): saat olduğu gibi alınır, geçmişse yarına atılır."""
    m = re.search(r"saat\s+(\d{1,2})(?:[:.](\d{2}))?", t)
    if not m:
        return None, ""
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        return None, ""
    if "akşam" in t and h < 12:
        h += 12
    now = datetime.datetime.now()
    c = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if "yarın" in t:
        c += datetime.timedelta(days=1)
    else:
        if c <= now and h < 12 and not exact and "sabah" not in t:
            c += datetime.timedelta(hours=12)
        if c <= now:
            c += datetime.timedelta(days=1)
    return c.timestamp(), m.group(0)


def stamp(ts):
    dt = datetime.datetime.fromtimestamp(ts)
    return dt.strftime("%H:%M") if dt.date() == datetime.date.today() else dt.strftime("%d.%m %H:%M")


def load_json(path, default):
    return securestore.read_json_safe(path, default)


def save_json(path, data):
    try:
        securestore.write_json_atomic(path, data)
    except Exception as e:
        log_crash(type(e), e, e.__traceback__)


SECRET_KEYS = ("groq_key", "remote_code")
# Yedekten geri yüklenebilen (zararsız tercih) alanlar. Anahtarlar, telefon kodu, uzaktan yönetim ve ajan izinleri
# ASLA yedekle taşınmaz: kötü niyetli bir yedek dosyası bilgisayarı başkasının koduyla eşleştiremesin.
RESTORE_ALLOWED = {"model", "backup_model", "stt_model", "language", "translate_to", "hotkey", "mode", "wake_word",
                   "mic_device", "mic_threshold", "speak", "tts_rate", "start_minimized", "tray", "on_top",
                   "confirm_danger", "theme", "accent", "memory", "lists", "city", "country", "prayer_alerts",
                   "prayer_lead", "agent_max_steps", "agent_timeout", "agent_vision_model", "save_history", "apps"}
BAD_TARGET_CHARS = set('&|<>^%"\r\n')


def sanitize_restore(data, defaults):
    """Yedek dosyasından yalnızca güvenli alanları ve beklenen türde değerleri alır."""
    out = {}
    if not isinstance(data, dict):
        return out
    for k in RESTORE_ALLOWED:
        if k not in data or k not in defaults:
            continue
        v = data[k]
        if type(v) is not type(defaults[k]):
            continue
        if k == "apps":
            v = {n: t for n, t in v.items()
                 if isinstance(n, str) and isinstance(t, str) and n.strip() and t.strip()
                 and len(n) <= 40 and len(t) <= 260 and not (BAD_TARGET_CHARS & set(t))}
        out[k] = v
    return out


def save_cfg(cfg):
    """Ayarları kaydeder: gizli alanlar DPAPI ile şifrelenir, yazma atomiktir."""
    try:
        data = dict(cfg)
        for k in SECRET_KEYS:
            data[k] = securestore.encrypt_secret(data.get(k) or "")
        securestore.write_json_atomic(CFG_PATH, data)
    except Exception as e:
        log_crash(type(e), e, e.__traceback__)


# Groq'un kapattığı eski modeller -> yeni karşılıkları
RETIRED = {"llama-3.3-70b-versatile": "openai/gpt-oss-120b",
           "llama-3.1-8b-instant": "openai/gpt-oss-20b"}


def load_cfg():
    cfg = json.loads(json.dumps(DEFAULTS))
    saved = load_json(CFG_PATH, {})
    cfg.update(saved if isinstance(saved, dict) else {})
    for k in SECRET_KEYS:
        cfg[k] = securestore.decrypt_secret(cfg.get(k) or "")
    for k in ("model", "backup_model"):
        if cfg.get(k) in RETIRED:
            cfg[k] = RETIRED[cfg[k]]
    return cfg


def set_autostart(on):
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
        if on:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --minimized'
            else:
                cmd = f'"{sys.executable}" "{os.path.abspath(__file__)}" --minimized'
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, APP)
            except FileNotFoundError:
                pass
        winreg.CloseKey(k)
    except Exception as e:
        log_crash(type(e), e, e.__traceback__)


def mic_list():
    out = ["Varsayılan"]
    try:
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                out.append(f"{i}: {d['name']}")
    except Exception:
        pass
    return out


_speech_proc = None


def stop_speaking():
    try:
        if _speech_proc and _speech_proc.poll() is None:
            _speech_proc.terminate()
    except Exception:
        pass


def speak(text, rate=0):
    """Windows'un kendi sesiyle okur (PowerShell System.Speech). Bitene kadar bekler."""
    global _speech_proc
    stop_speaking()
    text = re.sub(r"[*#`_>]+", "", text)[:700]
    script = (
        "[Console]::InputEncoding=[Text.Encoding]::UTF8;Add-Type -AssemblyName System.Speech;"
        "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        f"$s.Rate={int(rate)};"
        "$v=$s.GetInstalledVoices()|Where-Object{$_.VoiceInfo.Culture.Name -eq 'tr-TR'}|Select-Object -First 1;"
        "if($v){$s.SelectVoice($v.VoiceInfo.Name)};"
        "$s.Speak([Console]::In.ReadToEnd())"
    )
    try:
        _speech_proc = subprocess.Popen(["powershell", "-NoProfile", "-Command", script],
                                        stdin=subprocess.PIPE, creationflags=0x08000000)
        _speech_proc.stdin.write(text.encode("utf-8"))
        _speech_proc.stdin.close()
        _speech_proc.wait()
    except Exception as e:
        log_crash(type(e), e, e.__traceback__)


def icon_path():
    return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "karrivan.ico")


class App(ctk.CTk):
    def __init__(self):
        self.cfg = load_cfg()
        if not self.cfg.get("ssl_verify", True):
            try:
                import urllib3
                urllib3.disable_warnings()
            except Exception:
                pass
        ctk.set_appearance_mode(self.cfg["theme"])
        try:
            ctk.set_default_color_theme(self.cfg["accent"])
        except Exception:
            ctk.set_default_color_theme("blue")
        super().__init__()
        self.title(f"Karrivan Personal Assistant {VERSION}")
        self.cfg_path, self.repo, self.version = CFG_PATH, REPO, VERSION
        self.after(8000, lambda: pcplus.start(self))
        # customtkinter kendi simgesini geç atadığı için gecikmeli
        self.after(300, lambda: os.path.exists(icon_path()) and self.iconbitmap(icon_path()))
        self.geometry("520x680")
        self.attributes("-topmost", bool(self.cfg["on_top"]))
        self.recording = False
        self.always_on = False
        self.busy = False
        self.tray = None
        self.sw = None
        self.dictation = False
        self.say = None
        self.rem_lock = threading.RLock()
        self.data_dir = DATA_DIR
        self.remote = remote.RemoteAgent(self)
        self.agent = screen_agent.ScreenAgent(self)
        self.last_found = []
        self.hwnds = set()
        self.ui_q = queue.Queue()
        self.history = load_json(HIST_PATH, []) if self.cfg.get("save_history", True) else []
        save_cfg(self.cfg)  # eski düz metin anahtarları şifreli biçime taşır
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        for h in self.history[-20:]:
            self.add_msg("Sen" if h["role"] == "user" else "Karrivan", h["content"])
        self.after(80, self.pump)
        self.bind_hotkey()
        self.make_tray()
        self.after(500, self._grab_hwnd)
        threading.Thread(target=self.watch_show_signal, daemon=True).start()
        threading.Thread(target=self.reminder_loop, daemon=True).start()
        self.remote.configure()
        extras.start_background(self)
        if self.cfg["mode"] == "hep dinle":
            self.start_always()
        if "--minimized" in sys.argv or self.cfg["start_minimized"]:
            self.after(300, self.hide)
        if securestore.last_decrypt_failed:
            self.add_msg("Sistem", "Kayıtlı anahtarlar çözülemedi (Windows kullanıcı hesabı değişmiş olabilir). Ayarlar'dan Groq anahtarını ve telefon kodunu yeniden gir.")
        if not self.cfg["groq_key"]:
            self.after(600, self.open_settings)

    # ---------- UI ----------
    def report_callback_exception(self, *a):
        log_crash(*a)

    def ui(self, fn):
        self.ui_q.put(fn)

    def pump(self):
        try:
            while True:
                fn = self.ui_q.get_nowait()
                try:
                    fn()
                except Exception as e:
                    log_crash(type(e), e, e.__traceback__)
        except queue.Empty:
            pass
        self.after(80, self.pump)

    def on_main(self, fn):
        ev = threading.Event()
        box = [None]

        def run():
            try:
                box[0] = fn()
            finally:
                ev.set()
        self.ui(run)
        ev.wait()
        return box[0]

    def build_ui(self):
        top = ctk.CTkFrame(self)
        top.pack(fill="x", padx=10, pady=(10, 4))
        ctk.CTkLabel(top, text="Karrivan", font=ctk.CTkFont(size=20, weight="bold")).pack(side="left", padx=8)
        self.status = ctk.CTkLabel(top, text="Hazır", anchor="w")
        self.status.pack(side="left", padx=8, fill="x", expand=True)
        ctk.CTkButton(top, text="Ayarlar", width=70, command=self.open_settings).pack(side="right", padx=6, pady=6)

        self.chat = ctk.CTkTextbox(self, wrap="word", state="disabled")
        self.chat.pack(fill="both", expand=True, padx=10, pady=4)

        bar = ctk.CTkFrame(self)
        bar.pack(fill="x", padx=10, pady=4)
        self.entry = ctk.CTkEntry(bar, placeholder_text="Yaz ya da mikrofona bas...")
        self.entry.pack(side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        self.entry.bind("<Return>", lambda e: self.send_text())
        self.mic_btn = ctk.CTkButton(bar, text="🎙", width=44, command=self.toggle_record)
        self.mic_btn.pack(side="right", padx=(4, 8), pady=8)
        ctk.CTkButton(bar, text="Gönder", width=70, command=self.send_text).pack(side="right", pady=8)

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=10, pady=(0, 10))
        ctk.CTkButton(foot, text="Sohbeti temizle", width=100, command=self.clear_chat).pack(side="left", padx=3)
        ctk.CTkButton(foot, text="Kendini test et", width=100, command=self.self_test).pack(side="left", padx=3)
        ctk.CTkButton(foot, text="Dosya özetle", width=100, command=self.pick_file_summary).pack(side="left", padx=3)
        ver = ctk.CTkLabel(foot, text=f"v{VERSION} · güncelleme", cursor="hand2", text_color="gray")
        ver.pack(side="right", padx=6)
        ver.bind("<Button-1>", lambda e: REPO and webbrowser.open(f"https://github.com/{REPO}/releases"))

    def add_msg(self, who, text):
        def f():
            self.chat.configure(state="normal")
            self.chat.insert("end", f"{who}: {text}\n\n")
            self.chat.configure(state="disabled")
            self.chat.see("end")
        self.ui(f)

    def set_status(self, t):
        self.ui(lambda: self.status.configure(text=t))

    def set_rec_ui(self, on):
        self.ui(lambda: self.mic_btn.configure(text="⏹" if on else "🎙", fg_color="#c0392b" if on else ["#3a7ebf", "#1f538d"]))

    def clear_chat(self):
        self.history = []
        save_json(HIST_PATH, self.history)
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.chat.configure(state="disabled")

    def watch_show_signal(self):
        """İkinci bir MEM-PC açılmaya çalışılırsa bu pencereyi öne getirir."""
        try:
            k = ctypes.windll.kernel32
            h = k.CreateEventW(None, False, False, SHOW_EVENT_NAME)
            while True:
                if k.WaitForSingleObject(h, 1000) == 0:  # WAIT_OBJECT_0
                    self.ui(self.show)
        except Exception:
            return

    # ---------- pencere / tepsi ----------
    def hide(self):
        if self.tray:
            self.withdraw()
        else:
            self.iconify()

    def show(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def on_close(self):
        if self.cfg["tray"] and self.tray:
            self.withdraw()
        else:
            self.quit_app()

    def quit_app(self):
        stop_speaking()
        try:
            if self.tray:
                self.tray.stop()
            keyboard.unhook_all()
        except Exception:
            pass
        self.destroy()
        os._exit(0)

    def make_tray(self):
        if self.tray or not self.cfg["tray"]:
            return
        try:
            img = Image.new("RGB", (64, 64), "#1f6aa5")
            d = ImageDraw.Draw(img)
            d.ellipse((8, 8, 56, 56), fill="white")
            d.text((27, 24), "M", fill="#1f6aa5")
            menu = pystray.Menu(
                pystray.MenuItem("Göster", lambda: self.ui(self.show), default=True),
                pystray.MenuItem("Dinle / Durdur", lambda: self.toggle_record()),
                pystray.MenuItem("Çıkış", lambda: self.ui(self.quit_app)),
            )
            try:
                img = Image.open(icon_path()).resize((64, 64))
            except Exception:
                pass
            self.tray = pystray.Icon(APP, img, "Karrivan", menu)
            self.tray.run_detached()
        except Exception as e:
            self.tray = None
            log_crash(type(e), e, e.__traceback__)

    def drop_tray(self):
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        self.tray = None

    # ---------- kısayol / ses ----------
    def bind_hotkey(self):
        try:
            keyboard.unhook_all_hotkeys()
        except Exception:
            pass
        try:
            keyboard.add_hotkey(self.cfg["hotkey"], self.toggle_record)
        except Exception as e:
            self.add_msg("Sistem", f"Kısayol atanamadı ({self.cfg['hotkey']}): {e}")

    def mic_index(self):
        m = str(self.cfg.get("mic_device") or "")
        if ":" in m and m.split(":")[0].strip().isdigit():
            return int(m.split(":")[0])
        return None

    def toggle_record(self):
        if self.recording:
            self.recording = False
            return
        stop_speaking()
        self.recording = True
        threading.Thread(target=self.record_manual, daemon=True).start()

    def record_manual(self):
        self.set_rec_ui(True)
        self.set_status("🎙 Dinliyorum... (bitirmek için tekrar bas)")
        frames = []
        try:
            with sd.InputStream(samplerate=SR, channels=1, dtype="int16", device=self.mic_index(),
                                callback=lambda d, f, t, s: frames.append(d.copy())):
                t0 = time.time()
                while self.recording and time.time() - t0 < 60:
                    time.sleep(0.05)
        except Exception as e:
            self.add_msg("Sistem", f"Mikrofon hatası: {e}")
        self.recording = False
        self.set_rec_ui(False)
        if frames:
            self.handle_audio(np.concatenate(frames).reshape(-1), wake=False)
        else:
            self.set_status("Hazır")

    def start_always(self):
        if self.always_on:
            return
        self.always_on = True
        threading.Thread(target=self.always_loop, daemon=True).start()

    def always_loop(self):
        block = int(SR * 0.1)
        thr = float(self.cfg["mic_threshold"])
        speech, speaking, quiet = [], False, 0
        try:
            with sd.InputStream(samplerate=SR, channels=1, dtype="int16", device=self.mic_index(), blocksize=block) as st:
                self.set_status(f"👂 Hep dinleme açık (\"{self.cfg['wake_word']}\" de)")
                while self.always_on:
                    data, _ = st.read(block)
                    if self.busy or self.recording:
                        speech, speaking, quiet = [], False, 0
                        continue
                    lvl = float(np.abs(data).mean())
                    if lvl > thr:
                        speaking, quiet = True, 0
                        speech.append(data.copy())
                    elif speaking:
                        speech.append(data.copy())
                        quiet += 1
                    if speaking and (quiet >= 10 or len(speech) > 200):
                        audio = np.concatenate(speech).reshape(-1)
                        speech, speaking, quiet = [], False, 0
                        self.handle_audio(audio, wake=True)
                        try:
                            st.abort()
                            st.start()
                        except Exception:
                            pass
                        self.set_status(f"👂 Hep dinleme açık (\"{self.cfg['wake_word']}\" de)")
        except Exception as e:
            self.add_msg("Sistem", f"Hep dinleme durdu: {e}")
        self.always_on = False

    def transcribe(self, audio):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(audio.astype(np.int16).tobytes())
        buf.seek(0)
        r = requests.post(STT_URL, headers={"Authorization": "Bearer " + self.cfg["groq_key"]},
                          files={"file": ("audio.wav", buf, "audio/wav")},
                          data={"model": self.cfg["stt_model"], "language": self.cfg["language"], "response_format": "json"},
                          timeout=60, verify=self.cfg.get("ssl_verify", True))
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        return r.json().get("text", "").strip()

    def handle_audio(self, audio, wake):
        if len(audio) < SR * 0.3:
            self.set_status("Hazır")
            return
        if not self.cfg["groq_key"]:
            self.add_msg("Sistem", "Önce Ayarlar'dan Groq anahtarını gir.")
            self.set_status("Hazır")
            return
        self.set_status("Çözümlüyorum...")
        try:
            text = self.transcribe(audio)
        except Exception as e:
            self.add_msg("Sistem", f"Ses çözülemedi: {e}")
            self.set_status("Hazır")
            return
        if wake and not self.dictation:
            w = tl(self.cfg["wake_word"]).strip()
            low = tl(text)
            idx = low.find(w) if w else 0
            if idx < 0:
                self.set_status("Hazır")
                return
            text = text[idx + len(w):].lstrip(" ,.!:;-")
        if text.strip():
            self.process(text)
        else:
            self.set_status("Hazır")

    # ---------- işleme ----------
    def send_text(self):
        t = self.entry.get().strip()
        if not t:
            return
        self.entry.delete(0, "end")
        stop_speaking()
        threading.Thread(target=self.process, args=(t,), daemon=True).start()

    def idle_status(self):
        return "✍ Dikte açık" if self.dictation else "Hazır"

    def deliver(self, reply, say=None):
        self.add_msg("Karrivan", reply)
        self.set_status(self.idle_status())
        spoken = reply if say is None else say
        if self.cfg["speak"] and spoken:
            self.busy = True
            try:
                speak(spoken, self.cfg["tts_rate"])
            finally:
                self.busy = False

    def process(self, text):
        text = text.strip()
        if not text:
            return
        if self.dictation:
            low = tl(text).strip(" .!?,")
            if low in ("dikte bitir", "dikteyi bitir", "dikte dur", "dikteyi durdur", "dikte kapat", "dikteyi kapat", "dikte bitti"):
                self.dictation = False
                self.deliver("Dikte kapandı.")
            elif low in ("yeni satır", "satır sonu"):
                keyboard.send("enter")
                self.add_msg("✍", "↵")
            elif low == "geri al":
                keyboard.send("ctrl+z")
                self.add_msg("✍", "(geri alındı)")
            else:
                self.add_msg("✍", text)
                self.type_text(text + " ")
            self.set_status(self.idle_status())
            return
        self.add_msg("Sen", text)
        self.set_status("Düşünüyorum...")
        self.say = None
        try:
            reply = self.local_command(text)
            if reply is None:
                reply = self.ask_ai(text)
                self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
                self.history = self.history[-40:]
                if self.cfg.get("save_history", True):
                    save_json(HIST_PATH, self.history)
        except Exception as e:
            reply = f"Hata: {e}"
        say, self.say = self.say, None
        self.deliver(reply, say)

    def chat_call(self, msgs, model, temperature=0.6):
        r = requests.post(CHAT_URL, headers={"Authorization": "Bearer " + self.cfg["groq_key"]},
                          json={"model": model, "messages": msgs, "temperature": temperature}, timeout=60, verify=self.cfg.get("ssl_verify", True))
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        return r.json()["choices"][0]["message"]["content"].strip()

    def ask_ai(self, text, hist=True):
        if not self.cfg["groq_key"]:
            return "Önce Ayarlar'dan Groq anahtarını gir."
        sysmsg = ("Sen Karrivan adında, Windows bilgisayarda çalışan kişisel sesli asistansın. "
                  "Varsayılan olarak Türkçe, kısa ve net cevap ver. Bugün: " + datetime.date.today().isoformat() + ".")
        if self.cfg["memory"]:
            sysmsg += "\nKullanıcı hakkında bilinenler:\n- " + "\n- ".join(self.cfg["memory"])
        msgs = [{"role": "system", "content": sysmsg}] + (self.history[-12:] if hist else []) + [{"role": "user", "content": text}]
        try:
            return self.chat_call(msgs, self.cfg["model"])
        except Exception:
            bm = self.cfg["backup_model"]
            if bm and bm != self.cfg["model"]:
                return self.chat_call(msgs, bm)
            raise

    def confirm(self, msg):
        if not self.cfg["confirm_danger"]:
            return True
        return bool(self.on_main(lambda: messagebox.askyesno("Karrivan", msg)))

    def open_target(self, target):
        t = str(target).strip().strip('"')
        try:
            os.startfile(t)
        except OSError:
            subprocess.Popen([t], creationflags=0x08000000)

    def safe_open(self, path):
        """Dosyayı açar. 'open_executables' kapalıysa çalıştırılabilir türleri açmaz, yalnızca klasörde gösterir."""
        if not self.cfg.get("open_executables", True) and os.path.splitext(path)[1].lower() in DANGEROUS_EXT:
            subprocess.Popen(["explorer", f"/select,{path}"])
            return False
        os.startfile(path)
        return True

    def routine_command(self, t):
        path = os.path.join(DATA_DIR, "routines.json")
        try:
            with open(path, encoding="utf-8") as f:
                items = json.load(f)
        except (OSError, ValueError):
            items = {}

        def save():
            with open(path, "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False, indent=1)

        m = re.match(r"^rutin ekle\s+([^:]+):\s*(.+)$", t)
        if m:
            name, parts = m.group(1).strip(), [p.strip() for p in m.group(2).split(",") if p.strip()]
            # yalnızca tanımlı programlar ve https siteleri (rastgele dosya çalıştırılamasın)
            bad = [p for p in parts if not (p.startswith("https://") or self.find_app(p))]
            if bad:
                return "Tanımadığım öğe: " + ", ".join(bad) + ". Ayarlardaki program adlarını ya da https adresi kullan."
            items[name] = parts
            save()
            return f"“{name}” rutini kaydedildi. Adını söylemen yeterli."
        if t == "rutinler":
            return "\n".join(f"• {k}: {', '.join(v)}" for k, v in items.items()) or "Henüz rutin yok. Örnek: rutin ekle işe başla: chrome, not defteri"
        if t.startswith("rutin sil "):
            if items.pop(t[10:].strip(), None) is None:
                return "Böyle bir rutin yok."
            save()
            return "Rutin silindi."
        if t not in items:
            return None
        failed = []
        for p in items[t]:
            try:
                app = None if p.startswith("https://") else self.find_app(p)
                self.open_target(app[1] if app else p)
            except Exception:
                failed.append(p)
        return "Açılamadı: " + ", ".join(failed) if failed else f"“{t}” rutini çalıştırıldı."

    def local_command(self, raw):
        t = tl(raw).strip().strip(".!?").strip()
        cfg = self.cfg

        # işlem günlüğü (yalnızca bu bilgisayarda, son 200 komutun ilk üç kelimesi)
        log_path = os.path.join(DATA_DIR, "islem.log")
        try:
            with open(log_path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            lines = []
        if t == "işlem günlüğü":
            return "\n".join(lines[-20:]) or "Henüz kayıt yok."
        if t == "işlem günlüğünü temizle":
            lines = []
        else:
            lines.append(time.strftime("%d.%m %H:%M  ") + " ".join(t.split()[:3]))
        try:
            with open(log_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines[-200:]))
        except OSError:
            pass
        if t == "işlem günlüğünü temizle":
            return "İşlem günlüğü temizlendi."

        r = pcplus.command(self, t) or self.routine_command(t)
        if r:
            return r

        # hafıza
        if re.match(r"^hatırla\b", t):
            fact = raw.strip()[7:].lstrip(" :,-").strip()
            if not fact:
                return "Neyi hatırlamamı istiyorsun?"
            cfg["memory"].append(fact)
            save_cfg(cfg)
            return f"Tamam, aklımda: {fact}"
        if t in ("hafızayı göster", "neler hatırlıyorsun"):
            return "\n".join("- " + m for m in cfg["memory"]) or "Henüz bir şey hatırlamıyorum."
        if t in ("hafızayı temizle", "hafızayı sil"):
            if self.confirm("Tüm hafıza silinsin mi?"):
                cfg["memory"] = []
                save_cfg(cfg)
                return "Hafıza temizlendi."
            return "Vazgeçtim."

        # dikte
        if t in ("dikte başlat", "dikteyi başlat", "dikte modu", "dikte modunu aç", "dikte aç"):
            self.dictation = True
            self.say = "Dikte açık."
            return "✍ Dikte açık. Yazmak istediğin pencereye tıkla ve konuş. Bitirmek için 'dikte bitir' de."
        if re.match(r"^yaz\b[:,]?\s*(.+)$", t):
            body = raw.strip()[3:].lstrip(" :,-").strip()
            if body:
                self.type_text(body + " ")
                self.say = ""
                return f"✍ Yazıldı: {body}"

        # hatırlatıcı / zamanlayıcı
        r = self.reminder_command(t)
        if r is not None:
            return r

        # sistem bilgisi
        r = self.sysinfo_command(t)
        if r is not None:
            return r

        # ekran ajanı
        r = self.agent_command(t, raw)
        if r is not None:
            return r

        # ek özellikler (medya, hava durumu, namaz vakitleri, harcama, günlük)
        r = extras.command(self, t, raw)
        if r is not None:
            return r

        # zaman
        if t in ("saat kaç", "saati söyle"):
            return datetime.datetime.now().strftime("Saat %H:%M")
        if t in ("bugün günlerden ne", "tarih ne", "bugün ayın kaçı", "bugünün tarihi ne"):
            n = datetime.datetime.now()
            return f"Bugün {n.day} {MONTHS[n.month - 1]} {n.year}, {DAYS[n.weekday()]}."

        # ses
        if t in ("sesi aç", "sesi yükselt", "sesi artır", "sesi arttır"):
            for _ in range(5):
                keyboard.send("volume up")
            return "Ses artırıldı."
        if t in ("sesi kıs", "sesi azalt", "sesi düşür"):
            for _ in range(5):
                keyboard.send("volume down")
            return "Ses azaltıldı."
        if t in ("sesi kapat", "sustur", "sesi sustur"):
            keyboard.send("volume mute")
            return "Ses kapatıldı."

        # güç
        if t in ("bilgisayarı kilitle", "ekranı kilitle", "kilitle"):
            ctypes.windll.user32.LockWorkStation()
            return "Kilitlendi."
        if t in ("bilgisayarı kapat", "bilgisayarı kapatır mısın"):
            if self.confirm("Bilgisayar kapatılsın mı?"):
                subprocess.run(["shutdown", "/s", "/t", "15"])
                return "15 saniye içinde kapanacak. İptal için 'kapatmayı iptal et' de."
            return "Vazgeçtim."
        if t in ("bilgisayarı yeniden başlat", "yeniden başlat"):
            if self.confirm("Bilgisayar yeniden başlatılsın mı?"):
                subprocess.run(["shutdown", "/r", "/t", "15"])
                return "15 saniye içinde yeniden başlayacak. İptal için 'kapatmayı iptal et' de."
            return "Vazgeçtim."
        if t in ("bilgisayarı uyut", "uyku moduna geç", "uyku moduna al"):
            if self.confirm("Bilgisayar uyku moduna alınsın mı?"):
                subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=0x08000000)
                return "Uyku moduna geçiliyor."
            return "Vazgeçtim."
        if t in ("kapatmayı iptal et", "yeniden başlatmayı iptal et"):
            subprocess.run(["shutdown", "/a"])
            return "İptal edildi."

        # ekran görüntüsü
        if "ekran görüntüsü" in t:
            folder = os.path.join(os.path.expanduser("~"), "Pictures", "Karrivan")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, datetime.datetime.now().strftime("ss_%Y%m%d_%H%M%S.png"))
            ImageGrab.grab().save(path)
            return f"Ekran görüntüsü kaydedildi: {path}"

        # listeler
        m = re.match(r"^(\w+) listesine (.+?) ekle$", t)
        if m:
            cfg["lists"].setdefault(m.group(1), []).append(m.group(2))
            save_cfg(cfg)
            return f"{m.group(2)} {m.group(1)} listesine eklendi."
        m = re.match(r"^(\w+) listesi(?:ni)? (oku|göster|temizle)$", t)
        if m:
            name, act = m.group(1), m.group(2)
            if act == "temizle":
                cfg["lists"][name] = []
                save_cfg(cfg)
                return f"{name} listesi temizlendi."
            items = cfg["lists"].get(name, [])
            return (f"{name} listesi: " + ", ".join(items)) if items else f"{name} listesi boş."

        # pano
        if t.startswith("pano"):
            clip = pyperclip.paste()
            if not clip.strip():
                return "Pano boş."
            if "özetle" in t:
                return self.ask_ai("Aşağıdaki metni kısaca özetle:\n\n" + clip, hist=False)
            if "çevir" in t:
                return self.ask_ai(f"Aşağıdaki metni {cfg['translate_to']} diline çevir, sadece çeviriyi yaz:\n\n" + clip, hist=False)
            if "oku" in t:
                return clip[:700]
        if t.startswith("çevir"):
            body = raw.strip()[5:].lstrip(" :,-")
            if body:
                return self.ask_ai(f"Şu metni {cfg['translate_to']} diline çevir, sadece çeviriyi yaz:\n\n" + body, hist=False)

        # web
        if "youtube" in t:
            q = re.sub(r"youtube['’]?\w*", "", t)
            q = re.sub(r"\b(ara|çal|aç|oynat|izle)\b", "", q).strip()
            webbrowser.open("https://www.youtube.com/results?search_query=" + requests.utils.quote(q) if q else "https://www.youtube.com")
            return f"YouTube'da açılıyor: {q}" if q else "YouTube açılıyor."
        if t.startswith("google") or t.startswith("internette ara"):
            q = re.sub(r"^(google['’]?\w*|internette ara\w*)", "", t)
            q = re.sub(r"\bara\b", "", q).strip()
            if q:
                webbrowser.open("https://www.google.com/search?q=" + requests.utils.quote(q))
                return f"Google'da aranıyor: {q}"

        # son indirilen dosya
        if "son indirilen" in t:
            d = self.folder_path("Downloads")
            files = [os.path.join(d, f) for f in os.listdir(d)
                     if os.path.isfile(os.path.join(d, f))
                     and not f.lower().endswith((".crdownload", ".tmp", ".part", ".download"))]
            if not files:
                return "İndirilenler klasörü boş."
            newest = max(files, key=os.path.getmtime)
            self.last_found = [newest]
            if "özetle" in t:
                return self.summarize_file(newest)
            if re.search(r"\baç\b", t):
                if not self.safe_open(newest):
                    return f"{os.path.basename(newest)} çalıştırılabilir bir dosya olduğu için açmadım, klasörde gösterdim."
                return f"Açılıyor: {os.path.basename(newest)}"
            return f"Son indirilen dosya: {os.path.basename(newest)}"

        # arama sonucunu aç / özetle
        m = re.match(r"^(?:(\d+)\.?|(birinci|ilk|ikinci|üçüncü|dördüncü|beşinci)(?:sini|ini|si|ni|yi|yı|yü|yu)?)\s*(?:sonucu|dosyayı)?\s*(aç|özetle)$", t)
        if m and self.last_found:
            idx = int(m.group(1)) if m.group(1) else ORD[m.group(2)]
            if not 1 <= idx <= len(self.last_found):
                return f"Listede {len(self.last_found)} sonuç var."
            path = self.last_found[idx - 1]
            if m.group(3) == "özetle":
                return self.summarize_file(path)
            if not self.safe_open(path):
                return f"{os.path.basename(path)} çalıştırılabilir bir dosya olduğu için açmadım, klasörde gösterdim."
            return f"Açılıyor: {os.path.basename(path)}"
        if "klasörünü aç" in t and "dosya" in t and self.last_found:
            subprocess.Popen(["explorer", f"/select,{self.last_found[0]}"])
            return "Klasör açılıyor."

        # dosya özetleme (dosya seçtirir)
        if "özetle" in t and "dosya" in t:
            self.ui(self.show)
            p = self.on_main(self.pick_file)
            if not p:
                return "Dosya seçilmedi."
            return self.summarize_file(p)

        # dosya bulma
        if re.search(r"\b(bul|ara)$", t):
            loc = next((k for k in FOLDERS if re.search(k + r"\w*", t)), None)
            if "dosya" in t or loc:
                q = re.sub(r"\b(" + "|".join(FOLDERS) + r")\w*", " ", t)
                q = re.sub(r"\b(dosya\w*|klasör\w*|bilgisayar\w*|içinde\w*|bana|bul|ara|lütfen|adlı|isimli|isminde|diye)\b", " ", q)
                words = [stem(w) for w in q.split() if w]
                if not words:
                    return "Hangi dosyayı arayayım?"
                roots = [self.folder_path(FOLDERS[loc])] if loc else [self.folder_path(v) for v in FOLDERS.values()]
                self.set_status("Aranıyor...")
                hits = self.find_files(words, roots)
                self.last_found = hits
                if not hits:
                    return "Bulamadım."
                lines = [f"{i}. {os.path.basename(p)}  ({os.path.basename(os.path.dirname(p))})" for i, p in enumerate(hits, 1)]
                self.say = f"{len(hits)} sonuç buldum."
                return f"{len(hits)} sonuç buldum:\n" + "\n".join(lines) + "\n\n'1. aç' ya da '1. özetle' diyebilirsin."

        # pencere işlemleri
        if t in ("masaüstünü göster", "masaüstüne git"):
            keyboard.send("windows+d")
            return "Masaüstü gösterildi."
        if t in ("tüm pencereleri küçült", "hepsini küçült"):
            keyboard.send("windows+m")
            return "Pencereler küçültüldü."
        if t in ("pencereyi büyüt", "pencereyi tam ekran yap"):
            keyboard.send("windows+up")
            return "Pencere büyütüldü."
        if t in ("pencereyi kapat", "aktif pencereyi kapat"):
            if self.confirm("Aktif pencere kapatılsın mı?"):
                keyboard.send("alt+f4")
                return "Pencere kapatıldı."
            return "Vazgeçtim."

        # program kapatma
        m = re.match(r"^(.+?)\s+(zorla\s+)?(?:kapat|sonlandır)$", t)
        if m:
            name = re.sub(r"['’](?:yi|yı|yu|yü|i|ı|u|ü|nı|ni|nu|nü)$", "", m.group(1)).strip()
            best = self.find_app(name)
            if not best:
                return f"'{name}' programı listemde yok. Ayarlar > Programlarım bölümüne ekleyebilirsin."
            exe = self.proc_name(best[1])
            if not exe:
                return f"{best[0]} kapatılamaz."
            force = bool(m.group(2))
            if force and not self.confirm(f"{best[0]} zorla kapatılsın mı? Kaydedilmemiş işler kaybolur."):
                return "Vazgeçtim."
            res_ = subprocess.run(["taskkill", "/IM", exe] + (["/F"] if force else []),
                                  capture_output=True, creationflags=0x08000000)
            if res_.returncode == 0:
                return f"{best[0]} kapatıldı."
            return f"{best[0]} çalışmıyor ya da kapatılamadı. 'zorla kapat' diyebilirsin."

        # klasör / program açma
        m = re.match(r"^(.+)\s+(?:aç|başlat|çalıştır)$", t)
        if m:
            name = re.sub(r"['’](?:yi|yı|yu|yü|i|ı|u|ü|nı|ni|nu|nü)$", "", m.group(1)).strip()
            for k, folder in FOLDERS.items():
                if k in name:
                    os.startfile(self.folder_path(folder))
                    return f"{k} klasörü açıldı."
            best = self.find_app(name)
            if best:
                self.open_target(best[1])
                return f"{best[0]} açılıyor."
        return None

    # ---------- yardımcılar ----------
    def folder_path(self, name):
        home = os.path.expanduser("~")
        for base in (home, os.path.join(home, "OneDrive")):
            for n in (name, TR_NAMES.get(name, name)):
                p = os.path.join(base, n)
                if os.path.isdir(p):
                    return p
        return os.path.join(home, name)

    def find_app(self, name):
        best = None
        for k, target in self.cfg["apps"].items():
            if name == k or (name.startswith(k) and len(name) - len(k) <= 4):
                if best is None or len(k) > len(best[0]):
                    best = (k, target)
        return best or self.find_start_app(name)

    def start_apps(self):
        """Başlat menüsündeki tüm uygulamalar (Mağaza uygulamaları dahil); 5 dakika önbellekte."""
        cache = getattr(self, "_start_apps", None)
        if cache and time.time() - cache[0] < 300:
            return cache[1]
        found = {}
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True, timeout=20, creationflags=0x08000000).stdout.decode("utf-8", "replace")
            rows = json.loads(out)
            for row in rows if isinstance(rows, list) else [rows]:
                label, app_id = tl(row["Name"]).strip(), row["AppID"]
                # komut satırı ve sistem araçları bu yolla açılmaz
                if re.search(r"powershell|terminal|komut|command|\bcmd\b|regedit|registry|kayıt defteri|wsl|ubuntu|bash|python|kaldır|uninstall|çalıştır$|^run$",
                             label + " " + app_id.lower()):
                    continue
                found[label] = "shell:AppsFolder\\" + app_id
        except Exception as e:
            log_crash(type(e), e, e.__traceback__)
        self._start_apps = (time.time(), found)
        return found

    def find_start_app(self, name):
        name = name.strip()
        if len(name) < 3:
            return None
        apps = self.start_apps()
        if name in apps:
            return name, apps[name]
        # "chrome" -> "google chrome": kelime başından eşleşen en kısa ad
        hits = [k for k in apps if re.search(r"\b" + re.escape(name), k)]
        if not hits:
            return None
        k = min(hits, key=len)
        return k, apps[k]

    def proc_name(self, target):
        t = target.strip().strip('"')
        if re.match(r"^[a-z][\w+.-]*:", t, re.I) and not re.match(r"^[a-z]:[\\/]", t, re.I):
            return None  # ms-settings: gibi
        base = t.replace("/", "\\").split("\\")[-1]
        low = base.lower()
        if low in ("explorer", "explorer.exe"):
            return None
        if low in CLOSE_MAP:
            return CLOSE_MAP[low]
        return base if low.endswith(".exe") else base + ".exe"

    def _grab_hwnd(self):
        try:
            i = self.winfo_id()
            self.hwnds = {i, ctypes.windll.user32.GetParent(i)}
        except Exception:
            pass

    def type_text(self, text):
        """Aktif pencereye yapıştırarak yazar (Türkçe karakterler bozulmaz)."""
        try:
            fg = ctypes.windll.user32.GetForegroundWindow()
            if self.hwnds and fg in self.hwnds:
                keyboard.send("alt+tab")
                time.sleep(0.5)
            try:
                old = pyperclip.paste()
            except Exception:
                old = None
            pyperclip.copy(text)
            time.sleep(0.1)
            keyboard.send("ctrl+v")
            time.sleep(0.3)
            if old is not None:
                pyperclip.copy(old)
        except Exception as e:
            log_crash(type(e), e, e.__traceback__)

    # ---------- ekran ajanı ----------
    def confirm_always(self, msg):
        """Ayarlardan bağımsız her zaman sorar (ajanın riskli adımları için)."""
        def ask():
            self.show()
            return messagebox.askyesno("Karrivan Offhand: onay gerekiyor", msg, parent=self)
        return bool(self.on_main(ask))

    def agent_speak(self, text):
        if self.cfg["speak"] and text:
            threading.Thread(target=lambda: speak(text[:300], self.cfg["tts_rate"]), daemon=True).start()

    def agent_command(self, t, raw):
        if self.agent.running and t in ("dur", "durdur", "offhand durdur", "offhand'ı durdur", "offhand'i durdur", "ajanı durdur", "görevi durdur", "vazgeç", "iptal", "ajanı iptal et"):
            self.agent.stop()
            self.say = "Durduruyorum."
            return "🤖 Offhand durduruluyor…"
        if t in ("ajanı durdur", "görevi durdur", "offhand durdur", "offhand'ı durdur", "offhand'i durdur"):
            return "Çalışan bir Offhand görevi yok."
        m = re.match(r"(?i)^(?:offhand|ekran ajan[ıi]|ajan|bilgisayar[ıi] kullan)\b[:,]?\s*(.+)$", raw.strip())
        if not m:
            return None
        ok, msg = self.agent.start(m.group(1).strip(), "local")
        self.say = "Başlıyorum." if ok else msg
        return ("🤖 " + msg) if not ok else "🤖 Görev başladı. Çalışırken fareyi ya da klavyeyi kullanma."

    # ---------- telefon bağlantısı için yardımcılar ----------
    def save_settings(self):
        save_cfg(self.cfg)

    def remote_say(self, text):
        self.add_msg("📱", text)
        self.ui(self.show)
        threading.Thread(target=lambda: speak(text, self.cfg["tts_rate"]), daemon=True).start()

    def remote_find(self, q):
        words = [stem(w) for w in tl(q).split() if w]
        roots = [self.folder_path(v) for v in FOLDERS.values()]
        hits = self.find_files(words, roots, limit=5)
        if not hits:
            return "Bulamadım."
        return "\n".join(f"{i}. {os.path.basename(p)} ({os.path.basename(os.path.dirname(p))})" for i, p in enumerate(hits, 1))

    # ---------- hatırlatıcı ----------
    def reminder_command(self, t):
        if not any(w in t for w in ("hatırlat", "zamanlayıcı", "sayaç", "alarm", "pomodoro")):
            return None
        rem = self.cfg["reminders"]
        secs, dtxt = parse_duration(t)
        if secs:
            when = time.time() + secs
        else:
            when, dtxt = parse_clock(t, exact="alarm" in t)
        if when is None:
            if any(w in t for w in ("iptal", "sil", "temizle", "durdur", "kapat")):
                n = len(rem)
                with self.rem_lock:
                    rem.clear()
                save_cfg(self.cfg)
                return f"{n} kayıt iptal edildi." if n else "Kurulu bir şey yok."
            if any(w in t for w in ("göster", "listele", "neler var", "hangileri")):
                if not rem:
                    return "Kurulu hatırlatma ya da zamanlayıcı yok."
                return "\n".join(f"• {stamp(r['at'])} — {r['text']}" for r in sorted(rem, key=lambda r: r["at"]))
            if "pomodoro" in t:
                now = time.time()
                rem.append({"at": now + 1500, "text": "Pomodoro bitti, 5 dakika mola ver."})
                rem.append({"at": now + 1800, "text": "Mola bitti, çalışmaya dön."})
                save_cfg(self.cfg)
                return "Pomodoro başladı: 25 dk çalış, 5 dk mola."
            if "hatırlat" in t:
                return "Ne zaman? Örnek: '10 dakika sonra su içmemi hatırlat' ya da 'saat 15:30'da toplantıyı hatırlat'."
            return None
        msg = t.replace(dtxt, " ") if dtxt else t
        msg = re.sub(r"\b(sonra|bana|beni|hatırlat|hatırlatır mısın|zamanlayıcı|zamanlayıcıyı|sayaç|sayacı|alarm|alarmı|kur|ayarla|başlat|yarın|sabah|akşam|lütfen)\b", " ", msg)
        msg = re.sub(r"['’]?\b(da|de|ta|te)\b", " ", msg)
        msg = re.sub(r"\s+", " ", msg).strip(" ,.:;-'’")
        if ("zamanlayıcı" in t or "sayaç" in t) and "hatırlat" not in t:
            text = "Zamanlayıcı bitti" + (f": {msg}" if msg else "")
        elif "alarm" in t and "hatırlat" not in t:
            text = "Alarm" + (f": {msg}" if msg else "")
        else:
            text = f"Hatırlatma: {msg}" if msg else "Hatırlatma zamanı"
        rem.append({"at": when, "text": text})
        save_cfg(self.cfg)
        self.say = f"Tamam, {stamp(when)} için kuruldu."
        return f"Tamam, {stamp(when)} için kuruldu: {text}"

    def reminder_loop(self):
        while True:
            try:
                now = time.time()
                with self.rem_lock:
                    due = [r for r in self.cfg["reminders"] if r["at"] <= now]
                    if due:
                        self.cfg["reminders"][:] = [r for r in self.cfg["reminders"] if r["at"] > now]
                        save_cfg(self.cfg)
                if due:
                    for r in due:
                        self.fire(r, late=now - r["at"] > 90)
            except Exception as e:
                log_crash(type(e), e, e.__traceback__)
            time.sleep(1)

    def fire(self, r, late=False):
        text = r["text"]
        self.add_msg("⏰", text + (" (kaçırılmış)" if late else ""))
        self.ui(self.show)
        try:
            if self.tray:
                self.tray.notify(text, "Karrivan")
        except Exception:
            pass
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1000, 250)
        except Exception:
            pass
        if self.cfg["speak"]:
            self.busy = True
            try:
                speak(text, self.cfg["tts_rate"])
            finally:
                self.busy = False

    # ---------- sistem bilgisi ----------
    def sysinfo_command(self, t):
        def battery():
            b = psutil.sensors_battery()
            if b is None:
                return "Pil bilgisi yok (masaüstü bilgisayar olabilir)."
            s_ = f"Pil %{int(b.percent)}, " + ("şarj oluyor" if b.power_plugged else "şarjda değil")
            if not b.power_plugged and b.secsleft and b.secsleft > 0:
                s_ += f", yaklaşık {b.secsleft // 3600} sa {b.secsleft % 3600 // 60} dk kaldı"
            return s_ + "."

        def ram():
            vm = psutil.virtual_memory()
            return f"RAM %{vm.percent:.0f} dolu ({vm.used / 2**30:.1f} / {vm.total / 2**30:.1f} GB)."

        def cpu():
            return f"İşlemci kullanımı %{psutil.cpu_percent(interval=0.5):.0f}."

        def disk():
            path = os.environ.get("SystemDrive", "C:") + "\\"
            du = psutil.disk_usage(path)
            return f"Disk {path} %{du.percent:.0f} dolu, {du.free / 2**30:.0f} GB boş."

        def ip():
            try:
                so = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                so.connect(("8.8.8.8", 80))
                addr = so.getsockname()[0]
                so.close()
                return f"IP adresin: {addr} (bilgisayar adı: {socket.gethostname()})."
            except Exception:
                return "IP adresi bulunamadı (ağ bağlantısı yok olabilir)."

        if "sistem bilgisi" in t or "bilgisayar durumu" in t or "bilgisayarın durumu" in t:
            return "\n".join([battery(), ram(), cpu(), disk(), ip()])
        if "ip adres" in t:
            return ip()
        if len(t.split()) <= 6 and any(q in t for q in ("kaç", "durum", "ne kadar", "kullanım", "yüzde", "doluluk", "boş", "kalan", "bilgi")):
            if re.search(r"\b(pil|şarj)\b", t):
                return battery()
            if re.search(r"\b(ram|bellek)\b", t):
                return ram()
            if re.search(r"\b(işlemci|cpu)\b", t):
                return cpu()
            if re.search(r"\b(disk|depolama)\b", t):
                return disk()
        return None

    # ---------- dosya bulma / özetleme ----------
    def find_files(self, words, roots, limit=8, max_depth=4, timeout=15):
        t0 = time.time()
        hits = []
        for root in roots:
            base_depth = root.rstrip("\\/").count(os.sep)
            for dp, dns, fns in os.walk(root):
                if time.time() - t0 > timeout:
                    break
                depth = dp.count(os.sep) - base_depth
                if depth >= max_depth:
                    dns[:] = []
                else:
                    dns[:] = [d for d in dns if not d.startswith(".") and tl(d) not in SKIP_DIRS]
                for fn in fns:
                    low = tl(fn)
                    if all(w in low for w in words):
                        path = os.path.join(dp, fn)
                        try:
                            hits.append((os.path.getmtime(path), path))
                        except OSError:
                            pass
        hits.sort(reverse=True)
        out, seen = [], set()
        for _, pth in hits:
            if pth not in seen:
                seen.add(pth)
                out.append(pth)
        return out[:limit]

    def read_file_text(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            from pypdf import PdfReader
            parts, n = [], 0
            for pg in PdfReader(path).pages[:40]:
                tx = pg.extract_text() or ""
                parts.append(tx)
                n += len(tx)
                if n > MAXC:
                    break
            return "\n".join(parts)
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                if z.getinfo("word/document.xml").file_size > 30 * 1024 * 1024:
                    raise ValueError("Belge çok büyük")
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            xml = re.sub(r"</w:p>", "\n", xml)
            return html.unescape(re.sub(r"<[^>]+>", "", xml))
        if ext in TEXT_EXT:
            for enc in ("utf-8-sig", "cp1254", "latin-1"):
                try:
                    with open(path, encoding=enc) as f:
                        return f.read(MAXC * 2)
                except UnicodeDecodeError:
                    continue
        return None

    def summarize_file(self, path):
        if not os.path.isfile(path):
            return "Dosya bulunamadı."
        try:
            text = self.read_file_text(path)
        except Exception as e:
            return f"Dosya okunamadı: {e}"
        if text is None:
            return "Bu dosya türünü okuyamıyorum (txt, pdf, docx ve benzeri metin dosyaları desteklenir)."
        text = text.strip()
        if not text:
            return "Dosyada okunabilir metin yok (taranmış PDF olabilir)."
        cut = len(text) > MAXC
        out = self.ask_ai(f"Aşağıdaki '{os.path.basename(path)}' dosyasının içeriğini Türkçe olarak, önemli noktaları madde madde özetle:\n\n" + text[:MAXC], hist=False)
        return out + ("\n\n(Dosya uzun: ilk 12.000 karakter özetlendi.)" if cut else "")

    def pick_file(self):
        return filedialog.askopenfilename(parent=self, title="Özetlenecek dosya",
                                          filetypes=[("Metin, PDF, Word", "*.txt *.md *.csv *.json *.log *.pdf *.docx"), ("Tümü", "*.*")])

    def pick_file_summary(self):
        p = self.pick_file()
        if p:
            threading.Thread(target=self.process_summary, args=(p,), daemon=True).start()

    def process_summary(self, p):
        self.add_msg("Sen", f"Dosyayı özetle: {os.path.basename(p)}")
        self.set_status("Okuyorum...")
        try:
            reply = self.summarize_file(p)
        except Exception as e:
            reply = f"Hata: {e}"
        self.deliver(reply)

    # ---------- test ----------
    def self_test(self):
        threading.Thread(target=self._self_test, daemon=True).start()

    def _self_test(self):
        out = []
        if self.cfg["groq_key"]:
            out.append("✅ Groq anahtarı girilmiş")
            try:
                self.chat_call([{"role": "user", "content": "Sadece 'tamam' yaz."}], self.cfg["model"])
                out.append("✅ Yapay zekâ yanıt veriyor")
            except Exception as e:
                out.append(f"❌ Yapay zekâ: {e}")
        else:
            out.append("❌ Groq anahtarı yok")
        try:
            sd.check_input_settings(device=self.mic_index(), channels=1, dtype="int16", samplerate=SR)
            out.append("✅ Mikrofon kullanılabilir")
        except Exception as e:
            out.append(f"❌ Mikrofon: {e}")
        out.append(f"✅ Kısayol: {self.cfg['hotkey']}")
        out.append(f"📱 Telefon bağlantısı: {self.remote.status}" if self.cfg.get("remote_enabled") else "📱 Telefon bağlantısı kapalı")
        self.add_msg("Test", "\n".join(out))

    # ---------- ayarlar ----------
    def open_settings(self):
        if self.sw is not None and self.sw.winfo_exists():
            self.sw.focus()
            return
        w = ctk.CTkToplevel(self)
        self.sw = w
        w.title("Ayarlar")
        w.geometry("480x720")
        w.attributes("-topmost", True)
        f = ctk.CTkScrollableFrame(w)
        f.pack(fill="both", expand=True, padx=8, pady=8)
        c = self.cfg
        V = {}

        def head(t):
            ctk.CTkLabel(f, text=t, font=ctk.CTkFont(size=15, weight="bold"), anchor="w").pack(fill="x", pady=(16, 2))

        def label(t):
            ctk.CTkLabel(f, text=t, anchor="w").pack(fill="x", pady=(8, 0))

        def entry(key, title, show=None):
            label(title)
            e = ctk.CTkEntry(f, show=show)
            e.insert(0, str(c[key] or ""))
            e.pack(fill="x")
            V[key] = e

        def switch(key, title):
            v = ctk.BooleanVar(value=bool(c[key]))
            ctk.CTkSwitch(f, text=title, variable=v).pack(anchor="w", pady=4)
            V[key] = v

        def option(key, title, values):
            label(title)
            v = ctk.StringVar(value=str(c[key]))
            ctk.CTkOptionMenu(f, values=values, variable=v).pack(fill="x")
            V[key] = v

        def slider(key, title, lo, hi, steps):
            label(title)
            v = ctk.DoubleVar(value=float(c[key]))
            ctk.CTkSlider(f, from_=lo, to=hi, number_of_steps=steps, variable=v).pack(fill="x")
            V[key] = v

        head("Yapay zekâ")
        entry("groq_key", "Groq anahtarı", show="*")
        entry("model", "Ana model")
        entry("backup_model", "Yedek model")
        entry("stt_model", "Ses tanıma modeli")
        entry("language", "Konuşma dili (tr, en...)")
        entry("translate_to", "Çeviri hedef dili")

        head("Dinleme")
        option("mode", "Mod", ["kısayol", "hep dinle"])
        ctk.CTkLabel(f, text="Dikkat: 'hep dinle' modunda ortamdaki konuşmalar, uyandırma kelimesi kontrol edilmeden önce "
                             "tanıma için Groq'a gönderilir. Gizlilik için varsayılan 'kısayol' modunu öner.",
                     anchor="w", text_color="gray", wraplength=400, justify="left").pack(fill="x")
        entry("hotkey", "Genel kısayol (ör. ctrl+alt+m)")
        entry("wake_word", "Uyandırma kelimesi (hep dinle modunda)")
        option("mic_device", "Mikrofon", mic_list())
        slider("mic_threshold", "Hep dinle hassasiyeti (düşük = daha hassas)", 100, 3000, 29)

        head("Ses")
        switch("speak", "Cevapları sesli oku")
        switch("save_history", "Sohbet geçmişini bu bilgisayara kaydet")
        slider("tts_rate", "Konuşma hızı", -5, 5, 10)

        head("Windows")
        switch("autostart", "Windows açılışında başlat")
        switch("start_minimized", "Küçültülmüş başla")
        switch("tray", "Sistem tepsisine küçül")
        switch("on_top", "Her zaman üstte")
        switch("confirm_danger", "Kapat/uyut gibi komutlarda onay iste")
        switch("open_executables", "Dosya açarken programları da çalıştır (.exe, .bat, .lnk...). Kapalıyken yalnızca klasörde gösterir")
        switch("ssl_verify", "SSL sertifika doğrulaması (KAPATMAK GÜVENSİZ: anahtarların çalınabilir)")

        head("Telefon bağlantısı (uzaktan yönetim)")
        if not remote.valid(c.get("remote_code")):
            c["remote_code"] = remote.new_code()
            save_cfg(c)
        switch("remote_enabled", "Telefondan yönetime izin ver")
        switch("remote_allow_power", "Uzaktan kapat / yeniden başlat / uyut'a izin ver")
        switch("remote_allow_close", "Uzaktan program kapatmaya izin ver")
        entry("remote_relay", "Aktarım sunucusu (varsayılan https://ntfy.sh)")
        label("Eşleştirme kodu (telefonda ⚙ Ayarlar > BİLGİSAYAR > Bilgisayarım bölümüne gir)")
        code_lbl = ctk.CTkLabel(f, text=remote.pretty(c["remote_code"]), anchor="w",
                                font=ctk.CTkFont(family="Consolas", size=16, weight="bold"))
        code_lbl.pack(fill="x", pady=4)
        ctk.CTkLabel(f, text="Durum: " + self.remote.status, anchor="w", text_color="gray").pack(fill="x")

        def copy_code():
            pyperclip.copy(remote.pretty(c["remote_code"]))

        def make_new_code():
            if messagebox.askyesno("Karrivan", "Yeni kod üretilsin mi? Telefondaki eski bağlantı çalışmaz olur.", parent=w):
                c["remote_code"] = remote.new_code()
                save_cfg(c)
                code_lbl.configure(text=remote.pretty(c["remote_code"]))
                self.remote.configure()

        row2 = ctk.CTkFrame(f, fg_color="transparent")
        row2.pack(fill="x", pady=4)
        ctk.CTkButton(row2, text="Kodu kopyala", width=110, command=copy_code).pack(side="left", padx=4)
        ctk.CTkButton(row2, text="Yeni kod üret", width=110, command=make_new_code).pack(side="left", padx=4)

        head("Offhand (ekran ajanı, deneysel)")
        ctk.CTkLabel(f, text="Offhand fareyi ve klavyeyi kullanarak görev yapar: 'offhand: Chrome'da hava durumuna bak'. "
                             "Ekrandaki öğe adları yapay zekâya (Groq) gider. Durdurmak: fareyi sol üst köşeye götür ya da Ctrl+Alt+X.",
                     anchor="w", text_color="gray", wraplength=400, justify="left").pack(fill="x")
        switch("agent_enabled", "Offhand'ı aç")
        switch("remote_allow_agent", "Telefondan görev verilebilsin")
        switch("agent_vision", "Görsel mod (ekran görüntüsü de yapay zekâya gider)")
        entry("agent_vision_model", "Görsel model (Groq'ta görüntü destekleyen bir model)")
        entry("agent_max_steps", "En fazla adım sayısı")

        head("Şehir ve namaz vakitleri")
        entry("city", "Şehir (hava durumu ve namaz vakitleri)")
        entry("country", "Ülke (namaz vakitleri için, ör. Turkey)")
        switch("prayer_alerts", "Namaz vakti uyarıları")
        entry("prayer_lead", "Kaç dakika önceden uyarsın (0 = tam vaktinde)")

        head("Görünüm (yeniden başlatınca tam uygulanır)")
        option("theme", "Tema", ["dark", "light", "system"])
        option("accent", "Vurgu rengi", ["blue", "green", "dark-blue"])

        head("Programlarım (her satır: isim=komut)")
        apps_box = ctk.CTkTextbox(f, height=140)
        apps_box.insert("1.0", "\n".join(f"{k}={v}" for k, v in c["apps"].items()))
        apps_box.pack(fill="x")

        def save():
            old_ssl = c.get("ssl_verify", True)
            for k, v in V.items():
                val = v.get()
                c[k] = val.strip() if isinstance(val, str) else val
            try:
                c["prayer_lead"] = max(0, int(str(c["prayer_lead"]).strip() or 0))
            except ValueError:
                c["prayer_lead"] = 0
            if old_ssl and not c.get("ssl_verify", True):
                if not messagebox.askyesno("Karrivan", "SSL doğrulamasını kapatmak, ağdaki biri Groq anahtarını ve verilerini "
                                                  "okuyabilir demektir. Yalnızca güvendiğin okul/iş ağında ve başka çare yoksa kapat.\n\n"
                                                  "Yine de kapatılsın mı?", parent=w):
                    c["ssl_verify"] = True
            c["agent_max_steps"] = screen_agent.clamp(c.get("agent_max_steps"), 3, 40, 15)
            c["tts_rate"] = int(c["tts_rate"])
            c["mic_threshold"] = int(c["mic_threshold"])
            apps = {}
            for line in apps_box.get("1.0", "end").splitlines():
                if "=" in line:
                    a, b = line.split("=", 1)
                    if a.strip() and b.strip():
                        apps[tl(a.strip())] = b.strip()
            c["apps"] = apps
            save_cfg(c)
            self.apply_settings()
            w.destroy()

        def backup():
            p = filedialog.asksaveasfilename(parent=w, defaultextension=".json", initialfile="mem-pc-yedek.json")
            if p:
                save_json(p, {k: v for k, v in c.items() if k in RESTORE_ALLOWED})

        def restore():
            p = filedialog.askopenfilename(parent=w, filetypes=[("JSON", "*.json")])
            if p:
                data = sanitize_restore(load_json(p, None), DEFAULTS)
                if data:
                    for k, v in data.items():
                        self.cfg[k] = v
                    save_cfg(self.cfg)
                    self.apply_settings()
                    messagebox.showinfo("Karrivan", f"{len(data)} tercih geri yüklendi. Anahtarlar, telefon kodu ve uzaktan yönetim "
                                               "izinleri güvenlik için yedekten alınmaz.", parent=w)
                    w.destroy()
                    self.after(200, self.open_settings)
                else:
                    messagebox.showwarning("Karrivan", "Bu dosyada geri yüklenebilir güvenli ayar bulunamadı.", parent=w)

        def open_crash():
            if os.path.exists(CRASH_PATH):
                os.startfile(CRASH_PATH)
            else:
                messagebox.showinfo("Karrivan", "Çökme kaydı yok.", parent=w)

        head("Yedek")
        ctk.CTkLabel(f, text="Yedek dosyası yalnızca tercihleri içerir; Groq anahtarı ve telefon kodu yedeğe girmez.", anchor="w",
                     text_color="gray", wraplength=400, justify="left").pack(fill="x")
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", pady=6)
        ctk.CTkButton(row, text="Yedekle", width=100, command=backup).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Geri yükle", width=100, command=restore).pack(side="left", padx=4)
        ctk.CTkButton(row, text="Çökme kaydı", width=100, command=open_crash).pack(side="left", padx=4)
        ctk.CTkButton(f, text="Kaydet", command=save).pack(fill="x", pady=(16, 8))

    def apply_settings(self):
        c = self.cfg
        ctk.set_appearance_mode(c["theme"])
        self.attributes("-topmost", bool(c["on_top"]))
        self.bind_hotkey()
        self.remote.configure()
        set_autostart(bool(c["autostart"]))
        if c["tray"]:
            self.make_tray()
        else:
            self.drop_tray()
        if c["mode"] == "hep dinle":
            self.start_always()
        else:
            self.always_on = False
            self.set_status("Hazır")


_mutex_handle = None


def single_instance():
    """Aynı anda yalnızca bir MEM-PC çalışsın (çift komut ve çakışan kısayolları önler)."""
    global _mutex_handle
    try:
        _mutex_handle = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\MEM-PC-single-instance")
        return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return True


SHOW_EVENT_NAME = "Local\\MEM-PC-show-window"


def signal_existing():
    """Çalışan MEM-PC'ye 'pencereni göster' sinyali gönderir. Başarılıysa True."""
    try:
        k = ctypes.windll.kernel32
        h = k.CreateEventW(None, False, False, SHOW_EVENT_NAME)
        return bool(h) and bool(k.SetEvent(h))
    except Exception:
        return False


if __name__ == "__main__":
    if not single_instance():
        if not signal_existing():
            try:
                ctypes.windll.user32.MessageBoxW(0, "Karrivan zaten çalışıyor. Sistem tepsisindeki simgeye bak.", "Karrivan", 0x40)
            except Exception:
                pass
        sys.exit(0)
    App().mainloop()
