# -*- coding: utf-8 -*-
# cover.py
# Bild der Sendung: fuer die Listen, fuer LCD4linux und neben Downloads

import glob
import io
import os
import re
import threading
from collections import OrderedDict

# Python 2/3 Kompatibilitaet
try:
    from urllib2 import urlopen, Request
    from urllib import quote
    from urlparse import urljoin
except ImportError:
    from urllib.request import urlopen, Request
    from urllib.parse import quote, urljoin

try:
    import ssl
    _ssl_context = ssl._create_unverified_context()
except Exception:
    _ssl_context = None

from downloader import _log, get_option, load_settings, save_settings

# Fester Pfad, LCD4linux zeigt diese Datei waehrend der Wiedergabe an
COVER_FILE = "/tmp/cover/bild.jpg"

_LOGO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logos")
_LOGO_ALIASES = {"daserste": "ard", "info": "zdfinfo", "neo": "zdfneo", "rbtv": "radiobremen", "sportschau": "ard", "meinefavoriten": "favorites"}
_MAX_WIDTH   = 768
_PAGE_LIMIT  = 1536 * 1024
_IMAGE_LIMIT = 10 * 1024 * 1024
_CHUNK_SIZE  = 64 * 1024
_TIMEOUT     = 10
_CACHE_SIZE  = 20


def _u(val):
    """Unicode-String in Python 2 und 3."""
    if isinstance(val, bytes):
        return val.decode("utf-8", "replace")
    return val or u""


def get_cover_enabled():
    return load_settings().get("lcd4linux_cover", True)


def set_cover_enabled(enabled):
    s = load_settings()
    s["lcd4linux_cover"] = bool(enabled)
    save_settings(s)


