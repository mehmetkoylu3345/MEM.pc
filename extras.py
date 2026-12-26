# -*- coding: utf-8 -*-
"""MEM-PC ek özellikleri: medya, hava durumu, günlük, harcama defteri, namaz vakitleri."""
import os
import json
import re
import webbrowser
from urllib.parse import quote
import csv
import time
import datetime
import threading

import requests
import keyboard


def tl(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def get_json(app, url, params=None):
    r = requests.get(url, params=params, timeout=15, verify=app.cfg.get("ssl_verify", True),
                     headers={"User-Agent": "MEM-PC/1.0"})
    r.raise_for_status()
    return r.json()


def data_dir(app):
    d = os.path.join(app.folder_path("Documents"), "Karrivan")
    os.makedirs(d, exist_ok=True)
    return d


def command(app, t, raw):
    """Ek komutları dener; cevap metni ya da None döner."""
    for fn in (morning_command, list_command, mail_command, media_command, weather_command, prayer_command, expense_command, diary_command):
        r = fn(app, t, raw)
        if r is not None:
            return r
    return None


def morning_command(app, t, raw):
    if t not in ("günaydın", "sabah özeti", "sabah özetim", "sabah özetimi ver"):
        return None
    now = datetime.datetime.now()
    out = [f"Günaydın. Bugün {now:%d.%m.%Y}, saat {now:%H:%M}."]
    city = (app.cfg.get("city") or "").strip()
    if not city:
        out.append("Hava ve namaz için Ayarlar'dan şehrini seç.")
    else:
        try:
            out.append(weather_text(app, city))
        except Exception:
            out.append("Hava durumu alınamadı.")
        try:
            nxt = next(((n, d) for n, d in prayer_times(app) if d > now), None)
            if nxt:
                out.append(f"Sıradaki vakit: {nxt[0]} {nxt[1]:%H:%M}.")
        except Exception:
            out.append("Namaz vakitleri alınamadı.")
    today = [r for r in app.cfg.get("reminders", [])
             if datetime.date.fromtimestamp(r["at"]) == now.date()]
    if today:
        out.append("Bugünkü hatırlatıcılar:")
        for r in sorted(today, key=lambda r: r["at"]):
            when = datetime.datetime.fromtimestamp(r["at"])
            out.append(f"• {when:%H:%M} {r.get('text', 'Hatırlatıcı')}")
    else:
        out.append("Bugün için hatırlatıcın yok.")
    return "\n".join(out)


def lists_path(app):
    return os.path.join(data_dir(app), "lists.json")


def lists_load(app):
    try:
        with open(lists_path(app), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def lists_save(app, data):
    with open(lists_path(app), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def list_command(app, t, raw):
    if t == "listeler":
        data = lists_load(app)
        return "\n".join(f"{k}: {', '.join(v)}" for k, v in data.items() if v) or "Listelerin boş."
    m = re.match(r"^(\S+) listes(?:ine (.+) ekle|inden (.+) sil)$", t)
    if not m:
        return None
    name, add, rem = m.groups()
    data = lists_load(app)
    items = data.setdefault(name, [])
    if add:
        if add not in items:
            items.append(add)
    elif rem in items:
        items.remove(rem)
    else:
        return f"{name} listesinde “{rem}” yok."
    lists_save(app, data)
    return f"{name} listesi güncellendi."


def mail_command(app, t, raw):
    m = re.match(r"^\s*e-?posta (?:yaz|tasla[ğg]ı)\s*[:,]?\s+(.+)$", raw.strip(), re.I)
    if not m:
        return None
    try:
        text = app.chat_call([
            {"role": "system", "content": "Kısa ve kibar bir Türkçe e-posta taslağı yaz. İlk satır 'Konu: ...' olsun. Bilmediğin bilgiyi uydurma, [köşeli parantez] bırak."},
            {"role": "user", "content": m.group(1)}], app.cfg["model"], 0.4).strip()
    except Exception as e:
        return f"Taslak hazırlanamadı: {e}"
    first, _, body = text.partition("\n")
    subject = first.split(":", 1)[-1].strip()
    # gönderme yok: yalnızca e-posta programında taslak açılır
    webbrowser.open(f"mailto:?subject={quote(subject)}&body={quote(body.strip()[:1500])}")
    return f"Taslak (göndermeden önce kontrol et):\n{text}"


# ---------------------------------------------------------------- medya
MEDIA_KEYS = [
    ({"duraklat", "müziği duraklat", "müziği durdur", "şarkıyı duraklat", "şarkıyı durdur", "müziği kapat",
      "oynat", "müziği oynat", "müziği başlat", "şarkıyı başlat", "devam et", "müziğe devam et", "videoyu durdur",
      "videoyu duraklat", "videoyu oynat"},
     "play/pause media", "⏯ Oynat/duraklat gönderildi."),
    ({"sonraki şarkı", "bir sonraki şarkı", "sıradaki şarkı", "sonraki parça", "şarkıyı geç", "şarkıyı atla",
      "sonraki", "sonraki video"},
     "next track", "⏭ Sonraki parça."),
    ({"önceki şarkı", "bir önceki şarkı", "önceki parça", "önceki", "önceki video"},
     "previous track", "⏮ Önceki parça."),
]


def media_command(app, t, raw):
    for names, key, msg in MEDIA_KEYS:
        if t in names:
            keyboard.send(key)
            return msg
    return None


# ---------------------------------------------------------------- hava durumu
WMO = {0: "açık", 1: "çoğunlukla açık", 2: "parçalı bulutlu", 3: "kapalı", 45: "sisli", 48: "kırağılı sis",
       51: "hafif çisenti", 53: "çisenti", 55: "yoğun çisenti", 56: "dondurucu çisenti", 57: "dondurucu çisenti",
       61: "hafif yağmurlu", 63: "yağmurlu", 65: "şiddetli yağmurlu", 66: "dondurucu yağmur", 67: "dondurucu yağmur",
       71: "hafif karlı", 73: "karlı", 75: "yoğun karlı", 77: "kar taneli", 80: "hafif sağanak", 81: "sağanak",
       82: "şiddetli sağanak", 85: "hafif kar sağanağı", 86: "kar sağanağı", 95: "gök gürültülü fırtına",
       96: "dolu ve fırtına", 99: "şiddetli dolu ve fırtına"}
W_STOP = {"hava", "havası", "durumu", "durum", "nasıl", "bugün", "yarın", "şu", "an", "kaç", "derece", "sıcaklık",
          "yağmur", "yağacak", "mı", "mi", "yağış", "olacak", "bana", "söyle", "göster", "ne", "kadar", "şimdi",
          "yarının", "bugünün", "var", "da", "de", "acaba", "bugünkü", "yarınki"}


def geocode(app, city):
    d = get_json(app, "https://geocoding-api.open-meteo.com/v1/search", {"name": city, "count": 1, "language": "tr"})
    res = d.get("results") or []
    if not res:
        raise RuntimeError(f"'{city}' şehrini bulamadım")
    x = res[0]
    return x["latitude"], x["longitude"], x.get("name", city)


def weather_text(app, city, day=0):
    try:
        lat, lon, name = geocode(app, city)
    except RuntimeError:
        alt = re.sub(r"(da|de|ta|te|nın|nin|dan|den)$", "", city)
        if alt == city or len(alt) < 3:
            raise
        lat, lon, name = geocode(app, alt)
    d = get_json(app, "https://api.open-meteo.com/v1/forecast", {
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "timezone": "auto", "forecast_days": 2})
    cur, dl = d["current"], d["daily"]
    rng = f"{dl['temperature_2m_min'][day]:.0f}–{dl['temperature_2m_max'][day]:.0f}°C"
    rain = dl["precipitation_probability_max"][day]
    rain_t = f", yağış ihtimali %{rain:.0f}" if rain is not None else ""
    if day == 0:
        return (f"{name}: şu an {cur['temperature_2m']:.0f}°C (hissedilen {cur['apparent_temperature']:.0f}°C), "
                f"{WMO.get(cur['weather_code'], 'değişken')}, rüzgâr {cur['wind_speed_10m']:.0f} km/s. "
                f"Bugün {rng}{rain_t}.")
    return f"{name} yarın: {WMO.get(dl['weather_code'][day], 'değişken')}, {rng}{rain_t}."


def weather_command(app, t, raw):
    if not re.search(r"\bhava(sı)?\b", t) or len(t.split()) > 7:
        return None
    if not re.search(r"nasıl|durum|derece|sıcaklık|yağmur|yağış|yağacak", t):
        return None
    words = [w.split("'")[0].split("’")[0] for w in t.split()]
    city = " ".join(w for w in words if w not in W_STOP).strip() or app.cfg.get("city", "").strip()
    if not city:
        return "Şehir söylemedin. 'Ankara hava durumu' de ya da Ayarlar'dan şehrini seç."
    try:
        return weather_text(app, city, 1 if "yarın" in t else 0)
    except Exception as e:
        return f"Hava durumu alınamadı: {e}"


# ---------------------------------------------------------------- günlük
def diary_path(app):
    return os.path.join(data_dir(app), "gunluk.txt")


def diary_command(app, t, raw):
    if t in ("günlüğü oku", "günlüğümü oku", "günlüğü göster", "son günlük notları", "günlüğümü göster"):
        p = diary_path(app)
        if not os.path.exists(p):
            return "Günlük henüz boş."
        with open(p, encoding="utf-8") as f:
            lines = [x.strip() for x in f if x.strip()]
        return "\n".join(lines[-5:]) if lines else "Günlük henüz boş."
    m = re.match(r"(?i)^g[üu]nl[üu][ğgk]\w*\s*(?:yaz|ekle)?\s*[:,\-]?\s*(.+)$", raw.strip())
    if m and tl(m.group(1)) not in ("oku", "göster"):
        entry = f"[{datetime.datetime.now():%Y-%m-%d %H:%M}] {m.group(1).strip()}\n"
        with open(diary_path(app), "a", encoding="utf-8") as f:
            f.write(entry)
        app.say = "Günlüğe yazdım."
        return f"📖 Günlüğe eklendi: {m.group(1).strip()}"
    return None


# ---------------------------------------------------------------- harcama defteri
NUM = r"(\d+(?:[.,]\d+)*)"
UNIT = r"(?:tl|lira|₺)"
P_ADD = [
    re.compile(rf"^(?:harcama|gider)\s*(?:ekle|kaydet)?\s*[:,\-]?\s*{NUM}\s*{UNIT}?\s*(.*)$"),
    re.compile(rf"^(.+?)\s+için\s+{NUM}\s*{UNIT}?\s*(?:harcadım|ödedim|harcama|harcaması)$"),
    re.compile(rf"^{NUM}\s*{UNIT}\s+(.+?)\s+(?:harcadım|ödedim|harcama|harcaması|harcamasını ekle|ekle)$"),
    re.compile(rf"^(.+?)\s+{NUM}\s*{UNIT}\s*(?:harcadım|ödedim)$"),
]


def parse_amount(s):
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    return float(s)


def money(x):
    if abs(x - round(x)) < 0.005:
        return f"{int(round(x)):,}".replace(",", ".") + " ₺"
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " ₺"


def exp_path(app):
    return os.path.join(data_dir(app), "harcamalar.csv")


def exp_load(app):
    rows = []
    p = exp_path(app)
    if not os.path.exists(p):
        return rows
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.reader(f):
            try:
                rows.append((datetime.datetime.strptime(r[0], "%Y-%m-%d %H:%M"), float(r[1]), r[2] if len(r) > 2 else ""))
            except Exception:
                continue  # başlık satırı ya da bozuk satır
    return rows


def exp_save(app, rows):
    with open(exp_path(app), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tarih", "tutar", "not"])
        for dt, a, n in rows:
            n = re.sub(r"[\r\n\t]+", " ", str(n))
            if n[:1] in ("=", "+", "-", "@"):
                n = "'" + n  # Excel'de formül olarak çalışmasın
            w.writerow([dt.strftime("%Y-%m-%d %H:%M"), f"{a:.2f}", n])


def period_of(t):
    now = datetime.datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if "bugün" in t:
        return today, "Bugün"
    if "hafta" in t:
        return today - datetime.timedelta(days=6), "Son 7 gün"
    if "yıl" in t:
        return today.replace(month=1, day=1), "Bu yıl"
    if "hepsi" in t or "tüm" in t or "toplam" in t and "ay" not in t:
        return datetime.datetime.min, "Toplam"
    return today.replace(day=1), "Bu ay"


def expense_command(app, t, raw):
    if not re.search(r"harca|gider|ödedim", t):
        return None
    if re.search(r"son (harcama|gider)\w* (sil|geri al)|(harcamayı|gideri) geri al", t):
        rows = exp_load(app)
        if not rows:
            return "Silinecek harcama yok."
        dt, a, n = rows.pop()
        exp_save(app, rows)
        return f"Son harcama silindi: {money(a)} {n}".strip()
    if re.search(r"ne kadar (harcadım|harcama|gider)|toplam (harcama|gider)|harcamalarım|harcamaları (göster|listele|oku)|giderlerim", t):
        start, label = period_of(t)
        rows = [r for r in exp_load(app) if r[0] >= start]
        if not rows:
            return f"{label} için kayıtlı harcama yok."
        total = sum(r[1] for r in rows)
        last = "\n".join(f"• {r[0]:%d.%m} {money(r[1])} {r[2]}".rstrip() for r in rows[-6:])
        return f"{label}: {money(total)} ({len(rows)} harcama)\n{last}"
    t = re.sub(r"^(bugün|dün)\s+", "", t)
    for i, pat in enumerate(P_ADD):
        m = pat.match(t)
        if not m:
            continue
        if i == 0:
            amt, note = m.group(1), m.group(2)
        elif i == 1:
            note, amt = m.group(1), m.group(2)
        elif i == 2:
            amt, note = m.group(1), m.group(2)
        else:
            note, amt = m.group(1), m.group(2)
        try:
            val = parse_amount(amt)
        except ValueError:
            return None
        note = re.sub(r"^(bugün|dün)\s+", "", note.strip())
        rows = exp_load(app)
        rows.append((datetime.datetime.now(), val, note))
        exp_save(app, rows)
        app.say = f"{money(val)} kaydedildi."
        return f"🧾 Kaydedildi: {money(val)} {note}".strip()
    return None


# ---------------------------------------------------------------- namaz vakitleri
PRAYERS = [("Fajr", "İmsak"), ("Sunrise", "Güneş"), ("Dhuhr", "Öğle"), ("Asr", "İkindi"), ("Maghrib", "Akşam"), ("Isha", "Yatsı")]
_cache = {}


def prayer_times(app, day=None):
    city = (app.cfg.get("city") or "").strip()
    if not city:
        raise RuntimeError("Önce Ayarlar'dan şehrini seç.")
    country = (app.cfg.get("country") or "Turkey").strip()
    day = day or datetime.date.today()
    key = (city, country, day)
    if key in _cache:
        return _cache[key]
    j = get_json(app, f"https://api.aladhan.com/v1/timingsByCity/{day:%d-%m-%Y}",
                 {"city": city, "country": country, "method": 13})
    tm = j["data"]["timings"]
    out = []
    for k, name in PRAYERS:
        hh, mm = tm[k].split(" ")[0].split(":")[:2]
        out.append((name, datetime.datetime.combine(day, datetime.time(int(hh), int(mm)))))
    _cache.clear()
    _cache[key] = out
    return out


def left_text(dt):
    mins = int((dt - datetime.datetime.now()).total_seconds() // 60)
    return f"{mins // 60} sa {mins % 60} dk" if mins >= 60 else f"{mins} dk"


def prayer_command(app, t, raw):
    if not re.search(r"namaz|ezan|iftar|sahur|imsak|yatsı|ikindi", t) or len(t.split()) > 8:
        return None
    try:
        times = prayer_times(app)
    except Exception as e:
        return f"Namaz vakitleri alınamadı: {e}"
    now = datetime.datetime.now()
    want = None
    for pat, name in ((r"imsak|sahur", "İmsak"), (r"güneş", "Güneş"), (r"öğle", "Öğle"), (r"ikindi", "İkindi"),
                      (r"iftar|akşam", "Akşam"), (r"yatsı", "Yatsı")):
        if re.search(pat, t):
            want = name
            break
    if want:
        dt = dict(times)[want]
        extra = f" ({left_text(dt)} kaldı)" if dt > now else " (vakti geçti)"
        return f"{want} {dt:%H:%M}{extra}"
    nxt = next(((n, d) for n, d in times if d > now), None)
    lines = "\n".join(f"{n}: {d:%H:%M}" for n, d in times)
    tail = f"\nSıradaki: {nxt[0]} ({left_text(nxt[1])} kaldı)" if nxt else ""
    return f"{app.cfg.get('city')} namaz vakitleri:\n{lines}{tail}"


def schedule_prayers(app):
    """Bugünün kalan vakitleri için hatırlatıcı kurar (eski namaz hatırlatıcılarının yerine)."""
    times = prayer_times(app)
    lead = max(0, int(app.cfg.get("prayer_lead") or 0))
    now = datetime.datetime.now()
    with app.rem_lock:
        rem = [r for r in app.cfg["reminders"] if r.get("kind") != "prayer"]
        for name, dt in times:
            if name == "Güneş":
                continue
            at = dt - datetime.timedelta(minutes=lead)
            if at > now:
                text = f"{name} vakti girdi." if lead == 0 else f"{name} vaktine {lead} dakika kaldı."
                rem.append({"at": at.timestamp(), "text": text, "kind": "prayer"})
        app.cfg["reminders"][:] = rem
    app.save_settings()


def clear_prayers(app):
    with app.rem_lock:
        app.cfg["reminders"][:] = [r for r in app.cfg["reminders"] if r.get("kind") != "prayer"]
    app.save_settings()


def start_background(app):
    """Namaz uyarıları açıksa her gün vakitleri yeniden kurar."""
    def loop():
        last = None
        while True:
            wait = 60
            try:
                c = app.cfg
                if c.get("prayer_alerts") and (c.get("city") or "").strip():
                    key = (datetime.date.today(), c.get("city"), c.get("country"), c.get("prayer_lead"))
                    if key != last:
                        schedule_prayers(app)
                        last = key
                elif not c.get("prayer_alerts") and last is not None:
                    clear_prayers(app)
                    last = None
            except Exception:
                wait = 300  # ağ ya da şehir hatası: biraz bekleyip yeniden dene
            time.sleep(wait)
    threading.Thread(target=loop, daemon=True).start()
