# -*- coding: utf-8 -*-
"""Ayar dosyası için güvenli saklama.

- Gizli alanlar (Groq anahtarı, telefon eşleştirme kodu) Windows DPAPI ile şifrelenir: yalnızca aynı Windows
  kullanıcısı çözebilir; settings.json'u kopyalayan ya da okuyan başka biri düz metin göremez.
- Yazma atomiktir (geçici dosya + os.replace) ve her yazımdan önce son sağlam sürüm .bak olarak saklanır.
  Elektrik kesilmesi ya da çökme ayarları bozmaz; bozulursa .bak'tan kurtarılır.
"""
import os
import json
import base64
import shutil
import ctypes
import threading
from ctypes import wintypes

PREFIX = "dpapi:"
ENTROPY = b"MEM-PC/settings/v1"
_lock = threading.RLock()
last_decrypt_failed = False


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data):
    buf = ctypes.create_string_buffer(data, len(data))
    return DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _win_protect(data):
    ib, keep1 = _blob(data)
    eb, keep2 = _blob(ENTROPY)
    ob = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(ib), "MEM-PC", ctypes.byref(eb), None, None, 0, ctypes.byref(ob)):
        raise OSError("CryptProtectData başarısız")
    try:
        return ctypes.string_at(ob.pbData, ob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(ob.pbData, ctypes.c_void_p))


def _win_unprotect(data):
    ib, keep1 = _blob(data)
    eb, keep2 = _blob(ENTROPY)
    ob = DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(ib), None, ctypes.byref(eb), None, None, 0, ctypes.byref(ob)):
        raise OSError("CryptUnprotectData başarısız")
    try:
        return ctypes.string_at(ob.pbData, ob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(ob.pbData, ctypes.c_void_p))


# testlerde değiştirilebilsin diye modül düzeyinde adlar
protect = _win_protect
unprotect = _win_unprotect


def encrypt_secret(s):
    """Düz metni 'dpapi:...' biçimine çevirir. DPAPI yoksa (Windows dışı) olduğu gibi bırakır."""
    if not s or not isinstance(s, str) or s.startswith(PREFIX):
        return s
    try:
        return PREFIX + base64.b64encode(protect(s.encode("utf-8"))).decode("ascii")
    except Exception:
        return s


def decrypt_secret(s):
    """'dpapi:...' ise çözer; eski düz metin değerleri olduğu gibi döner. Çözülemezse '' döner ve bayrağı kaldırır."""
    global last_decrypt_failed
    if not isinstance(s, str) or not s.startswith(PREFIX):
        return s
    try:
        return unprotect(base64.b64decode(s[len(PREFIX):])).decode("utf-8")
    except Exception:
        last_decrypt_failed = True
        return ""


def write_json_atomic(path, data):
    with _lock:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        if os.path.exists(path):
            try:
                shutil.copyfile(path, path + ".bak")
            except OSError:
                pass
        os.replace(tmp, path)


def read_json_safe(path, default):
    """Ana dosya bozuksa .bak'tan okur; ikisi de yoksa varsayılanı döner."""
    for p in (path, path + ".bak"):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return default
