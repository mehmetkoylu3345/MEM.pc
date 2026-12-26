# -*- coding: utf-8 -*-
"""MEM-PC ayar penceresi.

Kategorili yan menü, arama, her ayar için açıklama, bağlı ayarların otomatik pasifleşmesi, anında doğrulama,
test düğmeleri (Groq anahtarı, mikrofon, ses, aktarım sunucusu), canlı durum göstergeleri, kaydedilmemiş
değişiklik takibi, riskli ayarlarda onay. Değişiklikler "taslak" üzerinde yapılır; Uygula/Kaydet'e basınca geçerli olur.
"""
import os
import copy
import queue
import threading
import webbrowser
import subprocess

import customtkinter as ctk
from tkinter import messagebox, filedialog

GREEN, RED, AMBER = "#2e9d5b", "#d9534f", "#e0a030"
GRAY = ("#5b6275", "#8f97ad")
CARD = ("#ffffff", "#171b26")
SIDE = ("#eceef5", "#0c0f16")
BG = ("#f5f6fa", "#10131b")
NAV_ON = ("#dfe3fb", "#252c4a")
ACCENT = ("#4f5bd5", "#7c87ff")
BAD_TARGET = set('&|<>^%"\r\n')


def tl(s):
    return str(s).replace("İ", "i").replace("I", "ı").lower()


def S(key, kind, label, help="", **kw):
    d = {"key": key, "kind": kind, "label": label, "help": help}
    d.update(kw)
    return d


def C(name, **kw):
    d = {"key": None, "kind": "custom", "block": name, "label": "", "help": ""}
    d.update(kw)
    return d


HEP = lambda d: d.get("mode") == "hep dinle"
REMOTE = lambda d: bool(d.get("remote_enabled"))
AGENT = lambda d: bool(d.get("agent_enabled"))

PAGES = [
    ("home", "✨", "Genel bakış", "Her şeyin durumu tek ekranda", [C("home")]),
    ("general", "🏠", "Genel", "Başlatma ve pencere davranışı", [
        S("autostart", "switch", "Windows açılışında başlat", "Bilgisayar açılınca MEM-PC arka planda hazır olur.", kw="otomatik başlat açılış"),
        S("start_minimized", "switch", "Küçültülmüş başla", "Açılışta pencere gelmez; kısayolla ya da tepsi simgesiyle çağırırsın."),
        S("tray", "switch", "Pencereyi kapatınca sistem tepsisine küçül",
          "Açıkken X'e basınca program kapanmaz, saatin yanındaki ^ simgesinde çalışmaya devam eder (kısayol ve telefon komutları için gerekli). "
          "Kapatırsan X programı tamamen kapatır.", kw="tepsi x kapat"),
        S("on_top", "switch", "Her zaman üstte", "Karrivan penceresi diğer pencerelerin önünde kalır."),
        S("confirm_danger", "switch", "Kapat / uyut / yeniden başlat komutlarında onay iste",
          "Sesle ya da yazıyla verilen güç komutlarından önce 'Emin misin?' sorar.", kw="güç onay"),
    ]),
    ("ai", "🧠", "Yapay zekâ", "Groq bağlantısı, modeller ve diller", [
        S("groq_key", "secret", "Groq anahtarı", "Sohbet, özetleme ve ses tanıma için gerekli. Ücretsiz alınır. Anahtar bu bilgisayarda şifreli saklanır.",
          test="groq", link=("Anahtar al", "https://console.groq.com/keys"), kw="api key anahtar groq"),
        S("model", "combo", "Ana model", "Sohbet ve komutlar için kullanılır. Groq bir modeli kapatırsa buradan değiştir.",
          options=["openai/gpt-oss-120b", "openai/gpt-oss-20b"], kw="model llm"),
        S("backup_model", "combo", "Yedek model", "Ana model hata verirse otomatik denenir.", options=["openai/gpt-oss-20b", "openai/gpt-oss-120b"]),
        S("stt_model", "combo", "Ses tanıma modeli", "Konuştuklarını yazıya çevirir. Turbo daha hızlı, v3 daha doğrudur.",
          options=["whisper-large-v3-turbo", "whisper-large-v3"], kw="whisper stt konuşma tanıma"),
        S("language", "entry", "Konuşma dili", "İki harfli dil kodu: tr, en, de ...", width=80),
        S("translate_to", "entry", "Çeviri hedef dili", "'çevir: ...' ve 'panoyu çevir' komutları bu dile çevirir (örn. İngilizce).", width=160),
    ]),
    ("voice", "🎙", "Ses ve dinleme", "Mikrofon, kısayol ve sesli cevap", [
        S("mode", "choice", "Dinleme modu", "Kısayol: tuşa basınca dinler (gizlilik için önerilir). Hep dinle: sürekli dinler, uyandırma kelimesini bekler.",
          choices=[("Kısayolla (öneri)", "kısayol"), ("Hep dinle", "hep dinle")], kw="dinle wake kısayol"),
        C("hep_warning"),
        S("hotkey", "hotkey", "Genel kısayol", "Hangi pencerede olursan ol, bu tuşlara basınca dinlemeyi başlatır/durdurur.", kw="kısayol tuş ctrl alt"),
        S("wake_word", "entry", "Uyandırma kelimesi", "Hep dinle modunda cümleye bununla başla: 'mem, saat kaç?'", requires=HEP, width=160),
        S("mic_device", "mic", "Mikrofon", "Boşsa Windows'un varsayılan mikrofonu kullanılır."),
        C("mic_meter"),
        S("mic_threshold", "slider", "Konuşma algılama eşiği", "Düşük değer daha hassas (fısıltıyı da yakalar), yüksek değer gürültüyü yok sayar. Yukarıdaki testle ayarla.",
          min=100, max=3000, step=50, requires=HEP),
        S("speak", "switch", "Cevapları sesli oku", "Kapalıyken yalnızca yazıyla cevap verir."),
        S("tts_rate", "slider", "Konuşma hızı", "Sesli okuma hızı (0 normal).", min=-5, max=5, step=1, test="speak", requires=lambda d: bool(d.get("speak"))),
    ]),
    ("phone", "📱", "Telefon", "Telefondan bilgisayarı yönetme", [
        C("phone_status"),
        S("remote_enabled", "switch", "Telefondan yönetime izin ver", "Açıkken telefon uygulaması şifreli bağlantıyla komut gönderebilir. Kapalıyken hiçbir komut kabul edilmez.", kw="uzaktan telefon"),
        C("phone_code", requires=REMOTE),
        S("lan_transfer", "switch", "Wi-Fi ile dosya alımı", "Telefon aynı ağdayken 30 MB'a kadar dosyayı doğrudan gönderir. Windows Güvenlik Duvarı sorarsa yalnızca özel ağlara izin ver.", requires=REMOTE),
        S("remote_allow_close", "switch", "Uzaktan program kapatmaya izin ver", "Telefondan 'Chrome'u kapat' gibi komutlar (program nazikçe kapatılır).", requires=REMOTE),
        S("remote_allow_power", "switch", "Uzaktan kapat / yeniden başlat / uyut'a izin ver", "Bilgisayarı telefondan kapatabilirsin. Telefon uygulaması ayrıca onay sorar.",
          requires=REMOTE, danger=True),
        S("remote_relay", "entry", "Aktarım sunucusu", "Boşsa https://ntfy.sh kullanılır. Komutlar şifreli olsa da kendi sunucunu kullanmak istersen adresini yaz (https gerekir).",
          requires=REMOTE, width=300, placeholder="https://ntfy.sh"),
        C("phone_tools", requires=REMOTE),
    ]),
    ("offhand", "🤖", "Offhand", "Ekranı kendisi kullanan görev ajanı (deneysel)", [
        C("offhand_info"),
        S("agent_enabled", "switch", "Offhand'ı aç", "Kapalıyken 'offhand: ...' komutu ve telefondan görev gönderme çalışmaz.", kw="ajan skydive görev fare klavye"),
        S("remote_allow_agent", "switch", "Telefondan görev verilebilsin", "Telefon uygulamasından Offhand'a görev gönderilebilir. Telefondan başlayan görevlerde riskli adımlarda durur.",
          requires=lambda d: bool(d.get("agent_enabled")) and bool(d.get("remote_enabled")), danger=True),
        S("agent_vision", "switch", "Görsel mod", "Ekran görüntüsü de yapay zekâya gönderilir (öğeler okunamazsa işe yarar). Gizlilik: ekranında ne varsa Groq'a gider.",
          requires=AGENT, danger=True),
        S("agent_vision_model", "combo", "Görsel model", "Görüntü destekleyen bir Groq modeli. Model adları değişirse buradan güncelle.",
          options=["qwen/qwen3.8-27b"], requires=lambda d: bool(d.get("agent_enabled")) and bool(d.get("agent_vision"))),
        S("agent_max_steps", "int", "En fazla adım", "Bir görev için en fazla kaç hareket yapılsın (3-40).", min=3, max=40, requires=AGENT, width=80),
        S("agent_timeout", "int", "En uzun süre (saniye)", "Görev bu sürede bitmezse durur (30-900).", min=30, max=900, requires=AGENT, width=80),
    ]),
    ("features", "🧰", "Özellikler", "Şehir, namaz vakitleri, programlar, hafıza", [
        S("city", "entry", "Şehir", "Hava durumu ve namaz vakitleri için. Örn: Ankara", width=200),
        S("country", "entry", "Ülke", "Namaz vakitleri için İngilizce ülke adı. Örn: Turkey", width=200),
        S("prayer_alerts", "switch", "Namaz vakti uyarıları", "Vakit girince bildirim ve sesli uyarı verir (Diyanet takvimi). Şehir gerekir.", kw="ezan vakit"),
        S("prayer_lead", "int", "Kaç dakika önce uyarsın", "0 = tam vaktinde.", min=0, max=120, requires=lambda d: bool(d.get("prayer_alerts")), width=80),
        C("apps_editor"),
        C("memory_editor"),
    ]),
    ("security", "🛡", "Gizlilik ve güvenlik", "Dosya açma, bağlantı güvenliği, yedek ve kayıtlar", [
        S("open_executables", "switch", "Dosya açarken programları da çalıştır (.exe, .bat, .lnk ...)",
          "Açıkken 'son indirilen dosyayı aç' bu türleri doğrudan çalıştırır. Kapalıyken yalnızca klasörde gösterir.", danger=True, kw="exe çalıştır"),
        S("ssl_verify", "switch", "SSL sertifikasını doğrula (açık kalması önerilir)",
          "Kapatırsan ağdaki biri Groq anahtarını ve verilerini okuyabilir. Yalnızca güvendiğin okul/iş ağında ve başka çare yoksa kapat.", danger=True, kw="ssl sertifika"),
        S("save_history", "switch", "Sohbet geçmişini bu bilgisayara kaydet", "Kapalıyken sohbetler diske yazılmaz.", kw="geçmiş gizlilik"),
        C("security_actions"),
    ]),
    ("look", "🎨", "Görünüm", "Tema ve renk", [
        S("theme", "choice", "Tema", "Koyu, açık ya da Windows'u izle. Hemen uygulanır.", choices=[("Koyu", "dark"), ("Açık", "light"), ("Sistem", "system")]),
        S("accent", "choice", "Vurgu rengi", "Düğme ve anahtar rengi. Programı yeniden başlatınca tam uygulanır.",
          choices=[("Mavi", "blue"), ("Yeşil", "green"), ("Koyu mavi", "dark-blue")]),
    ]),
    ("about", "ℹ️", "Hakkında", "Sürüm, kayıt dosyaları ve araçlar", [C("about")]),
]
SECTIONS = {"autostart": "Başlangıç", "on_top": "Pencere ve onaylar", "groq_key": "Bağlantı", "model": "Modeller", "language": "Diller",
            "mode": "Dinleme", "mic_device": "Mikrofon", "speak": "Sesli cevap", "remote_enabled": "İzinler", "lan_transfer": "Dosya aktarımı", "remote_relay": "Gelişmiş",
            "agent_enabled": "Çalıştırma", "agent_vision": "Görsel mod", "agent_max_steps": "Sınırlar", "city": "Konum ve namaz"}