def _remove_file(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception as e:
        _log("Cover: %r" % e)


def _open_url(url):
    url = _u(url)
    if not url.startswith((u"http://", u"https://")):
        raise ValueError("keine Webadresse: %r" % url[:80])
    url = quote(url.encode("utf-8"), safe="%/:=&?~#+!$,;'@()*[]|")
    req = Request(url)
    req.add_header("User-Agent", "Mozilla/5.0")
    return urlopen(req, timeout=_TIMEOUT, context=_ssl_context) if _ssl_context else urlopen(req, timeout=_TIMEOUT)


def _read_image(url):
    resp = _open_url(url)
    try:
        data = resp.read(_IMAGE_LIMIT + 1)
    finally:
        resp.close()
    if len(data) > _IMAGE_LIMIT:
        raise ValueError("Bild zu gross")
    return data


def _parse_image_url(text):
    tag = re.search(r"<meta\b[^>]*\b(?:property|name)=[\"']og:image[\"'][^>]*>", text, re.IGNORECASE)
    if not tag:
        return ""
    content = re.search(r"\bcontent=(?:\"([^\"]+)\"|'([^']+)')", tag.group(0), re.IGNORECASE)
    if not content:
        return ""
    url = (content.group(1) or content.group(2)).strip()
    for entity in ("&amp;", "&#38;", "&#x26;"):
        url = url.replace(entity, "&")
    # Phoenix liefert teils Seiten mit einer nicht ausgefuellten Vorlage
    return "" if "{{" in url else url


def _find_image_url(website):
    """Liest die Seite nur so weit, bis das og:image gefunden ist."""
    page = bytes()
    image_url = ""
    resp = _open_url(website)
    try:
        while not image_url and len(page) < _PAGE_LIMIT:
            chunk = resp.read(_CHUNK_SIZE)
            if not chunk:
                break
            # Das Tag kann auf zwei Bloecke verteilt sein
            start = max(0, len(page) - 4096)
            page += chunk
            image_url = _parse_image_url(page[start:].decode("utf-8", "replace"))
        base = _u(resp.geturl())
    finally:
        resp.close()
    if not image_url:
        raise ValueError("kein Bild auf der Seite")
    return urljoin(base, image_url)


def _fetch_image(website):
    image_url = _find_image_url(website)
    # Das ZDF schickt in voller Groesse PNG-Dateien mit mehreren MB
    small_url = image_url.replace("1920x1080", "1280x720")
    try:
        return _read_image(small_url)
    except Exception:
        if small_url == image_url:
            raise
    return _read_image(image_url)


def _find_logo(channel):
    name = re.sub(r"[^a-z0-9]", "", _u(channel).lower())
    for alias, logo in _LOGO_ALIASES.items():
        if name.startswith(alias):
            name = logo
    logos = {}
    for path in glob.glob(os.path.join(_LOGO_DIR, "*.png")):
        logos[os.path.splitext(os.path.basename(path))[0].replace("_", "")] = path
    matches = [key for key in logos if name.startswith(key)]
    return logos[max(matches, key=len)] if matches else os.path.join(_LOGO_DIR, "alle.png")


def _to_jpeg(data, logo=False):
    """Verkleinert das Bild. Ohne PIL wird es unveraendert benutzt - LCD4linux
    braucht PIL selbst, ohne LCD4linux kann es fehlen."""
    try:
        from PIL import Image
    except ImportError:
        return data
    resample = getattr(Image, "LANCZOS", None) or getattr(Image, "ANTIALIAS", 1)
    image = Image.open(io.BytesIO(data))
    image.draft("RGB", (_MAX_WIDTH, _MAX_WIDTH))
    image = image.convert("RGBA")
    image.thumbnail((_MAX_WIDTH, _MAX_WIDTH), resample)
    if logo:
        # Die Logos sind klein und 5:3, auf ein 16:9-Bild in ihrer Randfarbe setzen
        width, height = _MAX_WIDTH, _MAX_WIDTH * 9 // 16
        r, g, b, a = image.getpixel((0, 0))
        image = image.resize((image.size[0] * height // image.size[1], height), resample)
        cover = Image.new("RGB", (width, height), (r * a // 255, g * a // 255, b * a // 255))
        cover.paste(image, ((width - image.size[0]) // 2, 0), image)
    else:
        cover = Image.new("RGB", image.size)
        cover.paste(image, (0, 0), image)
    output = io.BytesIO()
    cover.save(output, "JPEG", quality=85)
    return output.getvalue()


class CoverHelper(object):

    def __init__(self):
        self._lock    = threading.Lock()
        self._request = None
        self._saved   = False
        self._cache   = OrderedDict()

    def start(self, website="", channel="", callback=None):
        """Laedt das Bild der Sendungsseite, ohne Seite das Senderlogo. Blockiert
        nicht. callback bekommt Bilddaten und die zurueckgegebene Anfrage im
        GUI-Thread. Die alte Datei bleibt stehen, bis das neue Bild da ist."""
        request = object()
        if callback or get_cover_enabled():
            with self._lock:
                self._request = request
            t = threading.Thread(target=self._load, args=(request, website, channel, callback))
            t.daemon = True
            t.start()
        return request

    def stop(self, request):
        """Entfernt die Datei, ausser ein anderer Screen hat inzwischen uebernommen."""
        with self._lock:
            if request is not None and request is self._request:
                self._request = None
                if self._saved:
                    self._saved = False
                    _remove_file(COVER_FILE)

    def _load(self, request, website, channel, callback):
        data = None
        if website:
            try:
                data = self._load_website(website)
            except Exception as e:
                # Auch kaputte Seiten und Bilder, dann wird das Logo benutzt
                _log("Cover: %r: %r" % (website, e))
        if data is None:
            try:
                with open(_find_logo(channel), "rb") as f:
                    data = _to_jpeg(f.read(), logo=True)
            except Exception as e:
                _log("Cover: Logo fuer %r: %r" % (channel, e))
        if not data:
            return
        if get_cover_enabled():
            self._save(request, data)
        if callback:
            from twisted.internet import reactor
            reactor.callFromThread(callback, data, request)

    def _load_website(self, website):
        with self._lock:
            data = self._cache.pop(website, None)
        if data is None:
            data = _to_jpeg(_fetch_image(website))
        with self._lock:
            self._cache[website] = data  # das neueste am Ende
            while len(self._cache) > _CACHE_SIZE:
                self._cache.popitem(last=False)
        return data

    def _save(self, request, data):
        temp_file = COVER_FILE + ".tmp"
        with self._lock:
            # Der Player kann inzwischen zu sein oder einen anderen Sender zeigen
            if request is not self._request:
                return
            try:
                cover_dir = os.path.dirname(COVER_FILE)
                if not os.path.isdir(cover_dir):
                    os.makedirs(cover_dir)
                with open(temp_file, "wb") as f:
                    f.write(data)
                self._saved = True
                # In einem Schritt, damit LCD4linux nie ein halbes Bild liest
                os.rename(temp_file, COVER_FILE)
            except Exception as e:
                _log("Cover: %r" % e)
                _remove_file(temp_file)

    def save_for_download(self, filepath, website):
        """Speichert das Bild neben einen Download. Blockiert, nur fuer den Download-Thread."""
        if not website or not get_option("download_picture"):
            return
        try:
            data = self._load_website(website)
            with open(os.path.splitext(filepath)[0] + ".jpg", "wb") as f:
                f.write(data)
        except Exception as e:
            # Ein Download ohne Bild ist trotzdem vollstaendig
            _log("Cover: %r: %r" % (website, e))


cover_helper = CoverHelper()
