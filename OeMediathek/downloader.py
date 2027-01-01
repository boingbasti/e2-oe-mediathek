# -*- coding: utf-8 -*-
# downloader.py
# HTTP-Download fuer OeMediathek — laedt MP4/TS-Streams direkt auf die Festplatte

import io
import os
import json
import threading
import re
import subprocess
import time

# Python 2/3 Kompatibilitaet
try:
    from urllib2 import urlopen, Request, HTTPRedirectHandler, build_opener, HTTPSHandler
except ImportError:
    from urllib.request import urlopen, Request, HTTPRedirectHandler, build_opener, HTTPSHandler

try:
    from urlparse import urlparse, urljoin
except ImportError:
    from urllib.parse import urlparse, urljoin

try:
    import httplib as _httplib
except ImportError:
    import http.client as _httplib

try:
    import ssl
    _ssl_context = ssl._create_unverified_context()
except Exception:
    _ssl_context = None

SETTINGS_FILE    = "/etc/enigma2/oemediathek_settings.json"
DEFAULT_SAVE_DIR = "/media/hdd/movie/OeMediathek"
_LOG_FILE        = "/tmp/OeMediathek/oemediathek.log"

_ORF_USER_AGENT = "OeMediathek/1.0"

def _log(msg):
    if not get_debug_logging():
        return
    line = "[OeMediathek %s] DL: %s" % (time.strftime("%H:%M:%S", time.localtime()), str(msg))
    print(line)
    try:
        log_dir = os.path.dirname(_LOG_FILE)
        if not os.path.isdir(log_dir):
            os.makedirs(log_dir)
        with open(_LOG_FILE, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass

# --------------------------------------------------------------------------
# Redirect-Handler (Behaelt Tarn-Header bei, blockiert aber falschen Host)
# --------------------------------------------------------------------------
class KeepHeadersRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newreq = HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)
        if newreq:
            if hasattr(req, 'headers'):
                for key, val in req.headers.items():
                    if key.lower() not in ['host', 'content-length']:
                        newreq.add_header(key, val)
            if hasattr(req, 'unredirected_hdrs'):
                for key, val in req.unredirected_hdrs.items():
                    if key.lower() not in ['host', 'content-length']:
                        newreq.add_unredirected_header(key, val)
        return newreq

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------

def load_settings():
    try:
        if os.path.exists(SETTINGS_FILE):
            with io.open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {}

def save_settings(settings):
    try:
        with open(SETTINGS_FILE, "wb") as f:
            f.write(json.dumps(settings, ensure_ascii=False).encode("utf-8"))
    except Exception:
        pass

# Einfache An/Aus-Einstellungen mit ihrem Standard
_OPTION_DEFAULTS = {"list_pictures": True, "mini_tv": False, "resume": False, "download_picture": False}

def get_option(name):
    return bool(load_settings().get(name, _OPTION_DEFAULTS[name]))

def toggle_option(name):
    s = load_settings()
    s[name] = not get_option(name)
    save_settings(s)

def get_parallel_downloads():
    value = load_settings().get("parallel_downloads")
    return value if value in (1, 2, 3) else 1

def set_parallel_downloads(value):
    s = load_settings()
    s["parallel_downloads"] = value
    save_settings(s)

def get_parallel_downloads_label():
    return "%d" % get_parallel_downloads()

def get_save_dir():
    return load_settings().get("save_dir", DEFAULT_SAVE_DIR)

def set_save_dir(path):
    s = load_settings()
    s["save_dir"] = path
    save_settings(s)

def get_auto_convert():
    return load_settings().get("auto_convert_ts", False)

def set_auto_convert(enabled):
    s = load_settings()
    s["auto_convert_ts"] = bool(enabled)
    save_settings(s)

def get_tile_wrap_lr():
    return load_settings().get("tile_wrap_lr", True)

def set_tile_wrap_lr(enabled):
    s = load_settings()
    s["tile_wrap_lr"] = bool(enabled)
    save_settings(s)

def get_serviceapp_autoconfigure():
    return load_settings().get("serviceapp_autoconfigure", True)

def set_serviceapp_autoconfigure(enabled):
    s = load_settings()
    s["serviceapp_autoconfigure"] = bool(enabled)
    save_settings(s)

def get_debug_logging():
    return load_settings().get("debug_logging", False)

def set_debug_logging(enabled):
    s = load_settings()
    s["debug_logging"] = bool(enabled)
    save_settings(s)

def get_force_exteplayer():
    return load_settings().get("force_exteplayer", False)

def set_force_exteplayer(enabled):
    s = load_settings()
    s["force_exteplayer"] = bool(enabled)
    save_settings(s)

def get_download_quality():
    return load_settings().get("download_quality", "hd")

def set_download_quality(quality):
    s = load_settings()
    s["download_quality"] = quality
    save_settings(s)

def get_download_quality_label():
    return "1080p" if get_download_quality() == "hd" else "720p"

def get_stream_quality():
    return load_settings().get("stream_quality", "ask")

def set_stream_quality(quality):
    s = load_settings()
    s["stream_quality"] = quality
    save_settings(s)

def get_stream_quality_label():
    v = get_stream_quality()
    return {"ask": "Auswahl", "hd": "1080p", "720p": "720p"}.get(v, "Auswahl")

def get_download_extra_info():
    return load_settings().get("download_extra_info", "both")

def set_download_extra_info(mode):
    s = load_settings()
    s["download_extra_info"] = mode
    save_settings(s)

def get_download_extra_info_label():
    v = get_download_extra_info()
    return {"meta": ".meta", "txt": ".txt", "both": "Beide"}.get(v, "Beide")

def get_live_tv_background():
    return load_settings().get("live_tv_background", True)

def set_live_tv_background(enabled):
    s = load_settings()
    s["live_tv_background"] = bool(enabled)
    save_settings(s)

def get_lcd_icon_mode():
    return load_settings().get("lcd_icon_mode", "menu")

def set_lcd_icon_mode(mode):
    s = load_settings()
    s["lcd_icon_mode"] = mode
    save_settings(s)

def get_lcd_icon_mode_label():
    # Kurz halten (wie "Auswahl"/"1080p" bei den anderen Settings) - die
    # Status-Spalte in OeMediathekSettingsScreen ist schmal (120px FHD /
    # 80px HD) und bricht laengere Texte zweizeilig um, was dort abgeschnitten
    # wirkt. Die ausfuehrlichere Bezeichnung steht stattdessen im Auswahl-
    # Screen selbst (siehe _select_lcd_icon_mode()).
    v = get_lcd_icon_mode()
    return {"off": "Aus", "always": "Immer", "menu": "Menü"}.get(v, "Aus")

def get_download_subfolder():
    return load_settings().get("download_subfolder", False)

def set_download_subfolder(enabled):
    s = load_settings()
    s["download_subfolder"] = bool(enabled)
    save_settings(s)

def get_subtitle_mode():
    return load_settings().get("subtitle_mode", "off")

def set_subtitle_mode(mode):
    s = load_settings()
    s["subtitle_mode"] = mode
    save_settings(s)

