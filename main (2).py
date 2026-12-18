# -*- coding: utf-8 -*-
"""MEM Personal Assistant - Windows sürümü"""
import os, sys, io, re, json, time, wave, queue, ctypes, datetime, threading, webbrowser, subprocess, traceback

import numpy as np
import requests
import sounddevice as sd
import pyperclip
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
}

FOLDERS = {"indirilenler": "Downloads", "belgeler": "Documents", "masaüstü": "Desktop",
           "resimler": "Pictures", "müzik": "Music", "videolar": "Videos"}
DAYS = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]


def tl(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log_crash(type(e), e, e.__traceback__)


# Groq'un kapattığı eski modeller -> yeni karşılıkları
RETIRED = {"llama-3.3-70b-versatile": "openai/gpt-oss-120b",
           "llama-3.1-8b-instant": "openai/gpt-oss-20b"}


def load_cfg():
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg.update(load_json(CFG_PATH, {}))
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
    global _speech_proc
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
        self.title(f"MEM Personal Assistant {VERSION}")
        self.geometry("520x680")
        self.attributes("-topmost", bool(self.cfg["on_top"]))
        self.recording = False
        self.always_on = False
        self.busy = False
        self.tray = None
        self.sw = None
        self.ui_q = queue.Queue()
        self.history = load_json(HIST_PATH, [])
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        for h in self.history[-20:]:
            self.add_msg("Sen" if h["role"] == "user" else "MEM", h["content"])
        self.after(80, self.pump)
        self.bind_hotkey()
        self.make_tray()
        if self.cfg["mode"] == "hep dinle":
            self.start_always()
        if "--minimized" in sys.argv or self.cfg["start_minimized"]:
            self.after(300, self.hide)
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
        ctk.CTkLabel(top, text="MEM", font=ctk.CTkFont(size=20, weight="bold")).pack(side="left", padx=8)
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
        ctk.CTkButton(foot, text="Sohbeti temizle", width=110, command=self.clear_chat).pack(side="left", padx=4)
        ctk.CTkButton(foot, text="Kendini test et", width=110, command=self.self_test).pack(side="left", padx=4)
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
            self.tray = pystray.Icon(APP, img, "MEM", menu)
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
        if wake:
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

    def process(self, text):
        text = text.strip()
        if not text:
            return
        self.add_msg("Sen", text)
        self.set_status("Düşünüyorum...")
        try:
            reply = self.local_command(text)
            if reply is None:
                reply = self.ask_ai(text)
                self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
                self.history = self.history[-40:]
                save_json(HIST_PATH, self.history)
        except Exception as e:
            reply = f"Hata: {e}"
        self.add_msg("MEM", reply)
        self.set_status("Hazır")
        if self.cfg["speak"]:
            self.busy = True
            try:
                speak(reply, self.cfg["tts_rate"])
            finally:
                self.busy = False

    def chat_call(self, msgs, model):
        r = requests.post(CHAT_URL, headers={"Authorization": "Bearer " + self.cfg["groq_key"]},
                          json={"model": model, "messages": msgs, "temperature": 0.6}, timeout=60, verify=self.cfg.get("ssl_verify", True))
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code}: {r.text[:200]}")
        return r.json()["choices"][0]["message"]["content"].strip()

    def ask_ai(self, text, hist=True):
        if not self.cfg["groq_key"]:
            return "Önce Ayarlar'dan Groq anahtarını gir."
        sysmsg = ("Sen MEM adında, Windows bilgisayarda çalışan kişisel sesli asistansın. "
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
        return bool(self.on_main(lambda: messagebox.askyesno("MEM", msg)))

    def open_target(self, target):
        subprocess.Popen(f'start "" "{target}"', shell=True)

    def local_command(self, raw):
        t = tl(raw).strip().strip(".!?").strip()
        cfg = self.cfg

        # hafıza
        if t.startswith("hatırla"):
            fact = raw.strip()[7:].lstrip(" :,-").strip()
            if not fact:
                return "Neyi hatırlamamı istiyorsun?"
            cfg["memory"].append(fact)
            save_json(CFG_PATH, cfg)
            return f"Tamam, aklımda: {fact}"
        if t in ("hafızayı göster", "neler hatırlıyorsun"):
            return "\n".join("- " + m for m in cfg["memory"]) or "Henüz bir şey hatırlamıyorum."
        if t in ("hafızayı temizle", "hafızayı sil"):
            if self.confirm("Tüm hafıza silinsin mi?"):
                cfg["memory"] = []
                save_json(CFG_PATH, cfg)
                return "Hafıza temizlendi."
            return "Vazgeçtim."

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
                subprocess.Popen("rundll32.exe powrprof.dll,SetSuspendState 0,1,0", shell=True)
                return "Uyku moduna geçiliyor."
            return "Vazgeçtim."
        if t in ("kapatmayı iptal et", "yeniden başlatmayı iptal et"):
            subprocess.run(["shutdown", "/a"])
            return "İptal edildi."

        # ekran görüntüsü
        if "ekran görüntüsü" in t:
            folder = os.path.join(os.path.expanduser("~"), "Pictures", "MEM")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, datetime.datetime.now().strftime("ss_%Y%m%d_%H%M%S.png"))
            ImageGrab.grab().save(path)
            return f"Ekran görüntüsü kaydedildi: {path}"

        # listeler
        m = re.match(r"^(\w+) listesine (.+?) ekle$", t)
        if m:
            cfg["lists"].setdefault(m.group(1), []).append(m.group(2))
            save_json(CFG_PATH, cfg)
            return f"{m.group(2)} {m.group(1)} listesine eklendi."
        m = re.match(r"^(\w+) listesi(?:ni)? (oku|göster|temizle)$", t)
        if m:
            name, act = m.group(1), m.group(2)
            if act == "temizle":
                cfg["lists"][name] = []
                save_json(CFG_PATH, cfg)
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

        # klasör / program açma
        m = re.match(r"^(.+)\s+(?:aç|başlat|çalıştır)$", t)
        if m:
            name = re.sub(r"['’](?:yi|yı|yu|yü|i|ı|u|ü|nı|ni|nu|nü)$", "", m.group(1)).strip()
            for k, folder in FOLDERS.items():
                if k in name:
                    os.startfile(os.path.join(os.path.expanduser("~"), folder))
                    return f"{k} klasörü açıldı."
            best = None
            for k, target in cfg["apps"].items():
                if name == k or (name.startswith(k) and len(name) - len(k) <= 4):
                    if best is None or len(k) > len(best[0]):
                        best = (k, target)
            if best:
                self.open_target(best[1])
                return f"{best[0]} açılıyor."
        return None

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
        entry("hotkey", "Genel kısayol (ör. ctrl+alt+m)")
        entry("wake_word", "Uyandırma kelimesi (hep dinle modunda)")
        option("mic_device", "Mikrofon", mic_list())
        slider("mic_threshold", "Hep dinle hassasiyeti (düşük = daha hassas)", 100, 3000, 29)

        head("Ses")
        switch("speak", "Cevapları sesli oku")
        slider("tts_rate", "Konuşma hızı", -5, 5, 10)

        head("Windows")
        switch("autostart", "Windows açılışında başlat")
        switch("start_minimized", "Küçültülmüş başla")
        switch("tray", "Sistem tepsisine küçül")
        switch("on_top", "Her zaman üstte")
        switch("confirm_danger", "Kapat/uyut gibi komutlarda onay iste")
        switch("ssl_verify", "SSL sertifika doğrulaması (kapatmak güvensiz, son çare)")

        head("Görünüm (yeniden başlatınca tam uygulanır)")
        option("theme", "Tema", ["dark", "light", "system"])
        option("accent", "Vurgu rengi", ["blue", "green", "dark-blue"])

        head("Programlarım (her satır: isim=komut)")
        apps_box = ctk.CTkTextbox(f, height=140)
        apps_box.insert("1.0", "\n".join(f"{k}={v}" for k, v in c["apps"].items()))
        apps_box.pack(fill="x")

        def save():
            for k, v in V.items():
                val = v.get()
                c[k] = val.strip() if isinstance(val, str) else val
            c["tts_rate"] = int(c["tts_rate"])
            c["mic_threshold"] = int(c["mic_threshold"])
            apps = {}
            for line in apps_box.get("1.0", "end").splitlines():
                if "=" in line:
                    a, b = line.split("=", 1)
                    if a.strip() and b.strip():
                        apps[tl(a.strip())] = b.strip()
            c["apps"] = apps
            save_json(CFG_PATH, c)
            self.apply_settings()
            w.destroy()

        def backup():
            p = filedialog.asksaveasfilename(parent=w, defaultextension=".json", initialfile="mem-pc-yedek.json")
            if p:
                save_json(p, c)

        def restore():
            p = filedialog.askopenfilename(parent=w, filetypes=[("JSON", "*.json")])
            if p:
                data = load_json(p, None)
                if isinstance(data, dict):
                    self.cfg = json.loads(json.dumps(DEFAULTS))
                    self.cfg.update(data)
                    save_json(CFG_PATH, self.cfg)
                    self.apply_settings()
                    w.destroy()
                    self.after(200, self.open_settings)

        def open_crash():
            if os.path.exists(CRASH_PATH):
                os.startfile(CRASH_PATH)
            else:
                messagebox.showinfo("MEM", "Çökme kaydı yok.", parent=w)

        head("Yedek")
        ctk.CTkLabel(f, text="Yedek dosyası Groq anahtarını da içerir, kimseyle paylaşma.", anchor="w",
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


if __name__ == "__main__":
    App().mainloop()
