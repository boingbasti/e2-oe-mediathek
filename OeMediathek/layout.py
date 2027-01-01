# -*- coding: utf-8 -*-
# layout.py
# Skalierung der Skins, Bild der Sendung und MiniTV neben den Listen

import os
import re

from enigma import ePicLoad, ePoint, eSize, eTimer, getDesktop, gPixmapPtr

try:
    from Components.Pixmap import Pixmap
except ImportError:
    Pixmap = None

from cover import cover_helper
from downloader import get_live_tv_background, get_option

try:
    _desktop = getDesktop(0).size()
    _WIDTH, _HEIGHT = _desktop.width(), _desktop.height()
except Exception:
    _WIDTH, _HEIGHT = 1920, 1080

# Die Skins sind fuer 1920x1080 oder 1280x720 gebaut. Andere Groessen (z.B.
# WQHD) werden von dort aus hochgerechnet, bei HD und FHD aendert sich nichts.
_BASE = (1920, 1080) if _WIDTH > 1280 else (1280, 720)

_PICTURE_FILE = "/tmp/OeMediathek/picture.jpg"

# Rechte Seite der Listen in 1920x1080, Schluessel: (Bild, MiniTV)
# Werte: (Bild, Text, MiniTV), jeweils (x, y, Breite, Hoehe) ab Textfeld-Ecke
_PANELS = {
    (True, False): ((0, 0, 670, 377), (0, 395, 670, 345), None),
    (False, True): (None, (0, 0, 670, 345), (0, 363, 670, 377)),
    (True, True): ((111, 0, 448, 252), (0, 262, 670, 216), (111, 488, 448, 252)),
}


def scale_skin(skin):
    """Gibt bei anderen Groessen als HD/FHD das Raster des Skins an, das Image
    rechnet die Widgets dann selbst um."""
    if (_WIDTH, _HEIGHT) == _BASE:
        return skin
    return skin.replace("<screen ", '<screen resolution="%d,%d" ' % _BASE, 1)


def scale_point(x, y):
    return ePoint(x * _WIDTH // _BASE[0], y * _HEIGHT // _BASE[1])


def scale_size(width, height):
    return eSize(width * _WIDTH // _BASE[0], height * _HEIGHT // _BASE[1])


def show_list_pictures():
    return Pixmap is not None and get_option("list_pictures")


def panel_skin(skin, text_widget, picture=False):
    """Macht neben der Liste Platz fuer Bild und MiniTV, je nach Einstellung."""
    mini_tv = get_option("mini_tv") and get_live_tv_background()
    panel = _PANELS.get((picture, mini_tv))
    if not panel:
        return skin
    is_fhd = _BASE[0] == 1920
    start = skin.index('<widget name="%s"' % text_widget)
    end = skin.index("/>", start) + 2
    widget = skin[start:end]
    left, top = [int(val) for val in re.search(r'position="(\d+),(\d+)"', widget).groups()]

    def _place(area):
        x, y, width, height = [val if is_fhd else val * 2 // 3 for val in area]
        return 'position="%d,%d" size="%d,%d"' % (left + x, top + y, width, height)

    picture_area, text_area, mini_tv_area = panel
    widget = re.sub(r'position="[^"]*"\s+size="[^"]*"', _place(text_area), widget, count=1)
    if picture_area and mini_tv_area:
        # Fuer den Text bleibt wenig Platz
        widget = re.sub(r'font="Regular;\d+"', 'font="Regular;%d"' % (26 if is_fhd else 18), widget, count=1)
    if picture_area:
        widget += '<widget name="picture" %s zPosition="1"/>' % _place(picture_area)
    if mini_tv_area:
        widget += '<widget source="session.VideoPicture" render="Pig" %s backgroundColor="#FF000000" zPosition="3"/>' % _place(mini_tv_area)
    return skin[:start] + widget + skin[end:]


class ListPictureMixin(object):
    """Bild der ausgewaehlten Sendung neben der Liste, auch fuer LCD4linux."""

    def _picture_init(self):
        self._picture_entry   = None
        self._picture_request = None
        self._picture_enabled = show_list_pictures()
        if Pixmap is not None:
            self["picture"] = Pixmap()
        self._picture_timer = eTimer()
        self._picture_timer.callback.append(self._picture_load)
        # Der Player entfernt beim Schliessen die Datei fuer LCD4linux
        self.onExecBegin.append(self._picture_reload)
        self.onClose.append(self._picture_close)

    def _picture_close(self):
        self._picture_timer.stop()
        cover_helper.stop(self._picture_request)
        self._picture_request = self._picture_entry = None

    def _picture_select(self, website, channel):
        if not self._picture_enabled:
            return
        entry = (website, channel)
        if entry != self._picture_entry:
            self._picture_entry = entry
            self["picture"].hide()
            self._picture_timer.start(400, True)  # nicht fuer jeden Eintrag beim Blaettern

    def _picture_clear(self):
        if self._picture_entry:
            self._picture_close()
            self["picture"].hide()

    def _picture_reload(self):
        if self._picture_entry:
            self._picture_timer.start(400, True)

    def _picture_load(self):
        if self._picture_entry and self.execing:
            website, channel = self._picture_entry
            self._picture_request = cover_helper.start(website, channel, self._picture_loaded)

    def _picture_loaded(self, data, request):
        if request is not self._picture_request or not self._picture_entry:
            return
        widget = self["picture"].instance
        if not widget:
            return
        picture_dir = os.path.dirname(_PICTURE_FILE)
        if not os.path.isdir(picture_dir):
            os.makedirs(picture_dir)
        with open(_PICTURE_FILE, "wb") as f:
            f.write(data)
        size = widget.size()
        loader = ePicLoad()
        loader.setPara((size.width(), size.height(), 1, 1, False, 1, "#FF000000"))
        if loader.startDecode(_PICTURE_FILE, 0, 0, False) != 0:
            return
        picture = loader.getData()
        if picture is not None:
            widget.setPixmap(gPixmapPtr())
            widget.setPixmap(picture)
            self["picture"].show()