def get_subtitle_mode_label():
    # Kurz halten (wie bei get_lcd_icon_mode_label) - die Status-Spalte in
    # OeMediathekSettingsScreen ist schmal (120px FHD / 80px HD) und bricht
    # laengere Texte zweizeilig um. Die ausfuehrliche Bezeichnung steht
    # stattdessen im Auswahl-Screen selbst (siehe _select_subtitle_mode()).
    v = get_subtitle_mode()
    return {"off": "Aus", "embed": "MP4", "sidecar": ".srt"}.get(v, "Aus")

def write_info_txt(filepath, title, description=None, duration=None, topic=None):
    """Schreibt eine .txt Datei mit Sendungsinfos neben die Download-Datei."""
    try:
        txt_path = os.path.splitext(filepath)[0] + ".txt"
        def _dec(v):
            if isinstance(v, bytes):
                return v.decode("utf-8", "replace")
            return v or ""
        lines = []
        t = _dec(title)
        if t:
            lines.append(t)
        d = _dec(description)
        if d:
            lines.append(d)
        dur = _dec(duration)
        if dur:
            lines.append(u"Laufzeit: " + dur)
        top = _dec(topic)
        if top and top.lower() != t.lower():
            lines.append(u"Sendung: " + top)
        if lines:
            with open(txt_path, "w") as f:
                f.write(u"\n\n".join(lines).encode("utf-8"))
    except Exception:
        pass

def write_meta(filepath, title, description=None, duration=None):
    """Schreibt eine Enigma2 .meta Datei neben die Download-Datei (Datum, Titel, Beschreibung)."""
    try:
        meta_path = filepath + ".meta"
        def _dec(v):
            if isinstance(v, bytes):
                return v.decode("utf-8", "replace")
            return v or u""
        display_name = os.path.splitext(os.path.basename(filepath))[0]
        desc_str  = _dec(description)
        ts        = int(time.time())
        dur_secs  = 0
        dur_str   = _dec(duration)
        if dur_str:
            parts = dur_str.strip().split(":")
            try:
                if len(parts) == 3:
                    dur_secs = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
                elif len(parts) == 2:
                    dur_secs = int(parts[0]) * 60 + int(parts[1])
            except (ValueError, IndexError):
                pass
        pts_len = dur_secs * 90000
        lines = [
            u"1:0:0:0:0:0:0:0:0:0:",
            display_name,
            desc_str,
            str(ts),
            u"",
            str(pts_len) if pts_len else u"0",
            u"0",
            u"",
            u"0",
        ]
        with open(meta_path, "wb") as f:
            f.write(u"\n".join(lines).encode("utf-8"))
    except Exception:
        pass


def _ttml_to_srt(xml_text):
    """Konvertiert TTML/EBU-TT-XML (ARD/ZDF) in SRT-Text, oder None falls
    keine verwertbaren Untertitel-Bloecke gefunden wurden. Manche Produktionen
    (z.B. ARD/Degeto-Tatort) liefern Zeitstempel ab 10:00:00.000 statt
    00:00:00.000 trotz ttp:timeBase="media" - das wird pro Datei automatisch
    erkannt (erster Zeitstempel >= 9h) statt pauschal angenommen."""
    def _parse_ts(ts):
        m = re.match(r"(\d+):(\d\d):(\d\d)[.,](\d+)", ts)
        if not m:
            return 0
        h, mi, s, frac = m.groups()
        frac = (frac + "000")[:3]
        return int(h) * 3600000 + int(mi) * 60000 + int(s) * 1000 + int(frac)

    def _fmt_ts(ms):
        if ms < 0:
            ms = 0
        h, rem = divmod(ms, 3600000)
        mi, rem = divmod(rem, 60000)
        s, ms = divmod(rem, 1000)
        return "%02d:%02d:%02d,%03d" % (h, mi, s, ms)

    blocks = re.findall(r'<(?:\w+:)?p\b([^>]*)>(.*?)</(?:\w+:)?p>', xml_text, re.DOTALL | re.IGNORECASE)
    entries = []
    for attrs, body in blocks:
        bm = re.search(r'begin="([^"]+)"', attrs)
        em = re.search(r'end="([^"]+)"', attrs)
        if not bm or not em:
            continue
        begin = _parse_ts(bm.group(1))
        end = _parse_ts(em.group(1))
        text = re.sub(r'<[^>]+>', '', body)
        text = re.sub(r'\s*\n\s*', '\n', text).strip()
        text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'")
        if text:
            entries.append((begin, end, text))

    if not entries:
        return None

    offset = 36000000 if entries[0][0] >= 32400000 else 0

    lines = []
    for i, (begin, end, text) in enumerate(entries, 1):
        lines.append(str(i))
        lines.append("%s --> %s" % (_fmt_ts(begin - offset), _fmt_ts(end - offset)))
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def _vtt_to_srt(vtt_text):
    """Konvertiert WebVTT-Text (z.B. Arte) in SRT-Text, oder None falls keine
    verwertbaren Cues gefunden wurden."""
    lines = vtt_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cue_re = re.compile(r'(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{1,2}:)?(\d{2}):(\d{2})[.,](\d{3})')

    def _to_ms(h, m, s, ms):
        h = int(h) if h else 0
        return h * 3600000 + int(m) * 60000 + int(s) * 1000 + int(ms)

    def _fmt_ts(ms):
        if ms < 0:
            ms = 0
        h, rem = divmod(ms, 3600000)
        mi, rem = divmod(rem, 60000)
        s, ms = divmod(rem, 1000)
        return "%02d:%02d:%02d,%03d" % (h, mi, s, ms)

    entries = []
    i = 0
    n = len(lines)
    while i < n:
        m = cue_re.search(lines[i])
        if m:
            h1, m1, s1, ms1, h2, m2, s2, ms2 = m.groups()
            begin = _to_ms((h1 or "0").rstrip(":"), m1, s1, ms1)
            end   = _to_ms((h2 or "0").rstrip(":"), m2, s2, ms2)
            i += 1
            text_lines = []
            while i < n and lines[i].strip():
                text_lines.append(re.sub(r'<[^>]+>', '', lines[i]))
                i += 1
            text = "\n".join(text_lines).strip()
            if text:
                entries.append((begin, end, text))
        else:
            i += 1

    if not entries:
        return None

    out = []
    for idx, (begin, end, text) in enumerate(entries, 1):
        out.append(str(idx))
        out.append("%s --> %s" % (_fmt_ts(begin), _fmt_ts(end)))
        out.append(text)
        out.append("")
    return "\n".join(out)


def _fetch_subtitle_srt(url):
    """Laedt url_subtitle (TTML/EBU-TT oder WebVTT) und gibt den Inhalt als
    SRT-Text zurueck, oder None bei jedem Fehler bzw. leerem Ergebnis."""
    try:
        req = Request(url)
        req.add_header("User-Agent", _ORF_USER_AGENT)
        handlers = [KeepHeadersRedirectHandler()]
        if _ssl_context:
            handlers.append(HTTPSHandler(context=_ssl_context))
        raw = build_opener(*handlers).open(req, timeout=15).read().decode("utf-8", "replace")
    except Exception as e:
        _log("_fetch_subtitle_srt Download-Fehler: " + str(e))
        return None
    try:
        if "WEBVTT" in raw[:20].upper():
            return _vtt_to_srt(raw)
        return _ttml_to_srt(raw)
    except Exception as e:
        _log("_fetch_subtitle_srt Konvertierungs-Fehler: " + str(e))
        return None