for _p in PAGES:
    for _sp in _p[4]:
        if _sp["key"] in SECTIONS:
            _sp["sec"] = SECTIONS[_sp["key"]]
PAGE_BY_ID = {p[0]: p for p in PAGES}
SECRET_KEYS = ("groq_key", "remote_code")
EXTRA_KEYS = ("apps", "memory", "remote_code")


def all_keys():
    ks = []
    for p in PAGES:
        for sp in p[4]:
            if sp["key"]:
                ks.append(sp["key"])
    return ks + [k for k in EXTRA_KEYS if k not in ks]


class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, app, ctx, page=None):
        super().__init__(app)
        self.app, self.ctx = app, ctx
        self.title("Karrivan ayarları")
        w, h = 1040, 740
        self.geometry(f"{w}x{h}+{max(0, (self.winfo_screenwidth() - w) // 2)}+{max(0, (self.winfo_screenheight() - h) // 3)}")
        self.minsize(880, 580)
        self.q = queue.Queue()
        self.f_title = ctk.CTkFont(size=24, weight="bold")
        self.f_label = ctk.CTkFont(size=14, weight="bold")
        self.f_small = ctk.CTkFont(size=12)
        self.f_mono = ctk.CTkFont(family="Consolas", size=18, weight="bold")
        self.keys = all_keys()
        self.orig = {k: copy.deepcopy(app.cfg.get(k, ctx.DEFAULTS.get(k))) for k in self.keys}
        if not ctx.remote.valid(self.orig.get("remote_code")):
            self.orig["remote_code"] = ctx.remote.new_code()
            app.cfg["remote_code"] = self.orig["remote_code"]
            ctx.save_cfg(app.cfg)  # kod hemen kalıcı olur (telefona girilebilsin)
        self.d = copy.deepcopy(self.orig)
        self.errors = {}
        self.page_id = None
        self.searching = False
        self.cur_specs = []
        self.ctrl, self.errlbl, self.lablbl = {}, {}, {}
        self.live = {}
        self.on_change = []
        self.apps_pairs = [[n, t] for n, t in self.d["apps"].items()]
        self.meter_running = False
        self.meter_level = 0.0
        self._build_shell()
        self.show_page(page if page in PAGE_BY_ID else "home")
        for i, pg in enumerate(PAGES[:9]):
            self.bind(f"<Control-Key-{i + 1}>", lambda e, p=pg[0]: self.show_page(p))
        self.protocol("WM_DELETE_WINDOW", self.try_close)
        self.bind("<Escape>", lambda e: self.try_close())
        self.bind("<Control-s>", lambda e: self.commit(False))
        self.bind("<Escape>", lambda e: self.try_close())
        self.bind("<Control-f>", lambda e: self.search_entry.focus_set())
        self.after(100, self._pump)
        self.after(600, self._tick)
        self.lift()
        self.focus_force()

    # ------------------------------------------------------------ iskelet
    def _build_shell(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        side = ctk.CTkFrame(self, width=250, corner_radius=0, fg_color=SIDE)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        ctk.CTkLabel(side, text="Karrivan", font=ctk.CTkFont(size=26, weight="bold")).pack(anchor="w", padx=18, pady=(18, 0))
        ctk.CTkLabel(side, text="Ayarlar", font=self.f_small, text_color=GRAY).pack(anchor="w", padx=19, pady=(0, 10))
        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(side, textvariable=self.search_var, placeholder_text="Ayarlarda ara (Ctrl+F)", height=34)
        self.search_entry.pack(fill="x", padx=14, pady=(0, 10))
        self.search_var.trace_add("write", lambda *a: self._on_search())
        self.nav = {}
        for pid, icon, title, sub, specs in PAGES:
            b = ctk.CTkButton(side, text=f"{icon}   {title}", anchor="w", height=42, corner_radius=12, fg_color="transparent",
                              text_color=("gray10", "gray92"), hover_color=NAV_ON, command=lambda p=pid: self.show_page(p))
            b.pack(fill="x", padx=10, pady=1)
            self.nav[pid] = b
        chips = ctk.CTkFrame(side, fg_color="transparent")
        chips.pack(side="bottom", fill="x", padx=14, pady=14)
        self.chip_ai = ctk.CTkLabel(chips, text="", anchor="w", font=self.f_small)
        self.chip_phone = ctk.CTkLabel(chips, text="", anchor="w", font=self.f_small)
        self.chip_agent = ctk.CTkLabel(chips, text="", anchor="w", font=self.f_small)
        for c in (self.chip_ai, self.chip_phone, self.chip_agent):
            c.pack(fill="x", pady=1)

        main = ctk.CTkFrame(self, corner_radius=0, fg_color=BG)
        main.grid(row=0, column=1, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(main, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 6))
        self.h_title = ctk.CTkLabel(head, text="", font=self.f_title, anchor="w")
        self.h_title.pack(anchor="w")
        self.h_sub = ctk.CTkLabel(head, text="", font=self.f_small, text_color=GRAY, anchor="w")
        self.h_sub.pack(anchor="w")
        self.body = ctk.CTkScrollableFrame(main, fg_color="transparent")
        self.body.grid(row=1, column=0, sticky="nsew", padx=(18, 12), pady=4)
        foot = ctk.CTkFrame(main, fg_color=("gray90", "gray14"), corner_radius=0, height=58)
        foot.grid(row=2, column=0, sticky="ew")
        foot.grid_propagate(False)
        self.dirty_lbl = ctk.CTkLabel(foot, text="", font=self.f_small)
        self.dirty_lbl.pack(side="left", padx=22)
        self.btn_save = ctk.CTkButton(foot, text="Kaydet ve kapat", width=130, command=lambda: self.commit(True))
        self.btn_save.pack(side="right", padx=(6, 18), pady=10)
        self.btn_apply = ctk.CTkButton(foot, text="Uygula", width=90, fg_color=("gray70", "gray30"), hover_color=("gray60", "gray38"),
                                       text_color=("gray10", "gray95"), command=lambda: self.commit(False))
        self.btn_apply.pack(side="right", padx=6, pady=10)
        ctk.CTkButton(foot, text="Geri al", width=80, fg_color="transparent", border_width=1, text_color=("gray10", "gray90"),
                      command=self.undo).pack(side="right", padx=6, pady=10)
        self.btn_reset = ctk.CTkButton(foot, text="Bu sayfayı varsayılana döndür", width=190, fg_color="transparent", border_width=1,
                                       text_color=("gray30", "gray70"), command=self.reset_page)
        self.btn_reset.pack(side="right", padx=6, pady=10)
        self._update_dirty()

    # ------------------------------------------------------------ sayfalar
    def _clear_body(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.ctrl, self.errlbl, self.lablbl, self.live, self.on_change = {}, {}, {}, {}, []
        self.cur_specs = []
        try:
            self.body._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def show_page(self, pid):
        if self.searching:
            self.search_var.set("")
            self.searching = False
        self.page_id = pid
        _, icon, title, sub, specs = PAGE_BY_ID[pid]
        self.h_title.configure(text=f"{icon}  {title}")
        self.h_sub.configure(text=sub)
        for k, b in self.nav.items():
            b.configure(fg_color=NAV_ON if k == pid else "transparent")
        self._clear_body()
        for sp in specs:
            self._build_spec(self.body, sp)
        self._refresh_all()

    def _on_search(self):
        q = tl(self.search_var.get()).strip()
        if not q:
            if self.searching:
                self.searching = False
                self.show_page(self.page_id or "general")
            return
        self.searching = True
        self._clear_body()
        for b in self.nav.values():
            b.configure(fg_color="transparent")
        self.h_title.configure(text="🔎  Arama")
        hits = []
        for pid, icon, title, sub, specs in PAGES:
            for sp in specs:
                if sp["kind"] == "custom":
                    continue
                hay = tl(" ".join([sp["label"], sp["help"], sp.get("kw", ""), title]))
                if all(tok in hay for tok in q.split()):
                    hits.append((title, sp))
        self.h_sub.configure(text=f"{len(hits)} sonuç" if hits else "Sonuç yok")
        if not hits:
            ctk.CTkLabel(self.body, text="Aradığını bulamadım. Başka bir kelime dene (örn. anahtar, kısayol, telefon).", text_color=GRAY).pack(pady=40)
        for title, sp in hits:
            self._build_spec(self.body, sp, tag=title)
        self._refresh_all()

    def goto_error(self):
        for pid, icon, title, sub, specs in PAGES:
            if any(sp["key"] in self.errors for sp in specs if sp["key"]):
                self.show_page(pid)
                return

    # ------------------------------------------------------------ satır kurucu
    def _build_spec(self, parent, sp, tag=None):
        if sp["kind"] == "custom":
            frame = getattr(self, "blk_" + sp["block"])(parent)
            self.cur_specs.append(sp)
            sp["_frame"] = frame
            return
        danger = sp.get("danger")
        if sp.get("sec") and not tag:
            ctk.CTkLabel(parent, text=sp["sec"], font=ctk.CTkFont(size=13, weight="bold"), text_color=ACCENT).pack(anchor="w", padx=8, pady=(14, 2))
        card = ctk.CTkFrame(parent, corner_radius=14, fg_color=CARD, border_width=1 if danger else 0, border_color=RED if danger else CARD)
        card.pack(fill="x", padx=2, pady=5)
        card.grid_columnconfigure(0, weight=1)
        left = ctk.CTkFrame(card, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=(12, 8))
        if tag:
            ctk.CTkLabel(left, text=tag.upper(), font=ctk.CTkFont(size=10, weight="bold"), text_color=GRAY, anchor="w").pack(anchor="w")
        title_row = ctk.CTkFrame(left, fg_color="transparent")
        title_row.pack(anchor="w", fill="x")
        lab = ctk.CTkLabel(title_row, text=sp["label"], font=self.f_label, anchor="w", justify="left", wraplength=460)
        lab.pack(side="left", anchor="w")
        if danger:
            ctk.CTkLabel(title_row, text="  ⚠ dikkat", font=self.f_small, text_color=RED).pack(side="left")
        if sp["help"]:
            ctk.CTkLabel(left, text=sp["help"], font=self.f_small, text_color=GRAY, anchor="w", justify="left", wraplength=470).pack(anchor="w", pady=(2, 0))
        right = ctk.CTkFrame(card, fg_color="transparent")
        right.grid(row=0, column=1, sticky="e", padx=(8, 16), pady=(12, 8))
        err = ctk.CTkLabel(card, text="", font=self.f_small, text_color=RED, anchor="w", justify="left", wraplength=620)
        err.grid(row=1, column=0, columnspan=2, sticky="w", padx=16, pady=(0, 8))
        err.grid_remove()
        key = sp["key"]
        self.errlbl[key], self.lablbl[key] = err, lab
        self.ctrl[key] = []
        getattr(self, "_ctl_" + sp["kind"])(right, left, sp)
        if sp.get("test") == "groq":
            self._add_test_button(right, left, sp, "Anahtarı sına", self._test_groq)
        elif sp.get("test") == "speak":
            self._add_test_button(right, left, sp, "Sesi dene", self._test_speak)
        if sp.get("link"):
            b = ctk.CTkButton(right, text=sp["link"][0], width=100, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                              command=lambda u=sp["link"][1]: webbrowser.open(u))
            b.pack(side="right", padx=(8, 0))
        self.cur_specs.append(sp)
        if key in self.errors:
            err.configure(text=self.errors[key])
            err.grid()

    def _add_test_button(self, right, left, sp, text, fn):
        res = ctk.CTkLabel(left, text="", font=self.f_small, anchor="w", justify="left", wraplength=470)
        res.pack(anchor="w", pady=(4, 0))
        b = ctk.CTkButton(right, text=text, width=110, command=lambda: fn(res, b))
        b.pack(side="right", padx=(8, 0))
        self.ctrl[sp["key"]].append(b)

    # --- kontroller
    def _ctl_switch(self, right, left, sp):
        key = sp["key"]
        var = ctk.BooleanVar(value=bool(self.d.get(key)))
        sw = ctk.CTkSwitch(right, text="", variable=var, width=48, command=lambda: self.set(key, bool(var.get())))
        sw.pack(side="right")
        self.ctrl[key].append(sw)

    def _ctl_entry(self, right, left, sp):
        key = sp["key"]
        var = ctk.StringVar(value=str(self.d.get(key) or ""))
        e = ctk.CTkEntry(right, textvariable=var, width=sp.get("width", 240), placeholder_text=sp.get("placeholder", ""))
        e.pack(side="right")
        var.trace_add("write", lambda *a: self.set(key, var.get()))
        self.ctrl[key].append(e)

    def _ctl_int(self, right, left, sp):
        key = sp["key"]
        var = ctk.StringVar(value=str(self.d.get(key) if self.d.get(key) is not None else ""))
        e = ctk.CTkEntry(right, textvariable=var, width=sp.get("width", 80), justify="center")
        e.pack(side="right")
        var.trace_add("write", lambda *a: self.set(key, var.get().strip()))
        self.ctrl[key].append(e)

    def _ctl_secret(self, right, left, sp):
        key = sp["key"]
        var = ctk.StringVar(value=str(self.d.get(key) or ""))
        e = ctk.CTkEntry(right, textvariable=var, width=250, show="•", placeholder_text="gsk_...")
        e.pack(side="right")
        var.trace_add("write", lambda *a: self.set(key, var.get().strip()))
        shown = [False]

        def toggle():
            shown[0] = not shown[0]
            e.configure(show="" if shown[0] else "•")
            tb.configure(text="Gizle" if shown[0] else "Göster")

        def paste():
            try:
                var.set(self.clipboard_get().strip())
            except Exception:
                pass

        pb = ctk.CTkButton(right, text="Yapıştır", width=74, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=paste)
        pb.pack(side="right", padx=(0, 6))
        tb = ctk.CTkButton(right, text="Göster", width=64, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=toggle)
        tb.pack(side="right", padx=(0, 6))
        self.ctrl[key] += [e, pb, tb]

    def _ctl_combo(self, right, left, sp):
        key = sp["key"]
        var = ctk.StringVar(value=str(self.d.get(key) or ""))
        cb = ctk.CTkComboBox(right, values=sp.get("options", []), variable=var, width=260, command=lambda v: self.set(key, v))
        cb.pack(side="right")
        var.trace_add("write", lambda *a: self.set(key, var.get().strip()))
        self.ctrl[key].append(cb)

    def _ctl_choice(self, right, left, sp):
        key = sp["key"]
        choices = sp["choices"]
        to_val = {lbl: val for lbl, val in choices}
        to_lbl = {val: lbl for lbl, val in choices}
        sb = ctk.CTkSegmentedButton(right, values=[c[0] for c in choices], command=lambda lbl: self.set(key, to_val[lbl]))
        sb.set(to_lbl.get(self.d.get(key), choices[0][0]))
        sb.pack(side="right")
        self.ctrl[key].append(sb)

    def _ctl_slider(self, right, left, sp):
        key = sp["key"]
        n = int((sp["max"] - sp["min"]) / sp["step"])
        val = ctk.CTkLabel(right, text=str(self.d.get(key)), width=46, anchor="e")
        sl = ctk.CTkSlider(right, from_=sp["min"], to=sp["max"], number_of_steps=n, width=200,
                           command=lambda v: (val.configure(text=str(int(round(v)))), self.set(key, int(round(v)))))
        try:
            sl.set(float(self.d.get(key) or sp["min"]))
        except Exception:
            sl.set(sp["min"])
        val.pack(side="right")
        sl.pack(side="right", padx=(0, 8))
        self.ctrl[key] += [sl]
        self.live["slider_" + key] = val

    def _ctl_hotkey(self, right, left, sp):
        key = sp["key"]
        var = ctk.StringVar(value=str(self.d.get(key) or ""))
        e = ctk.CTkEntry(right, textvariable=var, width=170, justify="center")
        e.pack(side="right")
        var.trace_add("write", lambda *a: self.set(key, var.get().strip().lower()))

        def capture():
            b.configure(text="Tuşlara bas...", state="disabled")
            self.ctx.keyboard.unhook_all_hotkeys()

            def run():
                try:
                    hk = self.ctx.keyboard.read_hotkey(suppress=False)
                except Exception:
                    hk = ""
                self.q.put(lambda: done(hk))

            def done(hk):
                self.app.bind_hotkey()
                b.configure(text="Yakala", state="normal")
                if hk and hk != "esc":
                    var.set(hk)

            threading.Thread(target=run, daemon=True).start()

        b = ctk.CTkButton(right, text="Yakala", width=74, command=capture)
        b.pack(side="right", padx=(0, 6))
        self.ctrl[key] += [e, b]

    def _ctl_mic(self, right, left, sp):
        key = sp["key"]
        var = ctk.StringVar(value=str(self.d.get(key) or "Varsayılan"))
        om = ctk.CTkOptionMenu(right, values=self.ctx.mic_list(), variable=var, width=270, dynamic_resizing=False, command=lambda v: self.set(key, v))
        om.pack(side="right")

        def refresh():
            om.configure(values=self.ctx.mic_list())

        rb = ctk.CTkButton(right, text="Yenile", width=64, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=refresh)
        rb.pack(side="right", padx=(0, 6))
        self.ctrl[key] += [om, rb]

    # ------------------------------------------------------------ özel bloklar
    def _card(self, parent, color=CARD, border=None):
        c = ctk.CTkFrame(parent, corner_radius=10, fg_color=color, border_width=1 if border else 0, border_color=border or color)
        c.pack(fill="x", padx=2, pady=5)
        return c

    def blk_hep_warning(self, parent):
        holder = ctk.CTkFrame(parent, fg_color="transparent")
        holder.pack(fill="x")
        card = ctk.CTkFrame(holder, corner_radius=10, fg_color=("#fdf3dc", "#3a2f14"), border_width=1, border_color=AMBER)
        ctk.CTkLabel(card, text="⚠  Gizlilik: 'Hep dinle' modunda ortamdaki konuşmalar, uyandırma kelimesine bakılmadan önce tanıma için Groq'a gönderilir. "
                                "Evde ya da başkalarının olduğu yerde 'Kısayolla' modunu öneririm.", font=self.f_small, wraplength=700,
                     justify="left", anchor="w").pack(padx=14, pady=10, anchor="w")

        def upd():
            if HEP(self.d):
                card.pack(fill="x", padx=2, pady=5)
            else:
                card.pack_forget()
        self.on_change.append(upd)
        upd()
        return holder

    def blk_mic_meter(self, parent):
        c = self._card(parent)
        ctk.CTkLabel(c, text="Mikrofon testi", font=self.f_label).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(c, text="Düğmeye bas ve konuş: çubuk konuşurken yükselmeli. Eşiği çubuğun sessizken kaldığı seviyenin biraz üstüne ayarla.",
                     font=self.f_small, text_color=GRAY, wraplength=700, justify="left", anchor="w").pack(anchor="w", padx=16)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 12))
        bar = ctk.CTkProgressBar(row, width=420, height=14)
        bar.set(0)
        bar.pack(side="left")
        lvl = ctk.CTkLabel(row, text="—", width=80, anchor="w", font=self.f_small)
        lvl.pack(side="left", padx=10)
        btn = ctk.CTkButton(row, text="Mikrofonu dene (5 sn)", width=160, command=lambda: self._test_mic(bar, lvl, btn))
        btn.pack(side="right")
        self.live["meter"] = (bar, lvl, btn)
        return c

    def blk_phone_status(self, parent):
        c = self._card(parent)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=12)
        dot = ctk.CTkLabel(row, text="●", font=ctk.CTkFont(size=22), width=26)
        dot.pack(side="left")
        txt = ctk.CTkLabel(row, text="", font=self.f_label, anchor="w")
        txt.pack(side="left", padx=6)
        sub = ctk.CTkLabel(row, text="", font=self.f_small, text_color=GRAY, anchor="w")
        sub.pack(side="left", padx=6)
        self.live["phone"] = (dot, txt, sub)
        self._tick_phone()
        return c

    def blk_phone_code(self, parent):
        c = self._card(parent)
        ctk.CTkLabel(c, text="Eşleştirme kodu", font=self.f_label).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(c, text="Telefonda Karrivan'da ⚙ Ayarlar > BİLGİSAYAR > Bilgisayarım bölümüne bu kodu gir. Kodu bilen, izinli komutları çalıştırabilir: parola gibi sakla.",
                     font=self.f_small, text_color=GRAY, wraplength=700, justify="left", anchor="w").pack(anchor="w", padx=16)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 12))
        code_lbl = ctk.CTkLabel(row, text="", font=self.f_mono, anchor="w", width=470)
        code_lbl.pack(side="left")
        shown = [False]

        def render():
            code = self.ctx.remote.pretty(self.d["remote_code"])
            code_lbl.configure(text=code if shown[0] else "•••••-•••••-•••••-•••••-•••••")
            tog.configure(text="Gizle" if shown[0] else "Göster")

        def toggle():
            shown[0] = not shown[0]
            render()

        def copy():
            self.clipboard_clear()
            self.clipboard_append(self.ctx.remote.pretty(self.d["remote_code"]))
            copy_b.configure(text="Kopyalandı ✓")
            self.after(1500, lambda: copy_b.winfo_exists() and copy_b.configure(text="Kopyala"))

        def new():
            if messagebox.askyesno("Karrivan", "Yeni kod üretilsin mi? Telefondaki eski bağlantı çalışmaz olur ve yeni kodu telefona girmen gerekir.", parent=self):
                self.set("remote_code", self.ctx.remote.new_code())
                shown[0] = True
                render()

        new_b = ctk.CTkButton(row, text="Yeni kod", width=84, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=new)
        new_b.pack(side="right", padx=(6, 0))
        copy_b = ctk.CTkButton(row, text="Kopyala", width=90, command=copy)
        copy_b.pack(side="right", padx=(6, 0))
        tog = ctk.CTkButton(row, text="Göster", width=74, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=toggle)
        tog.pack(side="right", padx=(6, 0))
        self.ctrl.setdefault("remote_code", []).extend([tog, copy_b, new_b])
        self.lablbl["remote_code"] = code_lbl
        self.errlbl.setdefault("remote_code", ctk.CTkLabel(c, text=""))
        render()
        return c

    def blk_phone_tools(self, parent):
        c = self._card(parent)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=12)
        res = ctk.CTkLabel(c, text="", font=self.f_small, anchor="w", justify="left", wraplength=700)
        b1 = ctk.CTkButton(row, text="Aktarım sunucusunu sına", width=180, command=lambda: self._test_relay(res, b1))
        b1.pack(side="left")
        ctk.CTkButton(row, text="Komut günlüğünü aç", width=160, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                      command=lambda: self._open_path(os.path.join(self.ctx.DATA_DIR, "remote.log"), "Henüz telefondan komut gelmedi.")).pack(side="left", padx=8)
        ctk.CTkButton(row, text="Nasıl bağlanırım?", width=140, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"),
                      command=lambda: messagebox.showinfo("Telefonu bağla", "1) Bu sayfada 'Telefondan yönetime izin ver' anahtarını aç ve Uygula'ya bas.\n"
                                                                             "2) Kodu 'Göster' ile görüp telefonda ⚙ Ayarlar > BİLGİSAYAR > Bilgisayarım bölümüne gir.\n"
                                                                             "3) 'Bağla ve dene' de. Burada durum 'Bağlı' olmalı.", parent=self)).pack(side="left")
        res.pack(anchor="w", padx=16, pady=(0, 10))
        return c

    def blk_offhand_info(self, parent):
        c = self._card(parent, color=("#e8f1fb", "#16222f"), border=("#9cc2ee", "#2f5b8a"))
        ctk.CTkLabel(c, text="Offhand nedir?", font=self.f_label, anchor="w").pack(anchor="w", padx=16, pady=(12, 2))
        ctk.CTkLabel(c, text="Fareyi ve klavyeyi senin yerine kullanır: \"offhand: Chrome'da hava durumuna bak\". Windows'taki düğme ve kutuların adlarını okuyup yapay zekâyla adım adım ilerler.\n\n"
                             "Güvenlik: şifre ve kart alanlarına yazmaz, terminal/PowerShell kullanmaz. Gönder/sil/öde gibi adımlarda sorar (telefondan başlayan görevlerde bu adımlarda durur).\n"
                             "Durdurmak için: fareyi sol üst köşeye götür, Ctrl+Alt+X'e bas ya da 'offhand durdur' de.",
                     font=self.f_small, wraplength=720, justify="left", anchor="w").pack(anchor="w", padx=16, pady=(0, 12))
        return c

    def blk_apps_editor(self, parent):
        c = self._card(parent)
        ctk.CTkLabel(c, text="Programlarım", font=self.f_label).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(c, text="'chrome aç' gibi sesli komutlar ve telefondan program açma/kapatma yalnızca bu listedeki programlarla çalışır. Ad: söyleyeceğin isim, Komut: program adı ya da tam yol.",
                     font=self.f_small, text_color=GRAY, wraplength=700, justify="left", anchor="w").pack(anchor="w", padx=16)
        box = ctk.CTkFrame(c, fg_color="transparent")
        box.pack(fill="x", padx=12, pady=6)
        err = ctk.CTkLabel(c, text=self.errors.get("apps", ""), font=self.f_small, text_color=RED, anchor="w", justify="left", wraplength=700)
        err.pack(anchor="w", padx=16)
        self.errlbl["apps"] = err

        def sync():
            self.set("apps", {n.strip().lower(): t.strip() for n, t in self.apps_pairs if n.strip() and t.strip()})

        def draw():
            for w in box.winfo_children():
                w.destroy()
            for i, pair in enumerate(self.apps_pairs):
                r = ctk.CTkFrame(box, fg_color="transparent")
                r.pack(fill="x", pady=2)
                nv, tv = ctk.StringVar(value=pair[0]), ctk.StringVar(value=pair[1])
                ctk.CTkEntry(r, textvariable=nv, width=190, placeholder_text="Ad (ör. chrome)").pack(side="left", padx=(4, 6))
                ctk.CTkEntry(r, textvariable=tv, width=330, placeholder_text="Komut ya da tam yol").pack(side="left", padx=(0, 6))
                nv.trace_add("write", lambda *a, p=pair, v=nv: (p.__setitem__(0, v.get()), sync()))
                tv.trace_add("write", lambda *a, p=pair, v=tv: (p.__setitem__(1, v.get()), sync()))

                def pick(v=tv):
                    f = filedialog.askopenfilename(parent=self, title="Program seç", filetypes=[("Programlar", "*.exe *.lnk"), ("Tümü", "*.*")])
                    if f:
                        v.set(f)

                def rm(p=pair):
                    self.apps_pairs.remove(p)
                    sync()
                    draw()
                ctk.CTkButton(r, text="Seç…", width=60, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=pick).pack(side="left", padx=(0, 4))
                ctk.CTkButton(r, text="✕", width=34, fg_color=("#e7b9b6", "#6b2b29"), hover_color=RED, text_color=("gray10", "gray95"), command=rm).pack(side="left")

        def add():
            self.apps_pairs.append(["", ""])
            draw()

        def default():
            self.apps_pairs[:] = [[n, t] for n, t in self.ctx.DEFAULTS["apps"].items()]
            sync()
            draw()
        draw()
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(2, 12))
        ctk.CTkButton(row, text="+ Program ekle", width=130, command=add).pack(side="left")
        ctk.CTkButton(row, text="Varsayılan listeye dön", width=170, fg_color="transparent", border_width=1, text_color=("gray20", "gray85"), command=default).pack(side="left", padx=8)
        return c

    def blk_memory_editor(self, parent):
        c = self._card(parent)
        ctk.CTkLabel(c, text="Karrivan'ın hatırladıkları", font=self.f_label).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(c, text="'hatırla: ...' dediklerin burada görünür. Yapay zekâ bunları cevaplarken kullanır. İstediğini silebilirsin.",
                     font=self.f_small, text_color=GRAY, wraplength=700, justify="left", anchor="w").pack(anchor="w", padx=16)
        box = ctk.CTkFrame(c, fg_color="transparent")
        box.pack(fill="x", padx=12, pady=6)

        def draw():
            for w in box.winfo_children():
                w.destroy()
            mem = self.d["memory"]
            if not mem:
                ctk.CTkLabel(box, text="Henüz bir şey hatırlamıyorum.", font=self.f_small, text_color=GRAY).pack(anchor="w", padx=6, pady=4)
            for i, fact in enumerate(mem):
                r = ctk.CTkFrame(box, fg_color=("gray86", "gray21"), corner_radius=8)
                r.pack(fill="x", pady=2, padx=4)
                ctk.CTkLabel(r, text=fact, anchor="w", justify="left", wraplength=620).pack(side="left", padx=10, pady=6)
                ctk.CTkButton(r, text="✕", width=30, height=26, fg_color="transparent", text_color=RED, hover_color=("gray78", "gray28"),
                              command=lambda i=i: remove(i)).pack(side="right", padx=6)

        def remove(i):
            m = list(self.d["memory"])
            del m[i]
            self.set("memory", m)
            draw()

        def add():
            t = ent.get().strip()
            if t:
                self.set("memory", list(self.d["memory"]) + [t])
                ent.delete(0, "end")
                draw()
        draw()
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(2, 12))
        ent = ctk.CTkEntry(row, width=420, placeholder_text="Yeni bilgi ekle (örn. Kedimin adı Pamuk)")
        ent.pack(side="left")
        ent.bind("<Return>", lambda e: add())
        ctk.CTkButton(row, text="Ekle", width=70, command=add).pack(side="left", padx=6)
        ctk.CTkButton(row, text="Hepsini sil", width=100, fg_color="transparent", border_width=1, text_color=RED,
                      command=lambda: messagebox.askyesno("Karrivan", "Tüm hafıza silinsin mi?", parent=self) and (self.set("memory", []), draw())).pack(side="right")
        return c

    def blk_security_actions(self, parent):
        c = self._card(parent)
        ctk.CTkLabel(c, text="Yedek, kayıtlar ve temizlik", font=self.f_label).pack(anchor="w", padx=16, pady=(12, 0))
        ctk.CTkLabel(c, text="Yedek dosyası yalnızca tercihleri içerir; Groq anahtarı, telefon kodu ve uzaktan yönetim izinleri yedeğe girmez ve geri yüklenmez.",
                     font=self.f_small, text_color=GRAY, wraplength=700, justify="left", anchor="w").pack(anchor="w", padx=16)
        outline = dict(fg_color="transparent", border_width=1, text_color=("gray20", "gray85"))
        r1 = ctk.CTkFrame(c, fg_color="transparent")
        r1.pack(fill="x", padx=16, pady=(8, 4))
        ctk.CTkButton(r1, text="Tercihleri yedekle…", width=160, command=self.backup).pack(side="left")
        ctk.CTkButton(r1, text="Yedekten geri yükle…", width=170, command=self.restore, **outline).pack(side="left", padx=8)
        r2 = ctk.CTkFrame(c, fg_color="transparent")
        r2.pack(fill="x", padx=16, pady=(4, 12))
        ctk.CTkButton(r2, text="Veri klasörünü aç", width=140, command=lambda: self._open_path(self.ctx.DATA_DIR, ""), **outline).pack(side="left")
        ctk.CTkButton(r2, text="Çökme kaydını aç", width=140, command=lambda: self._open_path(self.ctx.CRASH_PATH, "Çökme kaydı yok, her şey yolunda."), **outline).pack(side="left", padx=8)
        ctk.CTkButton(r2, text="Sohbet geçmişini sil", width=150, fg_color="transparent", border_width=1, text_color=RED, command=self.clear_history).pack(side="left")
        return c

    def blk_about(self, parent):
        c = self._card(parent)
        ctk.CTkLabel(c, text=f"Karrivan Personal Assistant  ·  Windows sürümü {self.ctx.VERSION}", font=self.f_label).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(c, text=f"Veri klasörü: {self.ctx.DATA_DIR}\nGitHub: {self.ctx.REPO or '(bilinmiyor)'}", font=self.f_small, text_color=GRAY, justify="left", anchor="w").pack(anchor="w", padx=16)
        outline = dict(fg_color="transparent", border_width=1, text_color=("gray20", "gray85"))
        r = ctk.CTkFrame(c, fg_color="transparent")
        r.pack(fill="x", padx=16, pady=(10, 4))
        ctk.CTkButton(r, text="Kendini test et", width=130, command=self.app.self_test).pack(side="left")
        ctk.CTkButton(r, text="Güncellemeleri aç", width=140, command=lambda: self.ctx.REPO and webbrowser.open(f"https://github.com/{self.ctx.REPO}/releases"), **outline).pack(side="left", padx=8)
        r2 = ctk.CTkFrame(c, fg_color="transparent")
        r2.pack(fill="x", padx=16, pady=(4, 14))
        ctk.CTkButton(r2, text="Tüm ayarları varsayılana döndür", width=230, fg_color="transparent", border_width=1, text_color=RED, command=self.reset_all).pack(side="left")
        ctk.CTkLabel(c, text="Kısayollar: Ctrl+S kaydet · Ctrl+F ara · Esc kapat", font=self.f_small, text_color=GRAY).pack(anchor="w", padx=16, pady=(0, 12))
        return c

    # ------------------------------------------------------------ değer, doğrulama, kirli durum
    def set(self, key, value):
        self.d[key] = value
        self._validate_key(key)
        self._show_error(key)
        self._update_dirty()
        self._refresh_all()
        for fn in list(self.on_change):
            try:
                fn()
            except Exception:
                pass

    def _spec(self, key):
        for p in PAGES:
            for sp in p[4]:
                if sp["key"] == key:
                    return sp
        return None

    def _validate_key(self, key):
        sp = self._spec(key)
        err = ""
        v = self.d.get(key)
        if key == "hotkey":
            try:
                self.ctx.keyboard.parse_hotkey(str(v))
                if not str(v).strip():
                    err = "Kısayol boş olamaz."
            except Exception:
                err = "Geçersiz kısayol. Örnek: ctrl+alt+m (ya da 'Yakala' düğmesini kullan)."
        elif key == "remote_relay":
            if str(v).strip() and not self.ctx.remote.relay_ok(str(v).strip()):
                err = "Adres https:// ile başlamalı (yalnızca yerel ağ adresleri http olabilir)."
        elif key == "groq_key":
            if str(v).strip() and not str(v).strip().startswith("gsk_"):
                err = "Groq anahtarları genelde gsk_ ile başlar. Yine de kaydedebilirsin."
                self.errors.pop(key, None)
                self.soft = getattr(self, "soft", {})
                self.soft[key] = err
                return
        elif sp and sp["kind"] == "int":
            try:
                n = int(str(v))
                if not (sp["min"] <= n <= sp["max"]):
                    raise ValueError
            except ValueError:
                err = f"{sp['min']} ile {sp['max']} arasında bir sayı gir."
        elif key == "apps":
            names, seen = [p[0].strip().lower() for p in self.apps_pairs if p[0].strip() or p[1].strip()], set()
            for n, t in self.apps_pairs:
                if not n.strip() and t.strip():
                    err = "Bir programın adı boş."
                elif n.strip() and not t.strip():
                    err = f"'{n.strip()}' için komut ya da yol yaz."
                elif BAD_TARGET & set(t) or len(t) > 260:
                    err = f"'{n.strip()}' komutunda izin verilmeyen karakter var (& | < > ^ % \") ya da çok uzun."
                if err:
                    break
            if not err:
                for n in names:
                    if n in seen:
                        err = f"'{n}' adı iki kez var."
                        break
                    seen.add(n)
        if err:
            self.errors[key] = err
        else:
            self.errors.pop(key, None)
        if hasattr(self, "soft") and key != "groq_key":
            self.soft.pop(key, None)

    def _show_error(self, key):
        lbl = self.errlbl.get(key)
        if lbl is None or not lbl.winfo_exists():
            return
        msg = self.errors.get(key) or getattr(self, "soft", {}).get(key, "")
        lbl.configure(text=msg, text_color=RED if key in self.errors else AMBER)
        if msg and hasattr(lbl, "grid") and lbl.winfo_manager() == "grid":
            lbl.grid()
        elif not msg and lbl.winfo_manager() == "grid":
            lbl.grid_remove()

    def _refresh_all(self):
        for sp in self.cur_specs:
            req = sp.get("requires")
            ok = True if req is None else bool(req(self.d))
            key = sp["key"]
            if key:
                for w in self.ctrl.get(key, []):
                    try:
                        w.configure(state="normal" if ok else "disabled")
                    except Exception:
                        pass
                lb = self.lablbl.get(key)
                if lb is not None and lb.winfo_exists() and key != "remote_code":
                    changed = str(self.d.get(key)) != str(self.orig.get(key))
                    lb.configure(text=sp["label"] + ("   ● değişti" if changed else ""), text_color=("gray10", "gray92") if ok else ("gray55", "gray45"))
            elif sp.get("block") == "phone_code":
                for w in self.ctrl.get("remote_code", []):
                    try:
                        w.configure(state="normal" if ok else "disabled")
                    except Exception:
                        pass
            elif sp.get("block") == "phone_tools":
                fr = sp.get("_frame")
                if fr is not None:
                    for ch in fr.winfo_children():
                        for b in ch.winfo_children():
                            try:
                                b.configure(state="normal" if ok else "disabled")
                            except Exception:
                                pass
        # sayfa/menü uyarı işareti
        bad_pages = set()
        for pid, icon, title, sub, specs in PAGES:
            if any(sp["key"] in self.errors for sp in specs if sp["key"]):
                bad_pages.add(pid)
        for pid, b in self.nav.items():
            icon, title = PAGE_BY_ID[pid][1], PAGE_BY_ID[pid][2]
            b.configure(text=f"{icon}   {title}" + ("   ⚠" if pid in bad_pages else ""))

    def _update_dirty(self):
        dirty = self.d != self.orig
        if dirty:
            self.dirty_lbl.configure(text="● Kaydedilmemiş değişiklik var", text_color=AMBER)
        else:
            self.dirty_lbl.configure(text="✓ Tüm değişiklikler kaydedildi", text_color=GRAY)
        self.btn_apply.configure(state="normal" if dirty else "disabled")
        self.btn_save.configure(text="Kaydet ve kapat" if dirty else "Kapat")
        self.title("Karrivan ayarları" + (" *" if dirty else ""))

    # ------------------------------------------------------------ kaydet / iptal
    def _validate_all(self):
        for k in self.keys:
            self._validate_key(k)
        return dict(self.errors)

    def commit(self, close):
        if self.d == self.orig:
            if close:
                self.destroy()
            return True
        if self._validate_all():
            self.goto_error()
            self.dirty_lbl.configure(text="⚠ Önce kırmızı ile işaretli hataları düzelt", text_color=RED)
            return False
        new = copy.deepcopy(self.d)
        for k in ("agent_max_steps", "agent_timeout", "prayer_lead"):
            new[k] = int(str(new[k]))
        new["remote_relay"] = str(new.get("remote_relay") or "").strip().rstrip("/") or self.ctx.DEFAULTS["remote_relay"]
        for k in ("groq_key", "city", "country", "model", "backup_model", "stt_model", "language", "translate_to", "wake_word", "agent_vision_model"):
            new[k] = str(new.get(k) or "").strip()
        o = self.orig
        if o.get("ssl_verify", True) and not new.get("ssl_verify", True):
            if not messagebox.askyesno("Karrivan", "SSL doğrulamasını kapatmak, ağdaki biri Groq anahtarını ve verilerini okuyabilir demektir.\n"
                                              "Yalnızca güvendiğin okul/iş ağında ve başka çare yoksa kapat.\n\nYine de kapatılsın mı?", parent=self):
                self.d["ssl_verify"] = True
                self.show_page(self.page_id or "security")
                self._update_dirty()
                return False
        if not o.get("remote_allow_power") and new.get("remote_allow_power"):
            if not messagebox.askyesno("Karrivan", "Telefondan bilgisayarı kapatma, yeniden başlatma ve uyutma açılsın mı?\n"
                                              "Telefon eşleştirme kodunu bilen herkes bunu yapabilir.", parent=self):
                self.d["remote_allow_power"] = False
                self.show_page(self.page_id or "phone")
                self._update_dirty()
                return False
        if not o.get("remote_allow_agent") and new.get("remote_allow_agent"):
            if not messagebox.askyesno("Karrivan", "Telefondan Offhand'a görev verilebilsin mi?\nOffhand bu bilgisayarın ekranını, faresini ve klavyesini kullanır.", parent=self):
                self.d["remote_allow_agent"] = False
                self.show_page(self.page_id or "offhand")
                self._update_dirty()
                return False
        accent_changed = o.get("accent") != new.get("accent")
        for k, v in new.items():
            self.app.cfg[k] = v
        self.ctx.save_cfg(self.app.cfg)
        self.app.apply_settings()
        self.orig = copy.deepcopy(new)
        self.d = copy.deepcopy(new)
        self._update_dirty()
        self.dirty_lbl.configure(text="✓ Kaydedildi", text_color=GREEN)
        self.toast("✓  Ayarlar uygulandı")
        if accent_changed:
            messagebox.showinfo("Karrivan", "Vurgu rengi programı yeniden başlatınca tam uygulanır.", parent=self)
        if close:
            self.destroy()
        return True

    def try_close(self):
        if self.d != self.orig:
            r = messagebox.askyesnocancel("Karrivan", "Kaydedilmemiş değişiklikler var. Kaydedilsin mi?", parent=self)
            if r is None:
                return
            if r and not self.commit(False):
                return
        self.meter_running = False
        self.destroy()

    def undo(self):
        if self.d == self.orig:
            return
        self.d = copy.deepcopy(self.orig)
        self.errors.clear()
        self.apps_pairs = [[n, t] for n, t in self.d["apps"].items()]
        self._update_dirty()
        self.show_page(self.page_id or "home")
        self.toast("↩  Değişiklikler geri alındı")

    def toast(self, msg):
        t = ctk.CTkLabel(self, text=f"   {msg}   ", height=40, corner_radius=12, fg_color=ACCENT, text_color="white")
        t.place(relx=1.0, rely=1.0, x=-20, y=-72, anchor="se")
        self.after(2200, t.destroy)

    def blk_home(self, parent):
        root = ctk.CTkFrame(parent, fg_color="transparent")
        root.pack(fill="x")
        d = self.d
        checks = [("Groq anahtarı", d.get("groq_key"), "ai"), ("Şehir", d.get("city"), "features"), ("Telefon bağlantısı", d.get("remote_enabled"), "phone")]
        done = sum(1 for c in checks if c[1])
        hero = ctk.CTkFrame(root, corner_radius=16, fg_color=NAV_ON)
        hero.pack(fill="x", padx=2, pady=5)
        ctk.CTkLabel(hero, text="Karrivan hazır 🎉" if done == 3 else f"Kurulum: {done}/3 tamam", font=self.f_title).pack(anchor="w", padx=18, pady=(14, 4))
        bar = ctk.CTkProgressBar(hero, height=8, progress_color=ACCENT)
        bar.set(done / 3)
        bar.pack(fill="x", padx=18, pady=(0, 16))
        grid = ctk.CTkFrame(root, fg_color="transparent")
        grid.pack(fill="x")
        tiles = [("🧠 Yapay zekâ", d.get("groq_key"), "Anahtar ayarlı", "Anahtar gerekli", "ai"),
                 ("📱 Telefon", d.get("remote_enabled"), "Açık", "Kapalı", "phone"),
                 ("🤖 Offhand", d.get("agent_enabled"), "Açık", "Kapalı", "offhand")]
        for i, (name, on, yes, no, pid) in enumerate(tiles):
            grid.grid_columnconfigure(i, weight=1, uniform="t")
            t = ctk.CTkFrame(grid, corner_radius=16, fg_color=CARD)
            t.grid(row=0, column=i, sticky="nsew", padx=4, pady=5)
            ctk.CTkLabel(t, text=name, font=self.f_label).pack(anchor="w", padx=14, pady=(12, 0))
            ctk.CTkLabel(t, text="● " + (yes if on else no), text_color=GREEN if on else GRAY).pack(anchor="w", padx=14)
            ctk.CTkButton(t, text="Yönet →", height=30, command=lambda p=pid: self.show_page(p)).pack(fill="x", padx=14, pady=12)
        ctk.CTkLabel(root, text="Hızlı ayarlar", font=self.f_label, text_color=ACCENT).pack(anchor="w", padx=8, pady=(14, 2))
        quick = ctk.CTkFrame(root, corner_radius=16, fg_color=CARD)
        quick.pack(fill="x", padx=2, pady=5)
        for key, label in [("speak", "Cevapları sesli oku"), ("lan_transfer", "Wi-Fi ile dosya alımı"), ("autostart", "Windows ile başlat"), ("tray", "Kapatınca tepsiye küçül"), ("prayer_alerts", "Namaz vakti uyarıları")]:
            v = ctk.BooleanVar(value=bool(d.get(key)))
            ctk.CTkSwitch(quick, text=label, variable=v, command=lambda k=key, v=v: self.set(k, v.get())).pack(anchor="w", padx=18, pady=9)
        return root

    def reset_page(self):
        if self.searching or not self.page_id:
            return
        keys = [sp["key"] for sp in PAGE_BY_ID[self.page_id][4] if sp["key"] and sp["key"] not in SECRET_KEYS]
        if not keys:
            return
        if not messagebox.askyesno("Karrivan", f"'{PAGE_BY_ID[self.page_id][2]}' sayfasındaki ayarlar varsayılana dönsün mü?\n(Anahtarlar ve telefon kodu değişmez. Uygula'ya basana kadar kaydedilmez.)", parent=self):
            return
        for k in keys:
            self.d[k] = copy.deepcopy(self.ctx.DEFAULTS[k])
        self.apps_pairs = [[n, t] for n, t in self.d["apps"].items()]
        for k in keys:
            self._validate_key(k)
        self._update_dirty()
        self.show_page(self.page_id)

    def reset_all(self):
        if not messagebox.askyesno("Karrivan", "TÜM ayarlar varsayılana dönsün mü? (Groq anahtarı ve telefon kodu korunur. Uygula'ya basana kadar kaydedilmez.)", parent=self):
            return
        for k in self.keys:
            if k not in SECRET_KEYS:
                self.d[k] = copy.deepcopy(self.ctx.DEFAULTS[k])
        self.apps_pairs = [[n, t] for n, t in self.d["apps"].items()]
        self.errors.clear()
        self._update_dirty()
        self.show_page(self.page_id or "about")

    # ------------------------------------------------------------ yedek ve araçlar
    def backup(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".json", initialfile="mem-pc-yedek.json", filetypes=[("JSON", "*.json")])
        if p:
            self.ctx.save_json(p, {k: self.d[k] for k in self.ctx.RESTORE_ALLOWED if k in self.d})
            messagebox.showinfo("Karrivan", "Tercihler yedeklendi. Dosyada anahtar ya da telefon kodu yok.", parent=self)

    def restore(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("JSON", "*.json")])
        if not p:
            return
        data = self.ctx.sanitize_restore(self.ctx.load_json(p, None), self.ctx.DEFAULTS)
        if not data:
            messagebox.showwarning("Karrivan", "Bu dosyada geri yüklenebilir güvenli ayar bulunamadı.", parent=self)
            return
        for k, v in data.items():
            self.d[k] = v
        self.apps_pairs = [[n, t] for n, t in self.d["apps"].items()]
        self._update_dirty()
        messagebox.showinfo("Karrivan", f"{len(data)} tercih yüklendi. Kaydetmek için Uygula'ya bas. Anahtarlar, telefon kodu ve uzaktan yönetim izinleri yedekten alınmaz.", parent=self)
        self.show_page(self.page_id or "security")

    def clear_history(self):
        if messagebox.askyesno("Karrivan", "Sohbet geçmişi silinsin mi?", parent=self):
            self.app.clear_chat()
            messagebox.showinfo("Karrivan", "Sohbet geçmişi silindi.", parent=self)

    def _open_path(self, path, missing_msg):
        if os.path.exists(path):
            try:
                os.startfile(path)
            except Exception as e:
                messagebox.showwarning("Karrivan", f"Açılamadı: {e}", parent=self)
        elif missing_msg:
            messagebox.showinfo("Karrivan", missing_msg, parent=self)

    # ------------------------------------------------------------ testler (arka planda)
    def _test_groq(self, res, btn):
        key, model = str(self.d.get("groq_key") or "").strip(), str(self.d.get("model") or "").strip()
        if not key:
            res.configure(text="❌ Önce anahtarı gir.", text_color=RED)
            return
        res.configure(text="Sınanıyor...", text_color=GRAY)
        btn.configure(state="disabled")
        verify = bool(self.d.get("ssl_verify", True))

        def run():
            msg, col = "", GREEN
            try:
                r = self.ctx.requests.post(self.ctx.CHAT_URL, headers={"Authorization": "Bearer " + key},
                                           json={"model": model, "messages": [{"role": "user", "content": "Sadece tamam yaz."}], "max_tokens": 32},
                                           timeout=25, verify=verify)
                if r.status_code == 200:
                    msg = f"✅ Çalışıyor. '{model}' modeli cevap verdi."
                elif r.status_code == 401:
                    msg, col = "❌ Anahtar geçersiz. Anahtarı yeniden kopyala.", RED
                elif r.status_code == 404:
                    msg, col = f"❌ '{model}' modeli bulunamadı (Groq kapatmış olabilir). Ana modeli değiştir.", RED
                elif r.status_code == 429:
                    msg, col = "⚠️ Anahtar geçerli ama hız sınırına takıldın. Biraz sonra dene.", AMBER
                else:
                    msg, col = f"❌ Beklenmeyen cevap: HTTP {r.status_code}", RED
            except Exception as e:
                name = type(e).__name__
                if "SSL" in name or "SSL" in str(e):
                    msg, col = "❌ SSL hatası: ağın sertifikası tanınmıyor. Güvenlik sayfasındaki SSL açıklamasına bak.", RED
                elif "Connection" in name or "Timeout" in name:
                    msg, col = "❌ Groq'a ulaşılamadı. İnternet bağlantını kontrol et.", RED
                else:
                    msg, col = f"❌ Hata: {name}", RED
            self.q.put(lambda: self._done_test(res, btn, msg, col))

        threading.Thread(target=run, daemon=True).start()

    def _test_relay(self, res, btn):
        base = (str(self.d.get("remote_relay") or "").strip() or self.ctx.DEFAULTS["remote_relay"]).rstrip("/")
        if not self.ctx.remote.relay_ok(base):
            res.configure(text="❌ Adres geçersiz (https:// ile başlamalı).", text_color=RED)
            return
        res.configure(text="Sınanıyor...", text_color=GRAY)
        btn.configure(state="disabled")
        verify = bool(self.d.get("ssl_verify", True))

        def run():
            try:
                r = self.ctx.requests.get(base + "/v1/health", timeout=12, verify=verify)
                ok = r.status_code == 200
                msg, col = (f"✅ {base} erişilebilir.", GREEN) if ok else (f"⚠️ Sunucu cevap verdi ama HTTP {r.status_code}.", AMBER)
            except Exception as e:
                msg, col = f"❌ Ulaşılamadı ({type(e).__name__}). Ağın bu adresi engelliyor olabilir.", RED
            self.q.put(lambda: self._done_test(res, btn, msg, col))

        threading.Thread(target=run, daemon=True).start()

    def _test_speak(self, res, btn):
        res.configure(text="Okunuyor...", text_color=GRAY)
        rate = int(self.d.get("tts_rate") or 0)

        def run():
            try:
                self.ctx.speak("Merhaba, ben Karrivan. Sesim böyle duyuluyor.", rate)
                msg, col = "", GRAY
            except Exception as e:
                msg, col = f"❌ Ses okunamadı: {type(e).__name__}", RED
            self.q.put(lambda: res.winfo_exists() and res.configure(text=msg, text_color=col))

        threading.Thread(target=run, daemon=True).start()

    def _test_mic(self, bar, lvl, btn):
        if self.meter_running:
            return
        self.meter_running = True
        btn.configure(state="disabled", text="Dinliyorum...")
        dev = self.ctx.mic_index_of(self.d.get("mic_device"))

        def run():
            try:
                import numpy as np
                with self.ctx.sd.InputStream(samplerate=self.ctx.SR, channels=1, dtype="int16", device=dev, blocksize=1600) as st:
                    for _ in range(50):
                        if not self.meter_running:
                            break
                        data, _ = st.read(1600)
                        self.meter_level = float(np.abs(data).mean())
                err = ""
            except Exception as e:
                err = f"{type(e).__name__}: {e}"
            self.q.put(lambda: self._mic_done(bar, lvl, btn, err))

        threading.Thread(target=run, daemon=True).start()

    def _mic_done(self, bar, lvl, btn, err):
        self.meter_running = False
        if not btn.winfo_exists():
            return
        btn.configure(state="normal", text="Mikrofonu dene (5 sn)")
        lvl.configure(text="Hata!" if err else "Bitti", text_color=RED if err else GRAY)
        if err:
            messagebox.showwarning("Karrivan", f"Mikrofon açılamadı.\n{err}", parent=self)

    def _done_test(self, res, btn, msg, col):
        if res.winfo_exists():
            res.configure(text=msg, text_color=col)
        if btn.winfo_exists():
            btn.configure(state="normal")

    # ------------------------------------------------------------ canlı güncelleme
    def _pump(self):
        try:
            while True:
                self.q.get_nowait()()
        except queue.Empty:
            pass
        except Exception:
            pass
        if self.winfo_exists():
            m = self.live.get("meter")
            if m and self.meter_running and m[0].winfo_exists():
                thr = max(1, int(self.d.get("mic_threshold") or 500))
                m[0].set(min(1.0, self.meter_level / (thr * 4.0)))
                m[1].configure(text=f"{int(self.meter_level)} / eşik {thr}", text_color=GREEN if self.meter_level > thr else GRAY)
            self.after(80, self._pump)

    def _tick_phone(self):
        ph = self.live.get("phone")
        if not ph or not ph[0].winfo_exists():
            return
        st = self.app.remote.status
        if not self.d.get("remote_enabled"):
            col, txt, sub = "gray50", "Kapalı", "Telefondan komut kabul edilmiyor."
        elif "Bağlı" in st:
            col, txt, sub = GREEN, "Bağlı", "Telefondan komut bekleniyor."
        elif "Bağlanıyor" in st:
            col, txt, sub = AMBER, "Bağlanıyor...", ""
        elif st == "Kapalı":
            col, txt, sub = AMBER, "Henüz uygulanmadı", "Anahtarı açtıysan Uygula'ya bas."
        else:
            col, txt, sub = RED, "Bağlantı sorunu", st
        ph[0].configure(text_color=col)
        ph[1].configure(text=txt)
        ph[2].configure(text=sub)

    def _tick(self):
        if not self.winfo_exists():
            return
        cfg = self.app.cfg
        self.chip_ai.configure(text=("●  Groq: ayarlı" if cfg.get("groq_key") else "●  Groq: anahtar yok"), text_color=GREEN if cfg.get("groq_key") else RED)
        st = self.app.remote.status
        if not cfg.get("remote_enabled"):
            self.chip_phone.configure(text="●  Telefon: kapalı", text_color=GRAY)
        elif "Bağlı" in st:
            self.chip_phone.configure(text="●  Telefon: bağlı", text_color=GREEN)
        else:
            self.chip_phone.configure(text="●  Telefon: bağlanıyor", text_color=AMBER)
        if self.app.agent.running:
            self.chip_agent.configure(text="●  Offhand: çalışıyor", text_color=AMBER)
        else:
            self.chip_agent.configure(text="●  Offhand: " + ("hazır" if cfg.get("agent_enabled") else "kapalı"), text_color=GREEN if cfg.get("agent_enabled") else GRAY)
        self._tick_phone()
        self.after(1000, self._tick)