def mux_subtitle_into_mp4(mp4_path, srt_text):
    """Muxt srt_text per ffmpeg -c copy verlustfrei als mov_text-Spur in
    mp4_path hinein (Ersetzung in-place ueber eine temporaere Datei). Gibt
    True bei Erfolg zurueck, False bei jedem Fehler (mp4_path bleibt dann
    unveraendert)."""
    srt_path = mp4_path + ".tmp.srt"
    tmp_path = mp4_path + ".tmp.mux.mp4"
    try:
        with open(srt_path, "wb") as f:
            f.write(srt_text.encode("utf-8"))
        cmd = ["ffmpeg", "-y", "-i", mp4_path, "-i", srt_path,
               "-map", "0:v", "-map", "0:a", "-map", "1",
               "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
               "-disposition:s:0", "default", "-metadata:s:s:0", "language=ger",
               tmp_path]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        _out, _err = proc.communicate()
        if proc.returncode != 0 or not os.path.exists(tmp_path):
            raise Exception("ffmpeg Mux fehlgeschlagen (Code %d)" % proc.returncode)
        os.remove(mp4_path)
        os.rename(tmp_path, mp4_path)
        return True
    except Exception as e:
        _log("mux_subtitle_into_mp4 Fehler: " + str(e))
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        return False
    finally:
        try:
            os.remove(srt_path)
        except Exception:
            pass


def _write_sidecar_srt(mp4_path, srt_text):
    """Schreibt srt_text als .srt neben mp4_path (gleicher Dateistamm).
    Gibt True bei Erfolg zurueck, False bei jedem Fehler."""
    try:
        srt_path = os.path.splitext(mp4_path)[0] + ".srt"
        with open(srt_path, "wb") as f:
            f.write(srt_text.encode("utf-8"))
        _log("Untertitel: separate Datei geschrieben: %s" % srt_path)
        return True
    except Exception as e:
        _log("Untertitel: Schreiben der .srt fehlgeschlagen: " + str(e))
        return False


def convert_mp4_to_ts(mp4_path, on_done=None, on_error=None):
    """Konvertiert mp4_path verlustfrei zu .ts (ffmpeg -c copy) in einem Background-Thread."""
    def _run():
        ts_path = os.path.splitext(mp4_path)[0] + ".ts"
        try:
            _log("ffmpeg Start: %s" % mp4_path)
            cmd = ["ffmpeg", "-y", "-i", mp4_path, "-c", "copy", ts_path]
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            _out, _err = proc.communicate()
            if proc.returncode != 0:
                err_str = _err.decode("utf-8", "replace") if _err else ""
                err_tail = "\n".join(err_str.strip().splitlines()[-5:])
                raise Exception("ffmpeg Fehler (Code %d): %s" % (proc.returncode, err_tail))
            try:
                os.remove(mp4_path)
            except Exception:
                pass
            try:
                mp4_meta = mp4_path + ".meta"
                if os.path.exists(mp4_meta):
                    os.rename(mp4_meta, ts_path + ".meta")
            except Exception:
                pass
            _log("ffmpeg Fertig: %s" % ts_path)
            if on_done:
                on_done(ts_path)
        except Exception as e:
            _log("ffmpeg Fehler: %s — %s" % (mp4_path, str(e)))
            try:
                if os.path.exists(ts_path):
                    os.remove(ts_path)
            except Exception:
                pass
            if on_error:
                on_error(str(e))
    t = threading.Thread(target=_run)
    t.daemon = True
    t.start()

# --------------------------------------------------------------------------
# Hilfsfunktionen
# --------------------------------------------------------------------------

def _sanitize(text):
    if isinstance(text, bytes):
        text = text.decode("utf-8", "replace")
    for ch in u'\\/:*?"<>|':
        text = text.replace(ch, u'_')
    return u' '.join(text.split()).strip(u' .')

def _make_filename(title, url, topic=None):
    # m3u8 Playlisten werden als Enigma2-freundliche .ts Datei gespeichert
    ext = ".ts" if url.split("?")[0].lower().endswith((".m3u8", ".m3u")) else ".mp4"
    safe_title = _sanitize(title) or "download"
    if topic:
        safe_topic = _sanitize(topic)
        if safe_topic and safe_topic.lower() != safe_title.lower():
            combined = safe_topic + " - " + safe_title
        else:
            combined = safe_title
    else:
        combined = safe_title
    result = combined[:100] + ext
    if isinstance(result, bytes):
        return result
    return result.encode("utf-8")

def get_content_length(url):
    try:
        req = Request(url)
        req.add_header("User-Agent", _ORF_USER_AGENT)
        req.add_header("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
        req.add_header("Accept-Language", "de-DE,de;q=0.9,en-AT;q=0.8,en;q=0.7")
        req.get_method = lambda: "HEAD"
        
        handlers = [KeepHeadersRedirectHandler()]
        if _ssl_context:
            handlers.append(HTTPSHandler(context=_ssl_context))
        opener = build_opener(*handlers)
        
        resp = opener.open(req, timeout=10)
        length = resp.headers.get("Content-Length") or resp.info().get("Content-Length")
        if length:
            return int(length)
    except Exception:
        pass
    return 0

def format_size(size_bytes):
    if size_bytes <= 0:
        return "unbekannte Größe"
    if size_bytes >= 1024 * 1024 * 1024:
        return "%.1f GB" % (size_bytes / 1024.0 / 1024.0 / 1024.0)
    if size_bytes >= 1024 * 1024:
        return "%.0f MB" % (size_bytes / 1024.0 / 1024.0)
    return "%.0f KB" % (size_bytes / 1024.0)

# --------------------------------------------------------------------------
# Keep-Alive-Fetcher fuer HLS-Segment-Downloads
# --------------------------------------------------------------------------
# build_opener(...).open(...) baut bei jedem Aufruf eine komplett neue
# TCP+TLS-Verbindung auf. Auf der schwachen ARM-CPU der VU+ Uno 4K SE
# (Software-TLS) dominiert der Handshake pro Segment die gesamte
# Downloadzeit - gemessen: 16 HLS-Segmente (107MB) brauchten 22.6s mit je
# einer neuen Verbindung, nur 5.3s mit einer wiederverwendeten Verbindung
# (4-5x schneller, reine CPU-Ersparnis, keine zusaetzliche Bandbreite).
# httplib/http.client-HTTPSConnection-Objekte sind nicht parallel
# benutzbar - deshalb eine eigene Connection PRO WORKER-SLOT statt ein
# global geteilter Pool, jede Connection wird nur sequenziell von genau
# einem Worker-Thread benutzt.
# --------------------------------------------------------------------------
class _KeepAliveFetcher(object):

    def __init__(self, headers):
        self._headers = headers
        self._conns   = {}  # slot -> (scheme, host, HTTPSConnection/HTTPConnection)

    def fetch(self, url, slot, timeout=30, retries=3, max_redirects=5):
        last_exc = None
        for attempt in range(retries):
            try:
                cur_url = url
                for _ in range(max_redirects):
                    parsed = urlparse(cur_url)
                    path = parsed.path + ("?" + parsed.query if parsed.query else "")
                    conn = self._get_conn(slot, parsed.scheme, parsed.netloc, timeout)
                    conn.request("GET", path, headers=self._headers)
                    resp = conn.getresponse()
                    if resp.status in (301, 302, 303, 307, 308):
                        # Manche CDNs (z.B. ORF apasfiis, Varnish-Reverse-Proxy) leiten
                        # JEDEN Segment-Request per 301 um - Redirect-Body verwerfen und
                        # demselben Slot folgen, damit Connection-Reuse erhalten bleibt.
                        location = resp.getheader("Location") or resp.getheader("location")
                        resp.read()
                        if not location:
                            raise Exception("HTTP %d ohne Location fuer %s" % (resp.status, cur_url))
                        cur_url = urljoin(cur_url, location)
                        continue
                    data = resp.read()
                    if resp.status >= 400:
                        raise Exception("HTTP %d fuer %s" % (resp.status, cur_url))
                    return data
                raise Exception("Zu viele Redirects fuer %s" % url)
            except Exception as e:
                last_exc = e
                self._drop_conn(slot)
                if attempt < retries - 1:
                    time.sleep(0.5)
        raise last_exc

    def _get_conn(self, slot, scheme, host, timeout):
        cached = self._conns.get(slot)
        if cached and cached[0] == scheme and cached[1] == host:
            return cached[2]
        if cached:
            try:
                cached[2].close()
            except Exception:
                pass
        if scheme == "https":
            conn = _httplib.HTTPSConnection(host, timeout=timeout, context=_ssl_context)
        else:
            conn = _httplib.HTTPConnection(host, timeout=timeout)
        self._conns[slot] = (scheme, host, conn)
        return conn

    def _drop_conn(self, slot):
        cached = self._conns.pop(slot, None)
        if cached:
            try:
                cached[2].close()
            except Exception:
                pass

    def close_all(self):
        for cached in self._conns.values():
            try:
                cached[2].close()
            except Exception:
                pass
        self._conns.clear()


# --------------------------------------------------------------------------
# HLS/CMAF-Manifest-Parsing (Arte u.ae. liefern fMP4 mit Byte-Range-
# Adressierung statt klassischer .ts-Segmente, siehe Downloader._download_m3u8)
# --------------------------------------------------------------------------

def _select_hls_variant(master_text, base_url):
    """Waehlt aus einer HLS-Master-Playlist die passende Video-Variante:
    H.264 (avc1) wird H.265 (hevc/hev1) vorgezogen (laeuft auf jeder Box,
    auch aelteren MIPS-Receivern ohne HEVC-Decoder), unter den verbleibenden
    Varianten respektiert die Auswahl get_download_quality() (720p vs. die
    jeweils hoechste verfuegbare Aufloesung). Gibt (video_url, audio_url)
    zurueck - audio_url ist None, wenn die Variante ihr Audio bereits selbst
    enthaelt (kein separates #EXT-X-MEDIA:TYPE=AUDIO)."""
    lines = master_text.split("\n")
    variants = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("#EXT-X-STREAM-INF"):
            uri = None
            for j in range(i + 1, len(lines)):
                cand = lines[j].strip()
                if cand and not cand.startswith("#"):
                    uri = cand
                    break
            if uri:
                bw_m     = re.search(r'BANDWIDTH=(\d+)', line)
                res_m    = re.search(r'RESOLUTION=\d+x(\d+)', line)
                codecs_m = re.search(r'CODECS="([^"]*)"', line)
                audio_m  = re.search(r'AUDIO="([^"]*)"', line)
                variants.append({
                    "bandwidth":   int(bw_m.group(1)) if bw_m else 0,
                    "height":      int(res_m.group(1)) if res_m else 0,
                    "codecs":      (codecs_m.group(1) if codecs_m else "").lower(),
                    "audio_group": audio_m.group(1) if audio_m else None,
                    "url":         urljoin(base_url, uri),
                })
        i += 1
    if not variants:
        return None, None

    avc_variants = [v for v in variants if "avc1" in v["codecs"]]
    pool = avc_variants if avc_variants else variants

    if get_download_quality() == "720p":
        pool = [v for v in pool if v["height"] and v["height"] <= 720] or pool
    best = max(pool, key=lambda v: (v["height"], v["bandwidth"]))

    audio_url = None
    if best["audio_group"]:
        default_uri, fallback_uri = None, None
        for line in lines:
            line = line.strip()
            if line.startswith("#EXT-X-MEDIA") and "TYPE=AUDIO" in line:
                gid_m = re.search(r'GROUP-ID="([^"]*)"', line)
                if not gid_m or gid_m.group(1) != best["audio_group"]:
                    continue
                uri_m = re.search(r'URI="([^"]*)"', line)
                if not uri_m:
                    continue
                if fallback_uri is None:
                    fallback_uri = uri_m.group(1)
                if "DEFAULT=YES" in line:
                    default_uri = uri_m.group(1)
                    break
        chosen = default_uri or fallback_uri
        if chosen:
            audio_url = urljoin(base_url, chosen)

    return best["url"], audio_url


def _parse_hls_media(media_text, base_url):
    """Parst eine HLS-Media-Playlist (Video- oder Audio-Spur). Gibt ein Dict
    zurueck:
      is_fmp4            -- CMAF/fMP4 (#EXT-X-MAP oder .mp4/.m4s-Segmente)
      ranges             -- Liste von (url, start, length) in Abspielreihenfolge;
                             start/length sind None bei klassischen .ts-Segmenten
                             ohne BYTERANGE
      contiguous_single  -- True wenn alle Ranges auf dieselbe URL zeigen und
                             lueckenlos ab Byte 0 aneinander anschliessen (der
                             Arte-Normalfall: 1 physische Datei, >1000 Ranges)
      single_url         -- die eine URL, nur gueltig wenn contiguous_single
      total_bytes        -- Summe aller bekannten Range-Laengen (0 bei
                             klassischem HLS ohne BYTERANGE)
    """
    lines = media_text.split("\n")
    ranges = []
    is_fmp4 = "#EXT-X-MAP" in media_text
    next_offset = {}  # url -> naechster erwarteter Offset (RFC8216: "@offset" ist optional)

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("#EXT-X-MAP"):
            uri_m = re.search(r'URI="([^"]*)"', line)
            br_m  = re.search(r'BYTERANGE="(\d+)(?:@(\d+))?"', line)
            if uri_m:
                map_url = urljoin(base_url, uri_m.group(1))
                if br_m:
                    length = int(br_m.group(1))
                    start  = int(br_m.group(2)) if br_m.group(2) else 0
                    ranges.append((map_url, start, length))
                    next_offset[map_url] = start + length
                else:
                    ranges.append((map_url, None, None))
        elif line.startswith("#EXT-X-BYTERANGE"):
            br_m = re.match(r'#EXT-X-BYTERANGE:(\d+)(?:@(\d+))?', line)
            uri = None
            uri_idx = None
            for j in range(i + 1, len(lines)):
                cand = lines[j].strip()
                if cand and not cand.startswith("#"):
                    uri, uri_idx = cand, j
                    break
            if uri and br_m:
                seg_url = urljoin(base_url, uri)
                length  = int(br_m.group(1))
                start   = int(br_m.group(2)) if br_m.group(2) else next_offset.get(seg_url, 0)
                ranges.append((seg_url, start, length))
                next_offset[seg_url] = start + length
                if seg_url.lower().split("?")[0].endswith((".mp4", ".m4s", ".m4v", ".m4a")):
                    is_fmp4 = True
                # die soeben verwertete URI-Zeile ueberspringen - sonst wuerde
                # sie in der naechsten Iteration nochmal als eigenstaendiges
                # klassisches Segment (ohne Byte-Range) gezaehlt und per
                # _stream_full_to_file KOMPLETT heruntergeladen (das war die
                # eigentliche Ursache des 'out of memory'-Bugs: jede Range
                # loeste zusaetzlich einen Volldownload derselben Datei aus).
                i = uri_idx
        elif line and not line.startswith("#"):
            seg_url = urljoin(base_url, line)
            ranges.append((seg_url, None, None))
            if seg_url.lower().split("?")[0].endswith((".mp4", ".m4s", ".m4v", ".m4a")):
                is_fmp4 = True
        i += 1

    total_bytes = sum(length for (_u, _s, length) in ranges if length is not None)

    contiguous_single = False
    single_url = None
    if ranges and all(r[1] is not None for r in ranges):
        urls = set(r[0] for r in ranges)
        if len(urls) == 1:
            expected = 0
            ok = True
            for (_u, start, length) in ranges:
                if start != expected:
                    ok = False
                    break
                expected += length
            if ok:
                contiguous_single = True
                single_url = ranges[0][0]

    return {
        "is_fmp4":           is_fmp4,
        "ranges":            ranges,
        "contiguous_single": contiguous_single,
        "single_url":        single_url,
        "total_bytes":       total_bytes,
    }


# --------------------------------------------------------------------------
# Download
# --------------------------------------------------------------------------

class Downloader(object):
    CHUNK_SIZE = 256 * 1024

    def __init__(self, url, title, topic=None, description=None, duration=None, target_dir=None, on_progress=None, on_done=None, on_error=None, subtitle_url=None, used_names=()):
        # ORF _episodes: Q-Varianten gesperrt, QXA funktioniert
        if "apasfiis.sf.apa.at" in url and "_episodes" in url:
            url = re.sub(r'_Q[^./]+\.mp4', '_QXA.mp4', url)
        self.url         = url
        self.title       = title
        self.description = description
        self.duration    = duration
        self.topic       = topic
        self.subtitle_url = subtitle_url
        self.on_progress = on_progress
        self.on_done     = on_done
        self.on_error    = on_error

        self._cancelled  = False
        self._thread     = None
        self._downloaded = 0
        self._total      = 0
        self._resp       = None

        save_dir = target_dir or get_save_dir()
        if isinstance(save_dir, bytes):
            save_dir = save_dir.decode("utf-8", "replace")
        save_dir_enc = save_dir.encode("utf-8")
        if not os.path.isdir(save_dir_enc):
            os.makedirs(save_dir_enc)
        filename = _make_filename(title, url, topic=topic)
        if isinstance(filename, bytes):
            filename = filename.decode("utf-8", "replace")
        base, ext = os.path.splitext(filename)
        candidate = os.path.join(save_dir, filename).encode("utf-8")
        counter = 1
        # used_names: Pfade ohne Endung der laufenden Downloads, deren Dateien
        # es noch nicht geben muss.
        while os.path.exists(candidate) or os.path.splitext(candidate)[0] in used_names:
            candidate = os.path.join(save_dir, u"%s_%d%s" % (base, counter, ext)).encode("utf-8")
            counter += 1
        self.filepath = candidate

    def start(self):
        self._thread = threading.Thread(target=self._run)
        self._thread.daemon = True
        self._thread.start()

    def cancel(self):
        self._cancelled = True
        # resp.read() blockiert sonst bis zu einem vollen Socket-Timeout
        # (siehe _open_mp4) - durch Schliessen reagiert der blockierende
        # read()-Call sofort mit einer Exception statt erst nach bis zu 35s.
        try:
            if self._resp:
                self._resp.close()
        except Exception:
            pass

    def _download_hls_parallel(self, workers=4):
        """Laedt HLS-Segmente parallel (workers gleichzeitig) und muxiert Audio+Video mit ffmpeg."""
        import threading
        try:
            from urlparse import urljoin
        except ImportError:
            from urllib.parse import urljoin

        try:
            _fetch_opener = build_opener(HTTPSHandler(context=_ssl_context)) if _ssl_context else None
        except Exception:
            _fetch_opener = None

        def fetch(url, retries=4):
            for attempt in range(retries):
                try:
                    r = Request(url)
                    r.add_header("User-Agent", _ORF_USER_AGENT)
                    if _fetch_opener:
                        return _fetch_opener.open(r, timeout=30).read()
                    return urlopen(r, timeout=30).read()
                except Exception as e:
                    if attempt < retries - 1:
                        time.sleep(2 ** attempt)
                    else:
                        raise

        def get_segments(playlist_url):
            data = fetch(playlist_url).decode("utf-8", "ignore")
            return [urljoin(playlist_url, l.strip())
                    for l in data.splitlines()
                    if l.strip() and not l.strip().startswith("#")]

        # Master-Playlist auswerten
        master = fetch(self.url).decode("utf-8", "ignore")
        lines = master.splitlines()
        audio_url, best_bw, best_video_url, best_stream_inf = None, -1, None, None
        i = 0
        while i < len(lines):
            if lines[i].startswith("#EXT-X-STREAM-INF"):
                bw_m = re.search(r"BANDWIDTH=(\d+)", lines[i])
                bw = int(bw_m.group(1)) if bw_m else 0
                for j in range(i + 1, len(lines)):
                    v = lines[j].strip()
                    if v and not v.startswith("#"):
                        if bw > best_bw:
                            best_bw, best_video_url = bw, urljoin(self.url, v)
                            best_stream_inf = lines[i]
                        break
            i += 1

        # Nur den Default-Audio-Track der passenden Gruppe verwenden.
        # ORF hat mehrere Audio-Tracks (Standard, Audiodeskription) — ohne Filterung
        # wird der letzte Eintrag genommen, was die Audiodeskription sein kann.
        audio_group_m = re.search(r'AUDIO="([^"]+)"', best_stream_inf or '')
        audio_group = audio_group_m.group(1) if audio_group_m else None
        for line in lines:
            if line.startswith("#EXT-X-MEDIA") and "TYPE=AUDIO" in line:
                if audio_group and ('GROUP-ID="%s"' % audio_group) not in line:
                    continue
                if "DEFAULT=YES" not in line:
                    continue
                m = re.search(r'URI="([^"]+)"', line)
                if m:
                    audio_url = urljoin(self.url, m.group(1))
        if not best_video_url:
            best_video_url = self.url

        video_segs = get_segments(best_video_url)
        audio_segs = get_segments(audio_url) if audio_url else []
        _log("ORF parallel: %d Video + %d Audio Segmente, %d workers" % (len(video_segs), len(audio_segs), workers))

        # self.filepath als bytes halten (nicht als unicode) - sonst crasht
        # open()/subprocess.Popen() bei Titeln mit Umlauten auf Boxen mit
        # ASCII-Dateisystem-Encoding (sys.getfilesystemencoding() ==
        # 'ANSI_X3.4-1968'), analog zum gleichen Bug in _download_cmaf().
        fp = self.filepath if isinstance(self.filepath, bytes) else self.filepath.encode("utf-8")
        vid_tmp = fp + ".vid.tmp"
        aud_tmp = fp + ".aud.tmp"
        self._total = 0
        self._downloaded = 0
        self._muxing = False
        self._total_segs = len(video_segs) + len(audio_segs)
        self._segs_done = 0

        # Eine Connection pro Worker-Slot, wiederverwendet ueber alle Batches
        # UND ueber Video- und Audio-Download hinweg (meist derselbe Host) -
        # vermeidet den TLS-Handshake pro Segment, siehe Klassen-Docstring.
        keepalive = _KeepAliveFetcher({"User-Agent": _ORF_USER_AGENT})

        def download_batched(segs, out_path):
            with open(out_path, "wb") as f:
                for start in range(0, len(segs), workers):
                    if self._cancelled:
                        return
                    batch = segs[start:start + workers]
                    results = [None] * len(batch)
                    errors = [None]

                    def _worker(url, idx):
                        try:
                            results[idx] = keepalive.fetch(url, idx)
                        except Exception as e:
                            errors[0] = e

                    threads = [threading.Thread(target=_worker, args=(url, idx))
                               for idx, url in enumerate(batch)]
                    for t in threads:
                        t.start()
                    for t in threads:
                        t.join()
                    if errors[0]:
                        raise errors[0]
                    for data in results:
                        if data:
                            f.write(data)
                            self._downloaded += len(data)
                            self._segs_done += 1
                            if self.on_progress:
                                self.on_progress(self._downloaded, 0)

        try:
            download_batched(video_segs, vid_tmp)
            if self._cancelled:
                for p in (vid_tmp,):
                    try: os.remove(p)
                    except Exception: pass
                return

            if audio_segs:
                download_batched(audio_segs, aud_tmp)
                if self._cancelled:
                    for p in (vid_tmp, aud_tmp):
                        try: os.remove(p)
                        except Exception: pass
                    return
                cmd = ["ffmpeg", "-y", "-i", vid_tmp, "-i", aud_tmp,
                       "-c", "copy", "-f", "mpegts", fp]
                self._muxing = True
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                proc.wait()
                self._muxing = False
                for p in (vid_tmp, aud_tmp):
                    try: os.remove(p)
                    except Exception: pass
                if proc.returncode != 0:
                    err = proc.stderr.read()[-300:]
                    raise Exception("ffmpeg Mux Fehler (Code %d): %s" % (proc.returncode, err))
            else:
                os.rename(vid_tmp, fp)
            _log("ORF parallel fertig: %s" % fp)
        finally:
            keepalive.close_all()

    def _download_m3u8(self, opener, url):
        """Laedt HLS-Streams (m3u8) herunter. Erkennt CMAF/fMP4-Manifeste
        (#EXT-X-MAP / #EXT-X-BYTERANGE, z.B. Arte) und laedt sie per
        Byte-Range-Streaming statt sie komplett in den RAM zu lesen - das war
        die Ursache des 'out of memory'-Bugs bei solchen Streams, da fruehere
        Versionen jede Playlist-Zeile als eigene Segment-URL behandelten und
        dieselbe grosse Datei dadurch wiederholt komplett per .read() luden.
        Klassische .ts-Segment-Playlists (z.B. SRF) laufen weiterhin ueber
        den einfachen Segment-Pfad, jetzt aber ebenfalls chunked."""
        req = Request(url)
        req.add_header("User-Agent", _ORF_USER_AGENT)
        req.add_header("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
        req.add_header("Accept-Language", "de-DE,de;q=0.9,en-AT;q=0.8,en;q=0.7")

        resp = opener.open(req, timeout=30)
        manifest = resp.read().decode('utf-8', 'ignore')

        video_url, audio_url = url, None
        if "#EXT-X-STREAM-INF" in manifest:
            video_url, audio_url = _select_hls_variant(manifest, url)
            if not video_url:
                raise Exception("Keine Videosegmente im Stream gefunden")

        video_req = Request(video_url)
        video_req.add_header("User-Agent", _ORF_USER_AGENT)
        video_text = opener.open(video_req, timeout=30).read().decode("utf-8", "ignore")
        video = _parse_hls_media(video_text, video_url)
        if not video["ranges"]:
            raise Exception("Keine Videosegmente im Stream gefunden")

        audio = None
        if audio_url:
            audio_req = Request(audio_url)
            audio_req.add_header("User-Agent", _ORF_USER_AGENT)
            audio_text = opener.open(audio_req, timeout=30).read().decode("utf-8", "ignore")
            audio = _parse_hls_media(audio_text, audio_url)
            if not audio["ranges"]:
                audio = None

        if video["is_fmp4"] or (audio and audio["is_fmp4"]):
            self._download_cmaf(opener, video, audio)
        else:
            self._download_classic_ts(opener, video)

    def _download_cmaf(self, opener, video, audio):
        """CMAF/fMP4-Pfad (Arte & co.): laedt Video/Audio getrennt in
        temporaere Dateien und muxt sie anschliessend verlustfrei per
        ffmpeg -c copy. Zielcontainer ist .mp4 wenn nicht zusaetzlich zu TS
        konvertiert wird (dann sind eingebettete Untertitel moeglich),
        sonst wird direkt als .ts gemuxt."""
        # self.filepath als bytes halten (wie ueberall sonst im Konstruktor),
        # nicht als unicode - sonst crasht open()/subprocess.Popen() bei
        # Titeln mit Umlauten auf Boxen mit ASCII-Dateisystem-Encoding
        # (sys.getfilesystemencoding() == 'ANSI_X3.4-1968'), live bestaetigt.
        fp = self.filepath if isinstance(self.filepath, bytes) else self.filepath.encode("utf-8")
        vid_tmp = fp + ".vid.tmp"
        aud_tmp = (fp + ".aud.tmp") if audio else None
        self._total = video.get("total_bytes", 0) + (audio.get("total_bytes", 0) if audio else 0)
        self._downloaded = 0
        self._muxing = False
        try:
            self._stream_hls_media_to_file(opener, video, vid_tmp)
            if self._cancelled:
                return
            if audio:
                self._stream_hls_media_to_file(opener, audio, aud_tmp)
                if self._cancelled:
                    return

            if get_auto_convert():
                out_path = fp
                mux_args = ["-f", "mpegts"]
            else:
                out_path = self._switch_filepath_ext(".mp4")
                mux_args = ["-movflags", "+faststart"]

            cmd = ["ffmpeg", "-y", "-i", vid_tmp]
            if audio:
                cmd += ["-i", aud_tmp]
            cmd += ["-c", "copy"] + mux_args + [out_path]
            self._muxing = True
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            _out, err = proc.communicate()
            self._muxing = False
            if proc.returncode != 0 or not os.path.exists(out_path):
                try:
                    if os.path.exists(out_path):
                        os.remove(out_path)
                except Exception:
                    pass
                err_tail = (err or b"").decode("utf-8", "replace").strip()
                err_tail = "\n".join(err_tail.splitlines()[-5:])
                raise Exception("ffmpeg Mux Fehler (Code %d): %s" % (proc.returncode, err_tail))
        finally:
            self._muxing = False
            for p in (vid_tmp, aud_tmp):
                if p:
                    try:
                        os.remove(p)
                    except Exception:
                        pass

    def _stream_hls_media_to_file(self, opener, media, out_path):
        """Schreibt eine komplette HLS-Media-Playlist (Video ODER Audio)
        nach out_path. Zeigen alle Byte-Ranges lueckenlos auf dieselbe Datei
        (contiguous_single, der Arte-Normalfall), reicht ein einziger
        Streaming-Request fuer die komplette Datei; sonst wird Segment/Range
        fuer Segment/Range nacheinander in dieselbe offene Datei gestreamt."""
        with open(out_path, "wb") as f:
            if media["contiguous_single"]:
                self._stream_range_to_file(opener, media["single_url"], f, 0, media["total_bytes"])
                return
            for (seg_url, start, length) in media["ranges"]:
                if self._cancelled:
                    return
                if start is not None and length is not None:
                    self._stream_range_to_file(opener, seg_url, f, start, length)
                else:
                    self._stream_full_to_file(opener, seg_url, f)

    def _stream_range_to_file(self, opener, url, f, start, length):
        """Schreibt exakt `length` Bytes ab Byte-Offset `start` von `url` in
        die bereits offene Datei `f`, in CHUNK_SIZE-Bloecken statt mit einem
        einzigen .read()-Aufruf (genau das war die 'out of memory'-Ursache
        bei grossen zusammenhaengenden CMAF-Dateien). Haengt bei einem
        Lese-Timeout oder vorzeitigem Verbindungsende per Range automatisch
        dort wieder an, wo abgebrochen wurde - analog zum bestehenden
        MP4-Downloadpfad in _run()."""
        end = start + length - 1
        pos = start
        attempts = 0
        resp = None
        try:
            while pos <= end:
                if self._cancelled:
                    return
                if resp is None:
                    req = Request(url)
                    req.add_header("User-Agent", _ORF_USER_AGENT)
                    req.add_header("Range", "bytes=%d-%d" % (pos, end))
                    resp = opener.open(req, timeout=35)
                    self._resp = resp
                try:
                    chunk = resp.read(min(self.CHUNK_SIZE, end - pos + 1))
                except Exception as e:
                    if self._cancelled:
                        return
                    if "timed out" not in str(e).lower():
                        raise
                    chunk = None
                if chunk:
                    f.write(chunk)
                    pos += len(chunk)
                    self._downloaded += len(chunk)
                    if self.on_progress:
                        self.on_progress(self._downloaded, self._total)
                    continue
                attempts += 1
                if attempts > 5:
                    raise Exception("Verbindung wiederholt abgebrochen (%s)" % url)
                try:
                    resp.close()
                except Exception:
                    pass
                resp = None
                time.sleep(1)
        finally:
            try:
                if resp:
                    resp.close()
            except Exception:
                pass
            self._resp = None

    def _stream_full_to_file(self, opener, url, f):
        """Laedt eine komplette Antwort (kein bekannter Byte-Range, z.B. ein
        klassisches .ts-Segment ohne BYTERANGE) in CHUNK_SIZE-Bloecken in die
        bereits offene Datei `f`."""
        req = Request(url)
        req.add_header("User-Agent", _ORF_USER_AGENT)
        resp = opener.open(req, timeout=30)
        self._resp = resp
        try:
            while not self._cancelled:
                chunk = resp.read(self.CHUNK_SIZE)
                if not chunk:
                    break
                f.write(chunk)
                self._downloaded += len(chunk)
                if self.on_progress:
                    self.on_progress(self._downloaded, self._total)
        finally:
            try:
                resp.close()
            except Exception:
                pass
            self._resp = None

    def _download_classic_ts(self, opener, video):
        """Klassischer Segment-HLS-Pfad ohne CMAF/Byte-Range (z.B. SRF): haengt
        alle .ts-Segmente aneinander, jetzt chunked statt mit einem einzigen
        .read() pro Segment."""
        self._total = 0
        self._downloaded = 0
        with open(self.filepath, "wb") as f:
            for (seg_url, _start, _length) in video["ranges"]:
                if self._cancelled:
                    break
                self._stream_full_to_file(opener, seg_url, f)

    def _switch_filepath_ext(self, new_ext):
        """Stellt self.filepath (von _make_filename zunaechst immer auf .ts
        gesetzt, siehe dort) auf eine andere Endung um, inkl. derselben
        _1/_2-Kollisionspruefung wie im Konstruktor. Gibt den neuen Pfad als
        bytes zurueck (konsistent mit self.filepath/fp, siehe _download_cmaf
        - fuer die direkte Verwendung in open()/subprocess.Popen())."""
        cur = self.filepath.decode("utf-8", "replace") if isinstance(self.filepath, bytes) else self.filepath
        base = os.path.splitext(cur)[0]
        candidate = base + new_ext
        counter = 1
        while os.path.exists(candidate.encode("utf-8")):
            candidate = u"%s_%d%s" % (base, counter, new_ext)
            counter += 1
        self.filepath = candidate.encode("utf-8")
        return self.filepath

    def _run(self):
        try:
            _log("Start: %s" % self.title)
            save_dir = get_save_dir()
            save_dir_b = save_dir if isinstance(save_dir, bytes) else save_dir.encode("utf-8")
            if not os.path.exists(save_dir_b):
                os.makedirs(save_dir_b)

            handlers = [KeepHeadersRedirectHandler()]
            if _ssl_context:
                handlers.append(HTTPSHandler(context=_ssl_context))
            opener = build_opener(*handlers)
            
            is_m3u8 = self.url.split("?")[0].lower().endswith((".m3u8", ".m3u"))
            
            if is_m3u8 and "apasfiis.sf.apa.at" in self.url:
                # ORF HLS: parallele Segment-Downloads (umgeht CDN-Drosselung pro Verbindung)
                self._download_hls_parallel(workers=4)
            elif is_m3u8:
                self._download_m3u8(opener, self.url)
            else:
                # Standard MP4-Download
                def _open_mp4(offset):
                    req = Request(self.url)
                    req.add_header("User-Agent", _ORF_USER_AGENT)
                    req.add_header("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")
                    req.add_header("Accept-Language", "de-DE,de;q=0.9,en-AT;q=0.8,en;q=0.7")
                    if offset:
                        req.add_header("Range", "bytes=%d-" % offset)
                    # Kurzer Timeout statt 30s: gilt in urllib2/urllib.request fuer die
                    # gesamte Socket-Lebensdauer, nicht nur den Verbindungsaufbau -
                    # jeder read()-Call unten respektiert ihn also auch. Ohne das kann
                    # ein einzelner read()-Call bei einer traegen Quelle minutenlang
                    # blockieren, wodurch cancel() (nur ein kooperatives Flag, geprueft
                    # zwischen zwei read()-Aufrufen) entsprechend lange nicht greift.
                    return opener.open(req, timeout=35)

                resp = _open_mp4(0)
                self._resp = resp

                total = 0
                try:
                    length = resp.headers.get("Content-Length") or resp.info().get("Content-Length")
                    if length:
                        total = int(length)
                except Exception:
                    pass

                downloaded = 0
                reconnects = 0
                reconnect_pos = 0
                MAX_RECONNECTS = 5
                with open(self.filepath, "wb", 1024 * 1024) as f:
                    while not self._cancelled:
                        reconnect_msg = None
                        try:
                            chunk = resp.read(self.CHUNK_SIZE)
                        except Exception as e:
                            if self._cancelled:
                                # cancel() hat resp.close() aufgerufen, um den
                                # blockierenden read() sofort zu unterbrechen -
                                # die resultierende Exception ist erwartet und
                                # kein Fehler, einfach saubere Schleife verlassen.
                                break
                            # Bei HTTPS landet ein Read-Timeout je nach Python-/SSL-
                            # Version als socket.timeout ODER als ssl.SSLError -
                            # ssl.SSLError ist KEIN Subtyp von socket.timeout, daher
                            # hier ueber die Meldung statt die exakte Klasse pruefen.
                            if "timed out" not in str(e).lower():
                                raise
                            # Nach einem Read-Timeout darf auf demselben Socket NICHT
                            # weitergelesen werden: die im abgebrochenen read() schon
                            # empfangenen Bytes gehen verloren (Python 2: interner Puffer
                            # von socket._fileobject), der Datenstrom waere dann um eine
                            # Luecke verschoben und die Datei still beschaedigt. Daher
                            # sofort neu verbinden und per Range ab der tatsaechlich
                            # geschriebenen Position weiterladen.
                            reconnect_msg = "Verbindung abgebrochen (keine Daten mehr empfangen)"
                        else:
                            if not chunk:
                                if not (total and downloaded < total):
                                    break
                                # Server hat die Verbindung vorzeitig sauber geschlossen,
                                # obwohl laut Content-Length noch Daten fehlen - nicht
                                # als fertig werten, sondern per Range fortsetzen.
                                reconnect_msg = "Download unvollstaendig (Verbindung vorzeitig beendet)"
                        if reconnect_msg:
                            try:
                                resp.close()
                            except Exception:
                                pass
                            new_resp = None
                            while new_resp is None and not self._cancelled:
                                if reconnects >= MAX_RECONNECTS:
                                    raise Exception(reconnect_msg)
                                reconnects += 1
                                _log("Download-Reconnect %d/%d ab Byte %d: %s" % (reconnects, MAX_RECONNECTS, downloaded, self.title))
                                time.sleep(1)
                                if self._cancelled:
                                    break
                                try:
                                    new_resp = _open_mp4(downloaded)
                                except Exception:
                                    new_resp = None
                            if self._cancelled:
                                break
                            reconnect_pos = downloaded
                            resp = new_resp
                            self._resp = resp
                            if resp.getcode() != 206:
                                # Server ignoriert Range und liefert die Datei komplett
                                # von vorne - Datei entsprechend zuruecksetzen.
                                f.seek(0)
                                f.truncate()
                                downloaded = 0
                                reconnect_pos = 0
                            continue
                        if reconnects and downloaded - reconnect_pos >= 4 * 1024 * 1024:
                            # Verbindung laeuft wieder stabil - Versuche zuruecksetzen,
                            # damit gelegentliche Aussetzer nicht aufsummiert werden.
                            reconnects = 0
                        f.write(chunk)
                        downloaded += len(chunk)
                        self._downloaded = downloaded
                        self._total      = total
                        if self.on_progress:
                            self.on_progress(downloaded, total)
                # Nach erfolgreichem Abschluss blieb die Verbindung zum CDN
                # bisher offen (geschlossen wurde bisher nur im Reconnect-Fall) -
                # sie haengt sonst noch waehrend der nachfolgenden ffmpeg-
                # Konvertierung in _run()'s Stack-Frame herum, bis Python sie
                # irgendwann per Garbage-Collection einsammelt.
                try:
                    resp.close()
                except Exception:
                    pass
                self._resp = None

            if self._cancelled:
                try:
                    os.remove(self.filepath)
                except Exception:
                    pass
                _log("Abgebrochen: %s" % self.title)
                if self.on_error:
                    self.on_error("Abgebrochen")
            else:
                extra_info = get_download_extra_info()
                if extra_info in ("txt", "both"):
                    write_info_txt(self.filepath, self.title, self.description, self.duration, self.topic)
                if extra_info in ("meta", "both"):
                    write_meta(self.filepath, self.title, self.description, self.duration)
                if self.subtitle_url and get_subtitle_mode() != "off":
                    mode = get_subtitle_mode()
                    srt_text = _fetch_subtitle_srt(self.subtitle_url)
                    if not srt_text:
                        _log("Untertitel: kein verwertbares Ergebnis von %s" % self.subtitle_url)
                    elif mode == "embed":
                        # mov_text ist ein reines MP4-Feature - bei aktiver Auto-TS-
                        # Konvertierung wuerde die Spur beim Remux ohnehin verworfen,
                        # und ein klassischer .ts-HLS-Download (z.B. ORF/SRF) bleibt
                        # auch ohne TS-Konvertierung eine .ts-Datei (siehe
                        # _download_classic_ts) - in beiden Faellen den Mux-Versuch
                        # erst gar nicht starten, sondern direkt die .srt schreiben.
                        if get_auto_convert() or not self.filepath.lower().endswith(b".mp4"):
                            _log("Untertitel: Mux uebersprungen (kein MP4-Ziel), schreibe .srt als Ersatz")
                            _write_sidecar_srt(self.filepath, srt_text)
                        else:
                            _log("Untertitel: muxe in %s" % self.filepath)
                            self._subtitle_muxing = True
                            ok = mux_subtitle_into_mp4(self.filepath, srt_text)
                            self._subtitle_muxing = False
                            if ok:
                                _log("Untertitel: erfolgreich eingebettet")
                            else:
                                _log("Untertitel: Mux fehlgeschlagen, schreibe .srt als Ersatz")
                                _write_sidecar_srt(self.filepath, srt_text)
                    elif mode == "sidecar":
                        _write_sidecar_srt(self.filepath, srt_text)
                _log("Fertig: %s" % self.title)
                if self.on_done:
                    try:
                        self.on_done(self.filepath)
                    except Exception as e:
                        # Sonst wuerde unten die fertige Datei geloescht
                        _log("Fehler nach dem Download: %r" % e)

        except Exception as e:
            _log("Fehler: %s — %s" % (self.title, str(e)))
            try:
                if os.path.exists(self.filepath):
                    os.remove(self.filepath)
            except Exception:
                pass
            if self.on_error:
                self.on_error(str(e))
