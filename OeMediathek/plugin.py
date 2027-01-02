# -*- coding: utf-8 -*-
# plugin.py

import io
import os
import threading
import time

try:
    import traceback
    def _fmt_exc():
        return traceback.format_exc()
except ImportError:
    def _fmt_exc():
        return "(traceback nicht verfügbar)"

from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from enigma import eTimer, ePoint, getDesktop, eServiceReference

try:
    from Components.Pixmap import Pixmap as _Pixmap
except ImportError:
    _Pixmap = None

try:
    from Tools.LoadPixmap import LoadPixmap as _LoadPixmap
except ImportError:
    _LoadPixmap = None

from mediathek import (
    get_all_highlights,
    get_ard_highlights,
    get_zdf_highlights,
    get_arte_highlights,
    get_3sat_highlights,
    get_ndr_highlights,
    get_wdr_highlights,
    get_br_highlights,
    get_mdr_highlights,
    get_hr_highlights,
    get_swr_highlights,
    get_rbb_highlights,
    get_sr_highlights,
    get_zdfinfo_highlights,
    get_zdfneo_highlights,
    get_kika_highlights,
    get_phoenix_highlights,
    get_radio_bremen_highlights,
    get_funk_highlights,
    get_ard_alpha_highlights,
    get_one_highlights,
    get_tagesschau24_highlights,
    get_dw_highlights,
    get_orf_highlights,
    get_srf_highlights,
    get_movies,
    get_series,
    get_documentaries,
    get_history,
    add_to_history,
    remove_from_history,
    clear_history,
    get_favorites,
    add_favorite,
    remove_favorite,
    is_favorite,
    _channel_display_name,
    reorder_favorites,
    is_watched,
    toggle_watched,
    is_episode_favorite,
    add_episode_favorite,
    remove_episode_favorite,
    get_episode_favorites,
    _mvw_query,
    get_topics,
    load_search_history,
    save_search_history,
    get_zdf_uhd_shows,
    get_zdf_uhd_topic_episodes,
    get_zdf_uhd_static_topics,
    get_zdf_uhd_static_episodes,
    get_zdf_uhd_topic_quality,
    sort_zdf_uhd_shows_by_date,
    get_zdf_uhd_no_hdr_topics,
    get_zdf_uhd_static_count,
    refresh_uhd_static,
    uhd_url_candidate,
    uhd_url_candidates,
    resolve_uhd_url,
    resolve_uhd_url_via_document_api,
)
from player import play_stream_async, black_background_ref, _self_heal_all_serviceapp_backups, lcd_menu_summary_class
from downloader import Downloader, get_save_dir, set_save_dir, get_content_length, format_size, get_auto_convert, set_auto_convert, convert_mp4_to_ts, get_tile_wrap_lr, set_tile_wrap_lr, get_serviceapp_autoconfigure, set_serviceapp_autoconfigure, get_debug_logging, set_debug_logging, get_force_exteplayer, set_force_exteplayer, get_download_quality, set_download_quality, get_download_quality_label, get_stream_quality, set_stream_quality, get_stream_quality_label, get_download_extra_info, set_download_extra_info, get_download_extra_info_label, get_live_tv_background, set_live_tv_background, get_download_subfolder, set_download_subfolder, get_lcd_icon_mode, set_lcd_icon_mode, get_lcd_icon_mode_label, get_subtitle_mode, set_subtitle_mode, get_subtitle_mode_label, get_option, toggle_option, get_parallel_downloads, set_parallel_downloads, get_parallel_downloads_label
from download_manager import OeMediathekDownloadManagerScreen
from cover import cover_helper, get_cover_enabled, set_cover_enabled
from filters import FILTERS, get_active_filter_text, get_filter_text, get_filter_value, is_filter_active, set_filter_value
from layout import ListPictureMixin, panel_skin, scale_point, scale_size, scale_skin, show_list_pictures
from Screens.MessageBox import MessageBox as _MessageBox  # für Download-Notification

LOGO_DIR = os.path.join(os.path.dirname(__file__), "logos")


_notify_title_timers = []
_restore_live_timers = []
_TMP_DIR = "/tmp/OeMediathek"
LOG_FILE = _TMP_DIR + "/oemediathek.log"
PAGE_SIZE = 100
AZ_PAGE_SIZE = 100

_AZ_CH_MAP = {
    "ARD Mediathek": "ARD", "ZDF Mediathek": "ZDF", "Arte": "ARTE.DE",
    "3sat": "3Sat", "NDR Mediathek": "NDR", "WDR Mediathek": "WDR",
    "BR Mediathek": "BR", "MDR Mediathek": "MDR", "HR Mediathek": "HR",
    "SWR Mediathek": "SWR", "rbb Mediathek": "RBB", "SR Mediathek": "SR",
    "ZDF Info": "ZDFinfo", "ZDF Neo": "ZDFneo", "KiKA": "KiKA",
    "Phoenix": "PHOENIX", "Radio Bremen": "rbtv", "funk": "Funk.net",
    "ARD alpha": "ARD-alpha", "ONE": "ONE", "tagesschau24": "tagesschau24",
    "DW": "DW", "ORF": "ORF", "SRF": "SRF",
}

try:
    import xml.etree.ElementTree as _ET
    _meta = _ET.parse(os.path.join(os.path.dirname(__file__), "meta.xml"))
    PLUGIN_VERSION = _meta.findtext("version") or "?"
except Exception:
    PLUGIN_VERSION = "?"


# Download-Queue: laufende Downloader, wartende Items, ausstehende Benachrichtigung
_active_downloads   = []    # laufende Downloader, der aelteste zuerst
_dl_lock            = threading.RLock()  # die Downloads melden sich aus eigenen Threads
_download_queue     = []    # Liste von {"title": ..., "url": ..., "topic": ..., "description": ..., "duration": ...}
_bg_download_result = None  # None | "ok" | "cancelled" | "err:<meldung>"
_user_cancelled_all = False  # True wenn "Alle abbrechen" gedrückt wurde

MAX_QUEUE_RETRIES   = 3     # max. Wiederholungen bei temporaeren Fehlern (Timeout, 5xx, ...)
_failed_downloads   = []    # Liste von (titel, kurzgrund) fuer den aktuellen Queue-Durchlauf
_succeeded_downloads = 0    # Anzahl erfolgreich abgeschlossener Downloads im aktuellen Durchlauf

# True solange der OeMediathek Haupt-Screen geöffnet ist
_plugin_open = False

# Auflösungs-Weiche: True = FHD (1920×1080), False = HD (1280×720)
try:
    IS_FHD = getDesktop(0).size().width() > 1280
except Exception:
    IS_FHD = True


def _log(msg):
    if not get_debug_logging():
        return
    import time as _time
    line = "[OeMediathek %s] %s" % (_time.strftime("%H:%M:%S", _time.localtime()), str(msg))
    print(line)
    try:
        if not os.path.isdir(_TMP_DIR):
            os.makedirs(_TMP_DIR)
        with open(LOG_FILE, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _b(val):
    """Gibt val als Byte-String zurück (Python 2 / Enigma2)."""
    if isinstance(val, bytes):
        return val
    try:
        return val.encode("utf-8")
    except Exception:
        return str(val)


LIVE_EVENT_GROUPS = [
    # (Gruppenname, [(Anzeigename, Stream-URL), ...])
    ("Arte Concert", [
        ("Arte Concert 1",            "https://arteconcerthls.akamaized.net/hls/live/2025494/channel01/master.m3u8"),
        ("Arte Concert 2",            "https://arteconcerthls.akamaized.net/hls/live/2025495/channel02/master.m3u8"),
        ("Arte Concert 3",            "https://arteconcerthls.akamaized.net/hls/live/2025496/channel03/master.m3u8"),
        ("Arte Concert 4",            "https://arteconcerthls.akamaized.net/hls/live/2025497/channel04/master.m3u8"),
        ("Arte Concert 5",            "https://arteconcerthls.akamaized.net/hls/live/2025498/channel05/master.m3u8"),
        ("Arte Concert 6",            "https://arteconcerthls.akamaized.net/hls/live/2025499/channel06/master.m3u8"),
    ]),
    ("ARD / Sportschau", [
        ("ARD Event 1 (weltweit)",    "https://ardevent1.akamaized.net/hls/live/681511/wdr_msl4_ardevent1/master.m3u8"),
        ("ARD Event 2 (DE)",          "https://ardevent2.akamaized.net/hls/live/681512/wdr_msl4_ardevent2/master.m3u8"),
        ("Sportschau Event 1",        "http://sportschau-event.ard-mcdn.de/sportschau/event01/hls/de/master.m3u8"),
        ("Sportschau Event 2",        "http://sportschau-event.ard-mcdn.de/sportschau/event02/hls/de/master.m3u8"),
        ("Sportschau Event 3",        "http://sportschau-event.ard-mcdn.de/sportschau/event03/hls/de/master.m3u8"),
        ("Sportschau Event 4",        "http://sportschau-event.ard-mcdn.de/sportschau/event04/hls/de/master.m3u8"),
        ("Sportschau Event 5",        "http://sportschau-event.ard-mcdn.de/sportschau/event05/hls/de/master.m3u8"),
        ("Sportschau Event 6",        "http://sportschau-event.ard-mcdn.de/sportschau/event06/hls/de/master.m3u8"),
        ("Sportschau Event 7",        "http://sportschau-event.ard-mcdn.de/sportschau/event07/hls/de/master.m3u8"),
        ("Sportschau Event 8",        "http://sportschau-event.ard-mcdn.de/sportschau/event08/hls/de/master.m3u8"),
        ("Sportschau Event 9",        "http://sportschau-event.ard-mcdn.de/sportschau/event09/hls/de/master.m3u8"),
        ("Sportschau Event 10",       "http://sportschau-event.ard-mcdn.de/sportschau/event10/hls/de/master.m3u8"),
        ("Sportschau Event 11",       "http://sportschau-event.ard-mcdn.de/sportschau/event11/hls/de/master.m3u8"),
        ("Sportschau Event 12",       "http://sportschau-event.ard-mcdn.de/sportschau/event12/hls/de/master.m3u8"),
        ("Sportschau Event 13",       "http://sportschau-event.ard-mcdn.de/sportschau/event13/hls/de/master.m3u8"),
        ("Sportschau Event 13+",      "http://sportschau-event.ard-mcdn.de/sportschau/event13-ma/hls/de/master.m3u8"),
    ]),
    ("WDR Spezial", [
        ("WDR Spezial 1",             "https://wdrspezial.akamaized.net/hls/live/2012020/wdr_spezial1/index.m3u8"),
        ("WDR Spezial 2",             "https://wdrspezial.akamaized.net/hls/live/2012067/wdr_spezial2/index.m3u8"),
        ("WDR Spezial 3",             "https://wdrspezial.akamaized.net/hls/live/2012068/wdr_spezial3/index.m3u8"),
        ("WDR Spezial 4",             "https://wdrspezial.akamaized.net/hls/live/2012069/wdr_spezial4/index.m3u8"),
        ("WDR Spezial 5",             "https://wdrspezial.akamaized.net/hls/live/2012070/wdr_spezial5/index.m3u8"),
        ("WDR Spezial 6",             "https://wdrspezial.akamaized.net/hls/live/2013621/wdr_spezial6/index.m3u8"),
        ("WDR Spezial 7",             "https://wdrspezial.akamaized.net/hls/live/2013622/wdr_spezial7/index.m3u8"),
    ]),
    ("WDR Event", [
        ("WDR Event 1",               "https://wdrevent.akamaized.net/hls/live/2016696/wdr_msl4_wdrevent1/master.m3u8"),
        ("WDR Event 2",               "https://wdrevent.akamaized.net/hls/live/2016697/wdr_msl4_wdrevent2/master.m3u8"),
        ("WDR Event 3",               "https://wdrevent.akamaized.net/hls/live/2016698/wdr_msl4_wdrevent3/master.m3u8"),
        ("WDR Event 4",               "https://wdrevent.akamaized.net/hls/live/2016699/wdr_msl4_wdrevent4/master.m3u8"),
        ("WDR Event 5",               "https://wdrevent.akamaized.net/hls/live/2016700/wdr_msl4_wdrevent5/master.m3u8"),
        ("WDR Event 6",               "https://wdrevent.akamaized.net/hls/live/2016701/wdr_msl4_wdrevent6/master.m3u8"),
        ("WDR Event 7",               "https://wdrevent.akamaized.net/hls/live/2020357/wdr_msl4_wdrevent7/master.m3u8"),
        ("WDR Event 8",               "https://wdrevent.akamaized.net/hls/live/2020358/wdr_msl4_wdrevent8/master.m3u8"),
        ("WDR Event 9",               "https://wdrevent.akamaized.net/hls/live/2020359/wdr_msl4_wdrevent9/master.m3u8"),
        ("WDR Event 10",              "https://wdrevent.akamaized.net/hls/live/2020360/wdr_msl4_wdrevent10/master.m3u8"),
    ]),
    ("ZDF sportstudio", [
        ("ZDF sportstudio 1",         "https://zdf-hls-01.akamaized.net/hls/live/2016296/de/veryhigh/master.m3u8"),
        ("ZDF sportstudio 2",         "https://zdf-hls-02.akamaized.net/hls/live/2016297/de/veryhigh/master.m3u8"),
        ("ZDF sportstudio 3",         "https://zdf-hls-03.akamaized.net/hls/live/2016298/de/veryhigh/master.m3u8"),
        ("ZDF sportstudio 4",         "https://zdf-hls-04.akamaized.net/hls/live/2016299/de/veryhigh/master.m3u8"),
        ("ZDF sportstudio 5",         "https://zdf-hls-05.akamaized.net/hls/live/2016300/de/veryhigh/master.m3u8"),
        ("ZDF sportstudio 6",         "https://zdf-hls-06.akamaized.net/hls/live/2016301/de/veryhigh/master.m3u8"),
        ("ZDF sportstudio 7",         "https://zdf-hls-07.akamaized.net/hls/live/2016302/de/high/master.m3u8"),
        ("ZDF sportstudio 8",         "https://zdf-hls-08.akamaized.net/hls/live/2016303/de/high/master.m3u8"),
        ("ZDF sportstudio 9",         "https://zdf-hls-09.akamaized.net/hls/live/2016304/de/high/master.m3u8"),
        ("ZDF sportstudio 10",        "https://zdf-hls-10.akamaized.net/hls/live/2016305/de/high/master.m3u8"),
        ("ZDF sportstudio 11",        "https://zdf-hls-11.akamaized.net/hls/live/2016436/de/high/master.m3u8"),
        ("ZDF sportstudio 12",        "https://zdf-hls-12.akamaized.net/hls/live/2016495/de/high/master.m3u8"),
        ("ZDF sportstudio 13",        "https://zdf-hls-13.akamaized.net/hls/live/2016496/de/high/master.m3u8"),
        ("ZDF sportstudio 14",        "https://zdf-hls-14.akamaized.net/hls/live/2016497/de/high/master.m3u8"),
        ("ZDF sportstudio 15",        "https://zdf-hls-15.akamaized.net/hls/live/2016498/de/high/master.m3u8"),
        ("ZDF sportstudio 16",        "https://zdf-hls-16.akamaized.net/hls/live/2016499/de/high/master.m3u8"),
        ("ZDF sportstudio 17",        "https://zdf-hls-17.akamaized.net/hls/live/2016500/de/high/master.m3u8"),
        ("ZDF sportstudio 19",        "https://zdf-hls-19.akamaized.net/hls/live/2016502/de/high/master.m3u8"),
        ("ZDF sportstudio 20",        "https://zdf-hls-20.akamaized.net/hls/live/2016503/de/high/master.m3u8"),
        ("ZDF sportstudio 21",        "https://zdf-hls-21.akamaized.net/hls/live/2016504/de/high/master.m3u8"),
        ("ZDF sportstudio 22",        "https://zdf-hls-22.akamaized.net/hls/live/2016505/de/high/master.m3u8"),
        ("ZDF sportstudio 23",        "https://zdf-hls-23.akamaized.net/hls/live/2016506/de/high/master.m3u8"),
    ]),
    ("HR Event", [
        ("HR Event 1",                "http://hr-event.ard-mcdn.de/sportschau/event01/hls/de/master.m3u8"),
        ("HR Event 2",                "http://hr-event.ard-mcdn.de/sportschau/event02/hls/de/master.m3u8"),
        ("HR Event 3",                "http://hr-event.ard-mcdn.de/sportschau/event03/hls/de/master.m3u8"),
        ("HR Event 4",                "http://hr-event.ard-mcdn.de/sportschau/event04/hls/de/master.m3u8"),
        ("HR Event 5",                "http://hr-event.ard-mcdn.de/sportschau/event05/hls/de/master.m3u8"),
        ("HR Event 6",                "http://hr-event.ard-mcdn.de/sportschau/event06/hls/de/master.m3u8"),
        ("HR Event 7",                "http://hr-event.ard-mcdn.de/sportschau/event07/hls/de/master.m3u8"),
        ("HR Event 8",                "http://hr-event.ard-mcdn.de/sportschau/event08/hls/de/master.m3u8"),
        ("HR Event 9",                "http://hr-event.ard-mcdn.de/sportschau/event09/hls/de/master.m3u8"),
        ("HR Event 10",               "http://hr-event.ard-mcdn.de/sportschau/event10/hls/de/master.m3u8"),
        ("HR Event 11",               "http://hr-event.ard-mcdn.de/sportschau/event11/hls/de/master.m3u8"),
        ("HR Event 12",               "http://hr-event.ard-mcdn.de/sportschau/event12/hls/de/master.m3u8"),
        ("HR Event 13",               "http://hr-event.ard-mcdn.de/sportschau/event13/hls/de/master.m3u8"),
    ]),
    ("MDR Event", [
        ("MDR Event 1",               "http://mdr-event.ard-mcdn.de/sportschau/event01/hls/de/master.m3u8"),
        ("MDR Event 2",               "http://mdr-event.ard-mcdn.de/sportschau/event02/hls/de/master.m3u8"),
        ("MDR Event 3",               "http://mdr-event.ard-mcdn.de/sportschau/event03/hls/de/master.m3u8"),
        ("MDR Event 4",               "http://mdr-event.ard-mcdn.de/sportschau/event04/hls/de/master.m3u8"),
        ("MDR Event 5",               "http://mdr-event.ard-mcdn.de/sportschau/event05/hls/de/master.m3u8"),
        ("MDR Event 6",               "http://mdr-event.ard-mcdn.de/sportschau/event06/hls/de/master.m3u8"),
        ("MDR Event 7",               "http://mdr-event.ard-mcdn.de/sportschau/event07/hls/de/master.m3u8"),
        ("MDR Event 8",               "http://mdr-event.ard-mcdn.de/sportschau/event08/hls/de/master.m3u8"),
        ("MDR Event 9",               "http://mdr-event.ard-mcdn.de/sportschau/event09/hls/de/master.m3u8"),
        ("MDR Event 10",              "http://mdr-event.ard-mcdn.de/sportschau/event10/hls/de/master.m3u8"),
        ("MDR Event 11",              "http://mdr-event.ard-mcdn.de/sportschau/event11/hls/de/master.m3u8"),
        ("MDR Event 12",              "http://mdr-event.ard-mcdn.de/sportschau/event12/hls/de/master.m3u8"),
        ("MDR Event 13",              "http://mdr-event.ard-mcdn.de/sportschau/event13/hls/de/master.m3u8"),
    ]),
    ("MDR Event (weltweit)", [
        ("MDR Event 1 (weltweit)",    "https://mdrevent1wwhls.akamaized.net/hls/live/2025205/mdrevent1ww/master.m3u8"),
        ("MDR Event 2 (weltweit)",    "https://mdrevent2wwhls.akamaized.net/hls/live/2025367/mdrevent2ww/master.m3u8"),
        ("MDR Event 3 (weltweit)",    "https://mdrevent3wwhls.akamaized.net/hls/live/2025368/mdrevent3ww/master.m3u8"),
        ("MDR Event 4 (weltweit)",    "https://mdrevent4wwhls.akamaized.net/hls/live/2025369/mdrevent4ww/master.m3u8"),
        ("MDR Event 5 (weltweit)",    "https://mdrevent5wwhls.akamaized.net/hls/live/2025370/mdrevent5ww/master.m3u8"),
    ]),
    ("NDR Event", [
        ("NDR Event 1",               "https://ndrevent.akamaized.net/hls/live/2020100/ndr/event_1/master.m3u8"),
        ("NDR Event 2",               "https://ndrevent.akamaized.net/hls/live/2020101/ndr/event_1/master.m3u8"),
        ("NDR Event 3",               "https://ndrevent.akamaized.net/hls/live/2020102/ndr/event_1/master.m3u8"),
        ("NDR Event 4",               "https://ndrevent.akamaized.net/hls/live/2020103/ndr/event_1/master.m3u8"),
        ("NDR Event 5",               "https://ndrevent.akamaized.net/hls/live/2020104/ndr/event_1/master.m3u8"),
        ("NDR Event 6",               "https://ndrevent.akamaized.net/hls/live/2020105/ndr/event_1/master.m3u8"),
        ("NDR Event 7",               "https://ndrevent.akamaized.net/hls/live/2020106/ndr/event_1/master.m3u8"),
        ("NDR Event 8",               "https://ndrevent.akamaized.net/hls/live/2020107/ndr/event_1/master.m3u8"),
        ("NDR Event 9",               "https://ndrevent.akamaized.net/hls/live/2020108/ndr/event_1/master.m3u8"),
    ]),
    ("BR Event", [
        ("BR Event 1",                "https://brevent.akamaized.net/hls/live/2028218/event_01/master.m3u8"),
        ("BR Event 2",                "https://brevent.akamaized.net/hls/live/2028219/event_02/master.m3u8"),
        ("BR Event 3",                "https://brevent.akamaized.net/hls/live/2028220/event_03/master.m3u8"),
        ("BR Event 4",                "https://brevent.akamaized.net/hls/live/2028221/event_04/master.m3u8"),
        ("BR Event 5",                "https://brevent.akamaized.net/hls/live/2028222/event_05/master.m3u8"),
        ("BR Event 6",                "https://brevent.akamaized.net/hls/live/2028223/event_06/master.m3u8"),
    ]),
    ("SWR Event", [
        ("SWR Event 1",               "https://swrevent01hls.akamaized.net/hls/live/2016766/event01/master.m3u8"),
        ("SWR Event 2",               "https://swrevent02hls.akamaized.net/hls/live/2016767/event02/master.m3u8"),
        ("SWR Event 3",               "https://swrevent03hls.akamaized.net/hls/live/2016768/event03/master.m3u8"),
        ("SWR Event 4",               "https://swrevent04hls.akamaized.net/hls/live/2016769/event04/master.m3u8"),
        ("SWR Event 5",               "https://swrevent05hls.akamaized.net/hls/live/2016929/event05/master.m3u8"),
        ("SWR Event 6",               "https://swrevent06hls.akamaized.net/hls/live/2016930/event06/master.m3u8"),
        ("SWR Event 7",               "https://swrevent07hls.akamaized.net/hls/live/2016931/event07/master.m3u8"),
    ]),
    ("RBB Event", [
        ("RBB Event 1",               "https://rbbevent01-hls.akamaized.net/hls/live/685984/rbbevent01/master.m3u8"),
        ("RBB Event 2",               "https://rbbevent02-hls.akamaized.net/hls/live/685985/rbbevent02/master.m3u8"),
        ("RBB Event 3",               "https://rbbevent03-hls.akamaized.net/hls/live/685986/rbbevent03/master.m3u8"),
        ("RBB Event 4",               "https://rbbevent04-hls.akamaized.net/hls/live/685987/rbbevent04/master.m3u8"),
        ("RBB Event 5",               "https://rbbevent05-hls.akamaized.net/hls/live/685988/rbbevent05/master.m3u8"),
        ("RBB Event 6",               "https://rbbevent06-hls.akamaized.net/hls/live/685989/rbbevent06/master.m3u8"),
        ("RBB Event 7",               "https://rbbevent07-hls.akamaized.net/hls/live/6859810/rbbevent07/master.m3u8"),
    ]),
    # Wie ORF III unverschluesselt (is_drm_protected=false laut offizieller ORF-API),
    # braucht AT-IP. Anonyme Zusatzkanaele ohne festen Namen, werden fuer Sport-/
    # Sonderuebertragungen genutzt (z.B. EM-Quali-Parallelspiele).
    ("ORF Event", [
        ("ORF Event 1",               "https://web03.mdn.ors.at/orf/web03/qxa/manifest.m3u8"),
        ("ORF Event 2",               "https://web04.mdn.ors.at/orf/web04/qxa/manifest.m3u8"),
        ("ORF Event 3",               "https://web05.mdn.ors.at/orf/web05/qxa/manifest.m3u8"),
        ("ORF Event 4",               "https://web06.mdn.ors.at/orf/web06/qxa/manifest.m3u8"),
    ]),
    ("Radio Bremen", [
        ("Radio Bremen Event 1",      "https://rbhlsevent1.akamaized.net/hls/live/2027612/event1/master.m3u8"),
        ("Radio Bremen Event 2",      "https://rbhlsevent2.akamaized.net/hls/live/2027613/event2/master.m3u8"),
    ]),
]

LIVE_STREAM_GROUPS = [
    # (Gruppenname, [(Anzeigename, URL), ...]) — alphabetisch nach Gruppenname
    ("3sat", [
        ("3sat",                      "https://zdf-hls-18.akamaized.net/hls/live/2016501/dach/high/master.m3u8"),
    ]),
    ("ARD Das Erste", [
        ("Das Erste (DE)",            "http://daserste-live.ard-mcdn.de/daserste/live/hls/de/master.m3u8"),
        ("Das Erste (International)", "http://daserste-live.ard-mcdn.de/daserste/live/hls/int/master.m3u8"),
    ]),
    ("Arte", [
        ("Arte (Deutsch)",            "https://arteliveext.akamaized.net/hls/live/2030993/artelive_de/index.m3u8"),
        ("Arte (Fran\xc3\xa7ais)",   "https://artesimulcast.akamaized.net/hls/live/2031003/artelive_fr/index.m3u8"),
    ]),
    ("BR", [
        ("BR S\xc3\xbcd (DE)",       "http://mcdn.br.de/br/fs/bfs_sued/hls/de/master.m3u8"),
        ("BR S\xc3\xbcd (International)", "http://mcdn.br.de/br/fs/bfs_sued/hls/int/master.m3u8"),
        ("BR Nord",                   "http://mcdn.br.de/br/fs/bfs_nord/hls/de/master.m3u8"),
    ]),
    ("DW", [
        ("DW",                        "https://dwamdstream102.akamaized.net/hls/live/2015525/dwstream102/index.m3u8"),
        ("DW+",                       "https://dwamdstream110.akamaized.net/hls/live/2017971/dwstream110/index.m3u8"),
    ]),
    ("HR", [
        ("HR",                        "http://hr-live.ard-mcdn.de/hr/live/hls/de/master.m3u8"),
    ]),
    ("info", [
        ("info",                      "https://zdf-hls-17.akamaized.net/hls/live/2016500/de/high/master.m3u8"),
    ]),
    ("KiKA", [
        ("KiKA",                      "http://kika-live.ard-mcdn.de/kika/live/hls/de/master.m3u8"),
    ]),
    ("MDR", [
        ("MDR",                       "http://mdr-live.ard-mcdn.de/mdr/live/hls/de/master.m3u8"),
        ("MDR Sachsen",               "https://mdrtvsnhls.akamaized.net/hls/live/2016928/mdrtvsn/master.m3u8"),
        ("MDR Sachsen-Anhalt",        "https://mdrtvsahls.akamaized.net/hls/live/2016879/mdrtvsa/master.m3u8"),
        ("MDR Th\xc3\xbcringen",     "https://mdrtvthhls.akamaized.net/hls/live/2016880/mdrtvth/master.m3u8"),
    ]),
    ("NDR", [
        ("NDR Niedersachsen",         "http://mcdn.ndr.de/ndr/hls/ndr_fs/ndr_nds/master.m3u8"),
        ("NDR Hamburg",               "http://mcdn.ndr.de/ndr/hls/ndr_fs/ndr_hh/master.m3u8"),
        ("NDR Mecklenburg-Vorpommern","http://mcdn.ndr.de/ndr/hls/ndr_fs/ndr_mv/master.m3u8"),
        ("NDR Schleswig-Holstein",    "http://mcdn.ndr.de/ndr/hls/ndr_fs/ndr_sh/master.m3u8"),
    ]),
    ("neo", [
        ("neo",                       "https://zdf-hls-16.akamaized.net/hls/live/2016499/de/high/master.m3u8"),
    ]),
    # ORF III ist laut offizieller ORF-API (is_drm_protected=false) unverschluesselt,
    # anders als ORF1/ORF2/ORF Sport+/ORF Kids (DRM). Funktioniert nur mit AT-IP (Geoblock).
    ("ORF III", [
        ("ORF III",                   "https://orf3.mdn.ors.at/orf/orf3/qxa/manifest.m3u8"),
    ]),
    ("PHOENIX", [
        ("PHOENIX",                   "https://zdf-hls-19.akamaized.net/hls/live/2016502/de/high/master.m3u8"),
    ]),
    ("RBB", [
        ("RBB Berlin",                "http://rbb-live.ard-mcdn.de/rbb/berlin/hls/de/master.m3u8"),
        ("RBB Brandenburg",           "http://rbb-live.ard-mcdn.de/rbb/brandenburg/hls/de/master.m3u8"),
    ]),
    ("Radio Bremen TV", [
        ("Radio Bremen TV",           "https://rbhlslive.akamaized.net/hls/live/2020435/rbfs/master.m3u8"),
    ]),
    ("SR", [
        ("SR",                        "http://sr-live.ard-mcdn.de/sr/live/hls/de/master.m3u8"),
    ]),
    ("SWR", [
        ("SWR Baden-W\xc3\xbcrttemberg", "http://mcdn.swr.de/swr/swrbwd/master.m3u8"),
        ("SWR Rheinland-Pfalz",       "https://swrrpd-hls.akamaized.net/hls/live/2018676/swrrpd/master.m3u8"),
    ]),
    ("WDR", [
        ("WDR",                       "http://wdr-live.ard-mcdn.de/wdr/live/hls/de/master.m3u8"),
    ]),
    ("WDR Lokalzeit", [
        ("WDR Lokalzeit Aachen",      "http://wdr-live.ard-mcdn.de/wdr/aachen/hls/de/master.m3u8"),
        ("WDR Lokalzeit Bielefeld",   "http://wdr-live.ard-mcdn.de/wdr/bielefeld/hls/de/master.m3u8"),
        ("WDR Lokalzeit Bonn",        "http://wdr-live.ard-mcdn.de/wdr/bonn/hls/de/master.m3u8"),
        ("WDR Lokalzeit Dortmund",    "http://wdr-live.ard-mcdn.de/wdr/dortmund/hls/de/master.m3u8"),
        ("WDR Lokalzeit D\xc3\xbcsseldorf", "http://wdr-live.ard-mcdn.de/wdr/duesseldorf/hls/de/master.m3u8"),
        ("WDR Lokalzeit Duisburg",    "http://wdr-live.ard-mcdn.de/wdr/duisburg/hls/de/master.m3u8"),
        ("WDR Lokalzeit Essen",       "http://wdr-live.ard-mcdn.de/wdr/essen/hls/de/master.m3u8"),
        ("WDR Lokalzeit K\xc3\xb6ln", "http://wdr-live.ard-mcdn.de/wdr/live/hls/de/master.m3u8"),
        ("WDR Lokalzeit M\xc3\xbcnsterland", "http://wdr-live.ard-mcdn.de/wdr/muensterland/hls/de/master.m3u8"),
        ("WDR Lokalzeit Siegen",      "http://wdr-live.ard-mcdn.de/wdr/siegen/hls/de/master.m3u8"),
        ("WDR Lokalzeit Wuppertal",   "http://wdr-live.ard-mcdn.de/wdr/wuppertal/hls/de/master.m3u8"),
    ]),
    ("ZDF", [
        ("ZDF",                       "https://zdf-hls-15.akamaized.net/hls/live/2016498/de/high/master.m3u8"),
    ]),
]

_LIVESTREAMS = "livestreams"  # Sentinel fuer SOURCES-Weiche
_UHD_KACHEL  = "uhd_kachel"  # Sentinel fuer ZDF-UHD-Screen
_HISTORY_KACHEL   = "Zuletzt abgespielt"
_CATEGORY_KACHELN = ("Filme", "Serien", "Dokus")

SOURCES = [
    # Seite 1
    ("Meine Favoriten",  get_favorites,          "favorites.png"),
    ("Alle Mediatheken", get_all_highlights,     "alle.png"),
    ("Live-Streams",     _LIVESTREAMS,           "live_streams.png"),
    ("Live-Events",      None,                   "live_events.png"),
    (_HISTORY_KACHEL,    get_history,            "zuletzt.png"),
    ("Filme",            get_movies,             "filme.png"),
    ("Serien",           get_series,             "serien.png"),
    ("Dokus",            get_documentaries,      "dokus.png"),
    ("ARD Mediathek",    get_ard_highlights,     "ard.png"),
    ("ZDF Mediathek",    get_zdf_highlights,     "zdf.png"),
    ("ZDF UHD",          _UHD_KACHEL,            "zdf_uhd.png"),
    ("Arte",             get_arte_highlights,    "arte.png"),
    # Seite 2
    ("3sat",             get_3sat_highlights,    "3sat.png"),
    ("NDR Mediathek",    get_ndr_highlights,     "ndr.png"),
    ("WDR Mediathek",    get_wdr_highlights,     "wdr.png"),
    ("BR Mediathek",     get_br_highlights,      "br.png"),
    ("MDR Mediathek",    get_mdr_highlights,     "mdr.png"),
    ("HR Mediathek",     get_hr_highlights,      "hr.png"),
    ("SWR Mediathek",    get_swr_highlights,     "swr.png"),
    ("rbb Mediathek",    get_rbb_highlights,     "rbb.png"),
    ("SR Mediathek",     get_sr_highlights,      "sr.png"),
    ("ZDF Info",         get_zdfinfo_highlights, "zdfinfo.png"),
    ("ZDF Neo",          get_zdfneo_highlights,  "zdfneo.png"),
    ("KiKA",             get_kika_highlights,    "kika.png"),
    ("Phoenix",          get_phoenix_highlights, "phoenix.png"),
    # Seite 3
    ("Radio Bremen",     get_radio_bremen_highlights, "radio_bremen.png"),
    ("funk",             get_funk_highlights,         "funk.png"),
    ("ARD alpha",        get_ard_alpha_highlights,    "ard_alpha.png"),
    ("ONE",              get_one_highlights,          "one.png"),
    ("tagesschau24",     get_tagesschau24_highlights, "tagesschau24.png"),
    ("DW",               get_dw_highlights,           "dw.png"),
    ("ORF",              get_orf_highlights,          "orf.png"),
    ("SRF",              get_srf_highlights,          "srf.png"),
]
# Unveränderliche Kopie der Original-Reihenfolge für den Werksreset
_SOURCES_DEFAULT = list(SOURCES)

# Kachel-Layout 4×3 (vertikal zentriert zwischen Titel und Legende)
TILE_COLS = 4
TILE_ROWS = 3
TILES_PER_PAGE = TILE_COLS * TILE_ROWS  # 12
if IS_FHD:
    TILE_W, TILE_H = 450, 180
    _TX = [30, 500, 970, 1440]
    _TY = [245, 445, 645]
else:
    TILE_W, TILE_H = 290, 112
    _TX = [30, 340, 650, 960]
    _TY = [163, 295, 427]
TILE_POSITIONS = [(_TX[c], _TY[r]) for r in range(TILE_ROWS) for c in range(TILE_COLS)]

# Sender -> API-Kanalname (vollstaendig, inkl. nicht im Hauptmenu vertretener Sender)
CHANNEL_MAP = {
    "ARD Mediathek": "ARD",
    "ZDF Mediathek": "ZDF",
    "Arte":          "ARTE",
    "3sat":          "3Sat",
    "NDR Mediathek": "NDR",
    "WDR Mediathek": "WDR",
    "BR Mediathek":  "BR",
    "MDR Mediathek": "MDR",
    "HR Mediathek":  "HR",
    "SWR Mediathek": "SWR",
    "rbb Mediathek": "RBB",
    "SR Mediathek":  "SR",
    "ZDF Info":      "ZDFinfo",
    "ZDF Neo":       "ZDFneo",
    "KiKA":          "KiKA",
    "Phoenix":       "PHOENIX",
    "Radio Bremen":  "rbtv",
    "funk":          "Funk.net",
    "ARD alpha":     "ARD-alpha",
    "ONE":           "ONE",
    "tagesschau24":  "tagesschau24",
    "DW":            "DW",
}

MODE_GROUPS    = 0
MODE_EPISODES  = 1
_LIST_ROWS     = 13   # OeMediathekScreen + Livestream + Live
_SH_LIST_ROWS  =  7   # SearchHistoryScreen  (420px/56px FHD, 280px/37px HD)
_DB_LIST_ROWS  =  9   # DirBrowser           (560px/58px FHD, 373px/38px HD)


class _LcdIconSummaryMixin(object):
    """Mixin: zeigt das Frontdisplay-Icon (siehe player.lcd_menu_summary_class())
    auch ausserhalb der Wiedergabe, solange irgendein Plugin-Screen offen ist
    - ohne das Mixin bleibt das Display beim Navigieren im Plugin schwarz,
    weil keiner dieser Screens sonst ein createSummary() definiert."""

    def createSummary(self):
        return lcd_menu_summary_class()


class _CustomListMixin(object):
    """Mixin: eigener List-Renderer ohne MenuList."""

    _CL_ROWS = 13

    def _cl_init(self):
        self._list_items  = []
        self._list_sel    = 0
        self._list_scroll = 0
        for i in range(self._CL_ROWS):
            self["list_sel_%d"   % i] = Label(_b(""))
            self["list_label_%d" % i] = Label(_b(""))
            self["list_sel_%d"   % i].hide()
            self["list_label_%d" % i].hide()
        self["scrollbar_track"] = Label(_b(""))
        self["scrollbar_thumb"] = Label(_b(""))
        self["scrollbar_track"].hide()
        self["scrollbar_thumb"].hide()

    def _set_list(self, items):
        self._list_items  = list(items)
        self._list_sel    = 0
        self._list_scroll = 0
        self._render_list()

    def _get_list_index(self):
        return self._list_sel if self._list_items else None

    def _get_list_current(self):
        if not self._list_items:
            return None
        return self._list_items[self._list_sel]

    def _list_focus(self, idx, scroll=None):
        if not self._list_items:
            return
        rows = self._CL_ROWS
        self._list_sel = max(0, min(idx, len(self._list_items) - 1))
        if scroll is not None:
            self._list_scroll = max(0, scroll)
        if self._list_sel < self._list_scroll:
            self._list_scroll = self._list_sel
        elif self._list_sel >= self._list_scroll + rows:
            self._list_scroll = self._list_sel - rows + 1
        self._list_scroll = max(0, self._list_scroll)
        self._render_list()

    def _render_list(self):
        rows  = self._CL_ROWS
        total = len(self._list_items)
        if total == 0:
            self._list_sel = self._list_scroll = 0
        else:
            self._list_sel = max(0, min(self._list_sel, total - 1))
            if self._list_sel < self._list_scroll:
                self._list_scroll = self._list_sel
            elif self._list_sel >= self._list_scroll + rows:
                self._list_scroll = self._list_sel - rows + 1
            # Kein oberes Clamping auf total-rows: die letzte Seite darf eine
            # echte, nicht zurueckgezogene Teil-Seite sein (leere Zeilen statt
            # Ueberlappung mit der vorherigen Seite), siehe _list_step().
            self._list_scroll = max(0, self._list_scroll)
        for i in range(rows):
            abs_idx = self._list_scroll + i
            if abs_idx < total:
                item = self._list_items[abs_idx]
                if isinstance(item, bytes):
                    try:
                        item = item.decode("utf-8", "replace")
                    except Exception:
                        item = str(item)
                self["list_label_%d" % i].setText(_b(item))
                self["list_label_%d" % i].show()
                if abs_idx == self._list_sel:
                    self["list_sel_%d" % i].show()
                else:
                    self["list_sel_%d" % i].hide()
            else:
                self["list_sel_%d"   % i].hide()
                self["list_label_%d" % i].hide()
        _update_scrollbar_widget(
            self,
            getattr(self, "_sb_x", 1118 if IS_FHD else 748),
            getattr(self, "_sb_y0", 150 if IS_FHD else 97),
            getattr(self, "_sb_rh", 58 if IS_FHD else 38),
            rows,
        )

    def _list_step(self, step):
        total = len(self._list_items)
        if total == 0:
            return
        rows       = self._CL_ROWS
        old_sel    = self._list_sel
        old_scroll = self._list_scroll
        self._list_sel = (old_sel + step) % total
        if self._list_sel < old_scroll or self._list_sel >= old_scroll + rows:
            # Beim Verlassen der sichtbaren Seite springt der neue Eintrag an den
            # Seitenrand in Bewegungsrichtung (Systemlisten-Verhalten: runter ->
            # Eintrag oben, hoch -> Eintrag unten), statt zeilenweise mit dem
            # Cursor am Rand kleben zu bleiben. Deckt Wrap-around automatisch mit ab.
            if step > 0:
                self._list_scroll = self._list_sel
            else:
                self._list_scroll = self._list_sel - rows + 1
        # Kein oberes Clamping auf total-rows: die letzte Seite darf eine echte,
        # nicht zurueckgezogene Teil-Seite sein (leere Zeilen unterhalb des
        # letzten Eintrags statt Ueberlappung mit der vorherigen Seite).
        self._list_scroll = max(0, self._list_scroll)
        if self._list_scroll != old_scroll:
            self._render_list()
        else:
            old_row = old_sel - old_scroll
            new_row = self._list_sel - self._list_scroll
            if 0 <= old_row < rows:
                self["list_sel_%d" % old_row].hide()
            if 0 <= new_row < rows:
                self["list_sel_%d" % new_row].show()

    def _list_page(self, direction):
        if not self._list_items:
            return
        rows = self._CL_ROWS
        total = len(self._list_items)
        cur_page = self._list_scroll // rows
        if direction > 0:
            next_scroll = (cur_page + 1) * rows
            if next_scroll < total:
                new_scroll = next_scroll
                new_sel = new_scroll
            else:
                new_scroll = self._list_scroll
                new_sel = total - 1
        else:
            if self._list_scroll > 0:
                new_scroll = max(0, (cur_page - 1) * rows)
                new_sel = new_scroll
            else:
                new_scroll = 0
                new_sel = 0
        self._list_focus(new_sel, scroll=new_scroll)


def _update_scrollbar_widget(screen, sb_x, sb_y0, sb_rh, rows):
    """Positioniert/skaliert scrollbar_track+scrollbar_thumb (zwei Widgets,
    die der jeweilige Screen selbst im Skin anlegen muss) passend zur
    aktuellen Scroll-Position. Bei Listen <= rows Eintraegen wird die
    Scrollbar komplett ausgeblendet. Modulweite Funktion statt Mixin-Methode,
    da OeMediathekScreen dieselbe Logik braucht, aber _CustomListMixin nicht
    nutzt (eigene, unabhaengige List-Implementierung)."""
    total = len(screen._list_items)
    if total <= rows:
        try:
            screen["scrollbar_track"].hide()
            screen["scrollbar_thumb"].hide()
        except Exception:
            pass
        return
    try:
        screen["scrollbar_track"].show()
        screen["scrollbar_thumb"].show()
        track_w    = 6 if IS_FHD else 4
        overhang   = 4 if IS_FHD else 2  # Schieber je Seite etwas breiter als die Schiene
        thumb_w    = track_w + 2 * overhang
        track_h    = rows * sb_rh
        min_h      = 30 if IS_FHD else 20
        thumb_h    = max(min_h, int(round(track_h * float(rows) / total)))
        max_scroll = max(1, total - rows)
        scroll_pos = max(0, min(screen._list_scroll, max_scroll))
        thumb_y    = sb_y0 + int(round((track_h - thumb_h) * (float(scroll_pos) / max_scroll)))
        screen["scrollbar_thumb"].instance.resize(scale_size(thumb_w, thumb_h))
        screen["scrollbar_thumb"].instance.move(scale_point(sb_x - overhang, thumb_y))
    except Exception:
        pass


# Sondereinträge am Anfang der Gruppenansicht
_SV_ENTRY  = b">> Sendung verpasst?"
_SN_ENTRY  = b">> Demn\xc3\xa4chst"


def _parse_season_episode(title):
    """Erkennt (Staffel, Folge) aus einem '(SXX/EYY)'-Tag im Titeltext.
    Gibt (None, None) zurueck, falls kein solches Tag vorhanden ist - oder
    falls die erkannte "Staffel" tatsaechlich eine Jahreszahl ist: manche
    ZDF-Sondersendungen ohne echte Staffelstruktur (z.B. "Terra X"-Jahres-
    rueckblicke) nutzen "(S2025/E07)" mit dem Jahr statt einer Staffelnummer.
    Echte Staffeln erreichen praktisch nie vierstellige Werte."""
    import re
    m = re.search(r'\(S(\d+)/E(\d+)\)', title)
    if m:
        season = int(m.group(1))
        if season >= 1000:
            return None, None
        return season, int(m.group(2))
    return None, None


def _download_title(title, season=None, episode=None):
    """Titel fuer den Download-Dateinamen: wie in der Episodenliste steht
    'SxxEyy' vorn statt als '(Sxx/Eyy)'-Tag hinten, damit die Dateien im
    Dateisystem nach Staffel/Folge sortiert sind. Gibt den Titel im selben
    Typ (bytes/str) zurueck, unveraendert falls keine Nummer erkennbar."""
    import re
    was_bytes = isinstance(title, bytes)
    try:
        text = title.decode("utf-8", "replace") if was_bytes else title
        if season is None or episode is None:
            season, episode = _parse_season_episode(text)
        if season is None or episode is None:
            return title
        clean = re.sub(r'\s*\(S\d+/E\d+\)', '', text).strip()
        result = "S%02dE%02d %s" % (int(season), int(episode), clean)
        return result.encode("utf-8") if was_bytes else result
    except Exception:
        return title


def _effective_season(item):
    """Liefert die Staffelnummer eines Episoden-Dicts, egal ob sie bereits als
    Zahl vorliegt (z.B. ZDF UHD ueber die ZDF Document API, siehe
    [[project_zdf_uhd]]) oder erst per Regex aus dem Titeltext erkannt werden
    muss. None, falls keine Staffel erkennbar ist."""
    s = item.get("season")
    if s is not None:
        try:
            return int(s)
        except Exception:
            pass
    title = item.get("title", b"")
    try:
        title = title.decode("utf-8", "replace") if isinstance(title, bytes) else title
    except Exception:
        title = str(title)
    season, _episode = _parse_season_episode(title)
    return season


def _episode_order_key(item, default_index=0):
    """Sortierschluessel fuer Sammel-Downloads: sortiert nach Staffel und Folge
    aufsteigend, falls vorhanden (S01E01 vor S01E02 vor S02E01). Ohne Staffel/
    Folge bleibt die urspruengliche Listenreihenfolge erhalten (default_index).
    Noetig, weil die Download-Queue bei ZDF UHD (siehe _do_bulk_download) sonst
    nicht zwingend in derselben Reihenfolge gefuellt wird, in der die Folgen
    angezeigt werden - die Standard-Sortierung der Liste ist zudem "Neueste
    zuerst", nicht zwingend S01E01-aufsteigend."""
    s = _effective_season(item)
    e = item.get("episode")
    if e is None:
        title = item.get("title", b"")
        try:
            t_str = title.decode("utf-8", "replace") if isinstance(title, bytes) else title
        except Exception:
            t_str = str(title)
        _, e = _parse_season_episode(t_str)
    try:
        e = int(e) if e is not None else None
    except Exception:
        e = None
    if s is not None and e is not None:
        return (0, s, e)
    if s is not None:
        return (1, s, default_index)
    return (2, default_index, 0)


def _group_channel(screen, group_idx):
    """Liest den Sender des ersten Items einer groups_filtered-Gruppe aus,
    fuer den Favoriten-Key (_fav_group_key()) - leere Bytes bei ungueltigem
    Index oder leerer Gruppe statt eines Fehlers."""
    gf = getattr(screen, "groups_filtered", None)
    if not gf or group_idx < 0 or group_idx >= len(gf):
        return b""
    gitems = gf[group_idx][1]
    if not gitems:
        return b""
    return gitems[0].get("channel", b"") or b""


def _fav_group_key(gname, channel):
    """Favoriten-Identitaet statt reinem Titel: Der blanke Titel kollidiert
    zwischen gleichnamigen Sendungen verschiedener Sender (z.B. "Die
    Bergretter" in der ZDF Mediathek UND in der ZDF-UHD-Kachel) - ohne
    Praefix ueberschreiben sich solche Favoriten gegenseitig. "Alle
    Mediatheken" liefert Gruppennamen bereits vorpraefixt (siehe
    _mvw_query()-Gruppierung in mediathek.py, nutzt denselben Anzeigenamen
    ueber _channel_display_name()), einzelne Sender-Kacheln liefern den
    blanken Titel - hier fuer beide Faelle einheitlich."""
    if not channel:
        return gname
    prefix = _channel_display_name(channel) + b": "
    if gname.startswith(prefix):
        return gname
    return prefix + gname


def _tmdb_opener():
    """Funktion (session, suchbegriff) zum Oeffnen des separat installierten
    TMDb-Plugins oder None. Enigma2 laedt dessen Module beim Start, ein eigener
    Import ist daher nicht noetig. VTi und OpenATV haben unterschiedliche
    Plugins unter demselben Namen: OpenATV bietet in plugin.py open_search()
    (bis 1.3.1) oder pluginHelper.openSearch() (ab 1.3.2), die VTi-Variante
    den Bildschirm tmdbScreen (Modus 2 = Suche nach Text)."""
    import sys
    plugin = sys.modules.get("Plugins.Extensions.tmdb.plugin")
    open_search = getattr(plugin, "open_search", None) or getattr(getattr(plugin, "pluginHelper", None), "openSearch", None)
    if open_search:
        return lambda session, query: open_search(session, query, "")
    screen = getattr(sys.modules.get("Plugins.Extensions.tmdb.tmdb"), "tmdbScreen", None)
    if screen:
        return lambda session, query: session.open(screen, query, 2)
    return None


def _tmdb_query(name, channel=b""):
    """Bereinigt einen Sendungs- oder Folgentitel fuer die TMDb-Suche:
    Sender-Praefix ("ZDF: ..."), Klammerzusaetze am Ende ("(2019)",
    "(Audiodeskription)", "(S01/E02)") und Gattungsangaben wie
    "Film: ..." oder "... - Spielfilm, USA 2016" fallen weg."""
    import re
    name = _b(name)
    if channel:
        prefix = _b(_channel_display_name(channel)) + _b(": ")
        if name.startswith(prefix):
            name = name[len(prefix):]
    text = name.decode("utf-8", "replace") if isinstance(name, bytes) else name
    flags = re.UNICODE | re.IGNORECASE
    clean = re.sub(r'(\s*\([^()]*\))+\s*$', '', text)
    clean = re.sub(r'\s\W\s+\w*film\b,.*$', '', clean, flags=flags)
    clean = re.sub(r'\W+(mit\s+)?(Audiodeskription|Geb\w+rdensprache)\s*$', '', clean, flags=flags)
    clean = re.sub(r'^\s*(Trailer|\w*film):\s+', '', clean, flags=flags).strip()
    return _b(clean or text)


def _episode_label(title_bytes, topic_bytes=None, watched=False, season=None, episode=None, channel_bytes=None):
    """
    Gibt einen Listeneintrag zurueck. Falls der Titel (SXX/EYY) enthaelt,
    wird 'S12E08  <Titel ohne Tag>' vorangestellt, sonst unveraendert.
    Optional: topic_bytes als Praefix voranstellen (z.B. fuer Direkte Treffer),
    aber nur wenn das Topic nicht bereits im Titel enthalten ist.
    watched=True fuegt ein '[S] ' Praefix hinzu.
    season/episode: falls bereits als Zahlen bekannt (z.B. ZDF UHD ueber die
    ZDF Document API, siehe [[project_zdf_uhd]]), werden diese statt der
    Regex-Erkennung aus dem Titeltext verwendet.
    channel_bytes: haengt "(Sender)" an - nur gesetzt in der flachen
    Einzelfolgen-Favoritenliste, wo sich sonst die gleiche Folge aus einer
    Sender-Kachel und deren UHD-Variante (z.B. ZDF / ZDF UHD) nicht
    unterscheiden laesst.
    """
    import re
    try:
        title = title_bytes.decode("utf-8", "replace")
    except Exception:
        title = str(title_bytes)
    if season is not None and episode is not None:
        label = "S%02dE%02d  %s" % (int(season), int(episode), title.strip())
    else:
        s, e = _parse_season_episode(title)
        if s is not None:
            clean   = re.sub(r'\s*\(S\d+/E\d+\)', '', title).strip()
            label   = "S%02dE%02d  %s" % (s, e, clean)
        else:
            # "Folge" ist Pflicht, nicht optional: sonst matcht z.B. WDRs Titel-Konvention
            # "Titel | 18.08.2026" faelschlich als "Folge 18" (Tag des Datums).
            m2 = re.search(r'\|\s*Folge\s+(\d+)', title)
            if m2:
                folge = int(m2.group(1))
                clean = re.sub(r'\s*\xb7.*$', '', title).strip()
                label = "F%04d  %s" % (folge, clean)
            else:
                label = title
    if topic_bytes:
        try:
            topic = topic_bytes.decode("utf-8", "replace")
        except Exception:
            topic = str(topic_bytes)
        if topic.lower() not in label.lower():
            label = topic + ": " + label
    if channel_bytes:
        try:
            channel = _channel_display_name(channel_bytes).decode("utf-8", "replace")
        except Exception:
            channel = str(channel_bytes)
        suffix = " (" + channel + ")"
        # Listenzeile ist auf ca. 58 Zeichen begrenzt (FHD/HD-Spaltenbreite, grob
        # geschaetzt) - ohne Kuerzung faellt der Sender-Zusatz bei langen Titeln
        # aus dem sichtbaren Bereich, genau der Fall der die Unterscheidung
        # ueberhaupt noetig macht (siehe channel_bytes oben).
        max_core = 58 - len(suffix)
        if max_core > 10 and len(label) > max_core:
            label = label[:max_core - 1].rstrip() + u"…"
        label = label + suffix
    if watched:
        label = "* " + label
    try:
        return label.encode("utf-8")
    except Exception:
        return str(label)


def _sanitize_folder_name(value):
    """Macht aus einem Sendungsnamen einen dateisystemtauglichen Ordnernamen
    (fuer Sammel-Downloads, siehe _do_bulk_download)."""
    if isinstance(value, bytes):
        name = value.decode("utf-8", "replace")
    else:
        name = value
    for ch in u'\\/:*?"<>|':
        name = name.replace(ch, u'_')
    name = u' '.join(name.split()).strip(u' .')
    return name[:120] or u'OeMediathek-Download'


def _show_target_dir(name):
    """Zielordner <Downloadordner>/<Sendungsname>. Der Ordner wird bei Bedarf
    angelegt, ein vorhandener wird weiterverwendet. Gibt (Pfad, Ordnername)
    zurueck, Pfad ist None wenn der Ordner nicht angelegt werden konnte."""
    folder = _sanitize_folder_name(name)
    base = get_save_dir()
    if isinstance(base, bytes):
        base = base.decode("utf-8", "replace")
    target_dir = os.path.join(base, folder)
    try:
        target_dir_enc = target_dir.encode("utf-8")
        if not os.path.isdir(target_dir_enc):
            os.makedirs(target_dir_enc)
    except Exception:
        target_dir = None
    return target_dir, folder


def _episode_stream_url(item, prefer_720p=False):
    """Liefert die bevorzugte Stream-URL eines Episoden-Dicts als dekodierten str.
    prefer_720p=True: 720p (stream_url_sd) bevorzugen, Fallback auf 1080p."""
    url_hd = item.get("stream_url_hd", b"")
    url_sd = item.get("stream_url_sd", b"")
    if isinstance(url_hd, bytes):
        url_hd = url_hd.decode("utf-8", "replace")
    if isinstance(url_sd, bytes):
        url_sd = url_sd.decode("utf-8", "replace")
    if prefer_720p:
        return url_sd if url_sd else url_hd
    return url_hd if url_hd else url_sd


def _relevance_sort(groups, search_term):
    """
    Sortiert Gruppen nach Relevanz zum Suchbegriff:
      0 = Gruppenname beginnt mit dem Suchbegriff  (beste Treffer)
      1 = Gruppenname enthält den Suchbegriff       (gute Treffer)
      2 = Rest                                       (schwache Treffer)
    Ohne aktive Suche wird die Reihenfolge nicht veraendert.
    """
    if not search_term:
        return groups
    try:
        term = search_term.lower()
    except Exception:
        return groups

    def _rank(group_tuple):
        key = group_tuple[0]
        try:
            name = key.decode("utf-8", "replace").lower()
        except Exception:
            name = str(key).lower()
        if name.startswith(term):
            return 0
        if term in name:
            return 1
        return 2

    return sorted(groups, key=_rank)


def _inject_direct_hits(groups, search_term):
    """
    Fuegt bei aktiver Suche eine Gruppe "Direkte Treffer" ganz oben ein.
    Darin landen alle Episoden, deren Titel den Suchbegriff enthaelt,
    aber deren topic (Gruppenname) ihn NICHT enthaelt.
    So werden Filmtitel gefunden, auch wenn das topic nichts mit dem
    gesuchten Begriff zu tun hat.
    """
    if not search_term:
        return groups
    try:
        term = search_term.lower()
    except Exception:
        return groups

    # Reine Satzzeichen-Tokens (z.B. "&") rausfiltern - muessten sonst als
    # Substring woertlich im Titel vorkommen, obwohl z.B. "Law & Order" als
    # "Law and Order" geschrieben sein kann und der Treffer sonst verloren geht.
    terms = [w for w in term.split() if any(c.isalnum() for c in w)]
    if not terms:
        return groups

    direct = []
    for key, episodes in groups:
        try:
            group_name = key.decode("utf-8", "replace").lower()
        except Exception:
            group_name = str(key).lower()
        if all(w in group_name for w in terms):
            # Topic enthaelt alle Woerter bereits -> normale Gruppe genuegt
            continue
        for ep in episodes:
            t = ep.get("title", b"")
            try:
                title_str = t.decode("utf-8", "replace").lower()
            except Exception:
                title_str = str(t).lower()
            if all(w in (group_name + " " + title_str) for w in terms):
                direct.append(ep)

    if not direct:
        return groups

    # Relevanz-Sortierung: exakter Substring zuerst, dann Einzelwoerter, innerhalb gleicher Stufe nach Datum
    def _relevance_key(ep):
        t = ep.get("title", b"")
        try:
            title_str = t.decode("utf-8", "replace").lower()
        except Exception:
            title_str = str(t).lower()
        exact = 0 if term in title_str else 1
        ts = ep.get("timestamp", 0)
        try:
            ts = int(ts)
        except Exception:
            ts = 0
        return (exact, -ts)

    direct.sort(key=_relevance_key)

    # Duplikate entfernen: nur URL-Pfad vergleichen (Hostname ignorieren, da CDN-Varianten existieren)
    # Nach der Sortierung, damit der relevantere Eintrag gewinnt
    seen_url_paths = set()
    deduped = []
    for ep in direct:
        url = ep.get("stream_url_sd") or ep.get("stream_url_hd") or b""
        try:
            url_str = url.decode("utf-8", "replace") if isinstance(url, bytes) else str(url)
        except Exception:
            url_str = str(url)
        # Pfad ab dem ersten "/" nach "://" extrahieren
        try:
            path_key = url_str.split("://", 1)[1].split("/", 1)[1] if "://" in url_str else url_str
        except Exception:
            path_key = url_str
        if path_key and path_key in seen_url_paths:
            continue
        if path_key:
            seen_url_paths.add(path_key)
        deduped.append(ep)
    direct = deduped

    label = (">> Direkte Treffer (%d)" % len(direct)).encode("utf-8")
    return [(label, direct)] + list(groups)


def _format_duration_sec(sec):
    """Formatiert eine Laufzeit in Sekunden konsistent zu mediathek.py
    ('44 Min.' bzw. '1:29 Std.'). Gibt '' bei unbekannter/0-Laufzeit zurueck."""
    if not sec or sec <= 0:
        return ""
    m = int(sec) // 60
    h, m = divmod(m, 60)
    if h > 0:
        return "%d:%02d Std." % (h, m)
    return "%d Min." % m


def _format_group_duration(gitems):
    """Liefert fuer eine Gruppe die Laufzeit bzw. min-max-Spanne aller
    geladenen Episoden mit bekannter Laufzeit (z.B. '44 Min.', '42-45 Min.',
    '15 Min. - 1:30 Std.'), oder '' falls keine Laufzeiten vorliegen
    (z.B. A-Z/ABC/Favoriten-Platzhalter)."""
    durs = [it.get("duration_sec", 0) for it in gitems if it.get("duration_sec", 0) > 0]
    if not durs:
        return ""
    lo, hi = min(durs), max(durs)
    lo_str = _format_duration_sec(lo)
    hi_str = _format_duration_sec(hi)
    if lo_str == hi_str:
        return lo_str
    if hi < 3600:
        return "%d\xe2\x80\x93%d Min." % (lo // 60, hi // 60)
    return "%s \xe2\x80\x93 %s" % (lo_str, hi_str)


def _build_groups(items, sort_mode="timestamp", flat=False):
    groups_dict  = {}
    groups_order = []
    for item in items:
        if flat:
            # Im Flat-Modus jeden Titel als eigene Gruppe — keine Sammelordner
            key = item.get("title") or b"Sonstige"
        else:
            key = item.get("group") or item.get("title") or b"Sonstige"
        if key not in groups_dict:
            groups_dict[key] = []
            groups_order.append(key)
        groups_dict[key].append(item)
    if sort_mode == "az":
        try:
            groups_order.sort(key=lambda k: k.decode("utf-8", "replace").lower())
        except Exception:
            pass
    elif sort_mode == "za":
        try:
            groups_order.sort(key=lambda k: k.decode("utf-8", "replace").lower(), reverse=True)
        except Exception:
            pass
    return [(k, groups_dict[k]) for k in groups_order]


# ------------------------------------------------------------------
# Alpha-Picker – A-Z Buchstabenauswahl als Overlay (Card Layout)
# ------------------------------------------------------------------
_ALPHA_CHARS = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ") + ["#"]
_ALPHA_COLS  = 9
_ALPHA_ROWS  = 3
_ALPHA_CW, _ALPHA_CH = (160, 110) if IS_FHD else (106, 73)
_ALPHA_X0    = ((1920 - _ALPHA_COLS * _ALPHA_CW) // 2) if IS_FHD else ((1280 - _ALPHA_COLS * _ALPHA_CW) // 2)
_ALPHA_Y0    = ((1080 - _ALPHA_ROWS * _ALPHA_CH) // 2 + 20) if IS_FHD else ((720 - _ALPHA_ROWS * _ALPHA_CH) // 2 + 13)


class OeMediathekAlphaPickerScreen(_LcdIconSummaryMixin, Screen):

    def _make_skin(self):
        cells = ""
        font_cell  = 40 if IS_FHD else 26
        font_title = 34 if IS_FHD else 22
        font_hint  = 32 if IS_FHD else 21
        screen_w, screen_h = (1920, 1080) if IS_FHD else (1280, 720)
        title_h = 60 if IS_FHD else 40
        hint_h  = 50 if IS_FHD else 33

        for i, ch in enumerate(_ALPHA_CHARS):
            r = i // _ALPHA_COLS
            c = i % _ALPHA_COLS
            x = _ALPHA_X0 + c * _ALPHA_CW
            y = _ALPHA_Y0 + r * _ALPHA_CH
            cells += '<widget name="cell_%d" position="%d,%d" size="%d,%d" ' \
                     'font="Regular;%d" halign="center" valign="center" ' \
                     'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" />\n' \
                     % (i, x, y, _ALPHA_CW, _ALPHA_CH, font_cell)

        bg_w = _ALPHA_COLS * _ALPHA_CW + (80 if IS_FHD else 53)
        bg_h = _ALPHA_ROWS * _ALPHA_CH + (160 if IS_FHD else 106)
        bg_x = _ALPHA_X0 - (40 if IS_FHD else 26)
        bg_y = _ALPHA_Y0 - (90 if IS_FHD else 60)

        return """
        <screen name="OeMediathekAlphaPickerScreen" position="0,0" size="%d,%d" flags="wfNoBorder">
            <eLabel position="0,0" size="%d,%d" backgroundColor="#66000000" zPosition="-6" />
            <eLabel position="%d,%d" size="%d,%d" backgroundColor="#33000000" zPosition="-5" />

            <widget name="title_label" position="%d,%d" size="%d,%d"
                    font="Regular;%d" halign="center" valign="center"
                    foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1" />

            <widget name="selector" position="%d,%d" size="%d,%d"
                    backgroundColor="#33333333" zPosition="-3" />
            %s
            <widget name="hint_label" position="%d,%d" size="%d,%d"
                    font="Regular;%d" halign="center" valign="center"
                    foregroundColor="#888888" backgroundColor="#33000000" transparent="1" />
        </screen>
        """ % (
            screen_w, screen_h,
            screen_w, screen_h,
            bg_x, bg_y, bg_w, bg_h,
            bg_x, bg_y + (20 if IS_FHD else 13), bg_w, title_h, font_title,
            _ALPHA_X0, _ALPHA_Y0, _ALPHA_CW, _ALPHA_CH,
            cells,
            bg_x, bg_y + bg_h - (60 if IS_FHD else 40), bg_w, hint_h, font_hint,
        )

    skin = ""

    def __init__(self, session):
        self.skin = scale_skin(self._make_skin())
        Screen.__init__(self, session)
        self.selected = 0

        self["title_label"] = Label(_b("Buchstabe w\xc3\xa4hlen"))
        self["selector"]    = Label("")
        self["hint_label"]  = Label(_b("OK = W\xc3\xa4hlen   |   EXIT = Abbrechen"))

        for i, ch in enumerate(_ALPHA_CHARS):
            self["cell_%d" % i] = Label(ch)

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions"],
            {
                "ok":     self.on_ok,
                "cancel": self.on_cancel,
                "up":     self.key_up,
                "down":   self.key_down,
                "left":   self.key_left,
                "right":  self.key_right,
            },
            1,
        )
        self.onShow.append(self._refresh)

    def _refresh(self):
        self._move_selector()
        self._update_colors()

    def _move_selector(self):
        try:
            r = self.selected // _ALPHA_COLS
            c = self.selected % _ALPHA_COLS
            x = _ALPHA_X0 + c * _ALPHA_CW
            y = _ALPHA_Y0 + r * _ALPHA_CH
            self["selector"].instance.move(scale_point(x, y))
        except Exception:
            pass

    def _update_colors(self):
        try:
            from enigma import gRGB
            for i in range(len(_ALPHA_CHARS)):
                col = gRGB(0xFF, 0xFF, 0xFF) if i == self.selected else gRGB(0x88, 0x88, 0x88)
                self["cell_%d" % i].instance.setForegroundColor(col)
        except Exception:
            pass

    def _select(self, idx):
        self.selected = idx % len(_ALPHA_CHARS)
        self._move_selector()
        self._update_colors()

    def key_right(self):
        self._select(self.selected + 1)

    def key_left(self):
        self._select(self.selected - 1)

    def key_down(self):
        new = self.selected + _ALPHA_COLS
        self._select(new if new < len(_ALPHA_CHARS) else self.selected % _ALPHA_COLS)

    def key_up(self):
        new = self.selected - _ALPHA_COLS
        self._select(new if new >= 0 else ((_ALPHA_ROWS - 1) * _ALPHA_COLS) + self.selected % _ALPHA_COLS)

    def on_ok(self):
        self.close(_ALPHA_CHARS[self.selected])

    def on_cancel(self):
        self.close(None)

    def doClose(self):
        try:
            Screen.doClose(self)
        except TypeError:
            pass


# ------------------------------------------------------------------
# Info-Screen (Zeigt Details und Laufzeit zu einer Episode als Popup)
# ------------------------------------------------------------------
class OeMediathekInfoScreen(_LcdIconSummaryMixin, Screen):

    @staticmethod
    def _make_skin():
        if IS_FHD:
            return """
        <screen name="OeMediathekInfoScreen" position="0,0" size="1920,1080" flags="wfNoBorder">
            <eLabel position="0,0" size="1920,1080" backgroundColor="#66000000" zPosition="-6" />
            <eLabel position="360,140" size="1200,800" backgroundColor="#33000000" zPosition="-5" />
            <widget name="title_label" position="400,170" size="1120,60" font="Regular;42" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1" />
            <widget name="duration_label" position="400,240" size="1120,40" font="Regular;28" halign="left" foregroundColor="#888888" backgroundColor="#33000000" transparent="1" />
            <eLabel position="400,300" size="1120,2" backgroundColor="#33FFFFFF" zPosition="-4" />
            <widget name="text_label" position="400,330" size="1120,520" font="Regular;36" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1" />
            <widget name="hint_label" position="400,870" size="1120,40" font="Regular;24" halign="center" valign="center" foregroundColor="#555555" backgroundColor="#33000000" transparent="1" />
        </screen>
            """
        else:
            return """
        <screen name="OeMediathekInfoScreen" position="0,0" size="1280,720" flags="wfNoBorder">
            <eLabel position="0,0" size="1280,720" backgroundColor="#66000000" zPosition="-6" />
            <eLabel position="240,93" size="800,534" backgroundColor="#33000000" zPosition="-5" />
            <widget name="title_label" position="266,113" size="746,40" font="Regular;28" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1" />
            <widget name="duration_label" position="266,160" size="746,26" font="Regular;18" halign="left" foregroundColor="#888888" backgroundColor="#33000000" transparent="1" />
            <eLabel position="266,200" size="746,1" backgroundColor="#33FFFFFF" zPosition="-4" />
            <widget name="text_label" position="266,220" size="746,346" font="Regular;24" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1" />
            <widget name="hint_label" position="266,580" size="746,26" font="Regular;16" halign="center" valign="center" foregroundColor="#555555" backgroundColor="#33000000" transparent="1" />
        </screen>
            """

    def __init__(self, session, title, description, duration):
        self.skin = scale_skin(self._make_skin())
        Screen.__init__(self, session)
        
        self["title_label"] = Label(_b(title))
        
        dur_str = _b("Laufzeit: ") + _b(duration)
        self["duration_label"] = Label(dur_str)
        
        self["text_label"] = ScrollLabel(_b(description))
        self["hint_label"] = Label(_b("Hoch/Runter = Scrollen   |   EXIT/INFO = Schlie\xc3\x9fen"))
        
        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "EPGSelectActions"],
            {
                "ok": self.close,
                "cancel": self.close,
                "info": self.close,
                "epg": self.close,
                "up": self.scroll_up,
                "down": self.scroll_down,
                "left": self.scroll_up,
                "right": self.scroll_down,
            },
            1
        )

    def scroll_up(self):
        self["text_label"].pageUp()

    def scroll_down(self):
        self["text_label"].pageDown()

    def doClose(self):
        try:
            Screen.doClose(self)
        except TypeError as e:
            _log("doClose TypeError: " + str(e))



# ------------------------------------------------------------------
# Download-Queue
# ------------------------------------------------------------------

def _release_download(download):
    """Nimmt einen Downloader aus der Liste der laufenden. Gibt False zurueck,
    wenn er schon entfernt war."""
    if download not in _active_downloads:
        return False
    _active_downloads.remove(download)
    return True


def _find_active_download(url):
    """Laufender Download dieser URL, waehrend der TS-Konvertierung nicht mehr."""
    for download in list(_active_downloads):
        if download._oem_queue_item["url"] == url and not download._converting:
            return download
    return None


def _get_cancel_choices():
    """Was sich einzeln abbrechen laesst: laufende Downloads und solche, die
    auf einen neuen Versuch warten. Liste von (Titel, Downloader oder Queue-Eintrag)."""
    with _dl_lock:
        choices = [(_b(dl.title), dl) for dl in _active_downloads]
        if _oem_retry_state.get("waiting"):
            choices += [(_b(item["title"]) + _b(" (wartet)"), item) for item in _download_queue if item.get("_oem_retry_count")]
    return choices


def _record_failure(title, short_reason):
    title = _b(title)
    _failed_downloads.append((title, short_reason))
    _oem_retry_state["last_error"] = "%s (%s)" % (title, short_reason) if title else short_reason
    _oem_retry_state["failed_count"] = len(_failed_downloads)
    _oem_retry_state["message"] = "Download fehlgeschlagen: %s" % short_reason


def _bg_download_done(download, fp):
    """on_done-Callback für Hintergrund-Downloads: konvertiert ggf. zu TS, dann Queue weiter."""
    cover_helper.save_for_download(fp, download._oem_queue_item.get("website"))
    if get_auto_convert() and fp and fp.lower().endswith(".mp4"):
        download._converting = True
        convert_mp4_to_ts(fp, on_done=lambda ts: _bg_convert_done(download), on_error=lambda e: _bg_convert_error(download, e))
    else:
        _bg_convert_done(download)


def _bg_convert_done(download):
    global _succeeded_downloads
    with _dl_lock:
        if _release_download(download):
            _succeeded_downloads += 1
            _queue_next()


def _bg_convert_error(download, err):
    """on_error-Callback von convert_mp4_to_ts(): Die eigentliche MP4 kam
    korrekt an, nur die anschliessende TS-Konvertierung ist gescheitert -
    trotzdem als Fehler verbuchen statt ihn stillschweigend zu verschlucken
    (vorher wurde hier nur _queue_next() aufgerufen, ohne jede Meldung)."""
    with _dl_lock:
        if _release_download(download):
            _record_failure(download.title, "TS-Konvertierung fehlgeschlagen")
            _queue_next()


# Retry-Status fuer automatische Wiederholungsversuche nach einem
# fehlgeschlagenen Download (siehe _queue_error) - wird vom
# Download-Manager zur Anzeige abgefragt (_oem_download_status).
_oem_retry_state = {"waiting": False, "until": 0, "attempt": 0, "message": "", "token": 0,
                    "max_attempts": MAX_QUEUE_RETRIES, "last_error": "", "failed_count": 0}


def _oem_download_status():
    return dict(_oem_retry_state)


def _oem_retry_now():
    """Startet einen wartenden automatischen Retry sofort und genau einmal."""
    with _dl_lock:
        if not _oem_retry_state.get("waiting"):
            return
        _oem_retry_state["token"] += 1
        _oem_retry_state["waiting"] = False
        _oem_retry_state["until"] = 0
        _oem_retry_state["message"] = "Erneuter Versuch wird gestartet ..."
        _queue_next()


def _cancel_current_download(download):
    """Bricht einen Download ab, download ist ein Wert aus _get_cancel_choices()."""
    global _download_queue
    with _dl_lock:
        if download in _active_downloads:
            download.cancel()
        elif any(x is download for x in _download_queue):
            _download_queue = [x for x in _download_queue if x is not download]
            if _oem_retry_state.get("waiting") and not any(x.get("_oem_retry_count") for x in _download_queue):
                _oem_retry_state["token"] += 1
                _oem_retry_state["waiting"] = False
                _oem_retry_state["until"] = 0
                _oem_retry_state["message"] = "Retry vom Benutzer abgebrochen."
                _queue_next()


def _cancel_all_downloads():
    global _download_queue, _user_cancelled_all, _failed_downloads, _succeeded_downloads
    with _dl_lock:
        _oem_retry_state["token"] += 1
        _oem_retry_state["waiting"] = False
        _oem_retry_state["until"] = 0
        _oem_retry_state["message"] = "Downloads vom Benutzer abgebrochen."
        _oem_retry_state["last_error"] = ""
        _oem_retry_state["failed_count"] = 0
        _download_queue = []
        _failed_downloads = []
        _succeeded_downloads = 0
        _user_cancelled_all = bool(_active_downloads)
        for download in _active_downloads:
            download.cancel()


def _cancel_queued_download(url):
    """Entfernt einen einzelnen, noch nicht gestarteten Eintrag aus der
    Warteschlange (per URL). Gibt True zurueck, wenn ein Eintrag entfernt
    wurde."""
    global _download_queue
    with _dl_lock:
        before = len(_download_queue)
        _download_queue = [e for e in _download_queue if e.get("url") != url]
        return len(_download_queue) != before


def _queue_next():
    """Startet Downloads aus der Queue, solange Plätze frei sind, oder meldet alle fertig."""
    global _bg_download_result, _user_cancelled_all
    with _dl_lock:
        if _oem_retry_state.get("waiting"):
            return
        while _download_queue and len(_active_downloads) < get_parallel_downloads():
            _start_download(_download_queue.pop(0))
        if _active_downloads or _download_queue:
            return
        _oem_retry_state["message"] = ""
        _oem_retry_state["attempt"] = 0
        if _user_cancelled_all:
            _bg_download_result = "cancelled"
            _user_cancelled_all = False
        elif _failed_downloads:
            # Mindestens ein Download ist endgueltig gescheitert - das darf
            # NICHT mehr mit "ok" ueberschrieben werden, sonst zeigt das
            # Plugin "Alle Downloads abgeschlossen" trotz echtem Fehler.
            first_title, first_reason = _failed_downloads[0]
            first = "%s (%s)" % (first_title, first_reason) if first_title else first_reason
            if len(_failed_downloads) == 1:
                summary = first
            else:
                summary = "%d fehlgeschlagen, u.a. %s" % (len(_failed_downloads), first)
            _bg_download_result = "err:" + summary
            if _succeeded_downloads:
                msg = "%d abgeschlossen, %s" % (_succeeded_downloads, summary)
                msg_type = _MessageBox.TYPE_WARNING
            else:
                msg = summary
                msg_type = _MessageBox.TYPE_ERROR
            _notify_downloads_done(msg, msg_type, 8)
        else:
            _bg_download_result = "ok"
            _notify_downloads_done()


def _start_download(item):
    """Nur aus _queue_next() aufrufen (_dl_lock ist dort gesperrt)."""
    dl = None
    try:
        dl = Downloader(
            item["url"],
            item["title"],
            topic=item.get("topic"),
            description=item.get("description"),
            duration=item.get("duration"),
            target_dir=item.get("target_dir"),
            subtitle_url=item.get("subtitle_url"),
            used_names=[os.path.splitext(x.filepath)[0] for x in _active_downloads],
        )
        dl.on_done = lambda fp: _bg_download_done(dl, fp)
        dl.on_error = lambda msg: _queue_error(dl, msg)
        dl.on_progress = lambda *a: None
        dl._oem_queue_item = item
        dl._converting = False
        _active_downloads.append(dl)
        dl.start()
        # Statusmeldung eines vorherigen Fehlers/Abbruchs nicht stehen lassen,
        # sobald ein neuer Download tatsaechlich anlaeuft - sonst zeigt der
        # Download-Manager z.B. "abgebrochen" noch an, waehrend laengst
        # weitere Downloads erfolgreich laufen.
        _oem_retry_state["message"] = ""
        _oem_retry_state["attempt"] = 0
    except Exception as e:
        _log("_start_download Fehler: " + _fmt_exc())
        _release_download(dl)
        _record_failure(item.get("title", ""), _classify_download_error(str(e))[1])


def _classify_download_error(text):
    """Ordnet eine Downloader-Fehlermeldung als permanent (ein Retry wuerde
    nichts aendern, z.B. FSK-Sperre oder out of memory bei einem zu grossen
    CMAF-Stream) oder temporaer (Timeout/5xx, ein erneuter Versuch kann
    klappen) ein. Gibt (is_permanent, kurzer_grund_fuer_die_anzeige) zurueck."""
    low = text.lower()
    if "403" in low:
        return True, "Zugriff verweigert / FSK-Sperre (HTTP 403)"
    if "404" in low:
        return True, "Stream/Auflösung nicht verfügbar (HTTP 404)"
    if "410" in low:
        return True, "Nicht mehr verfügbar (HTTP 410)"
    for code in ("400", "401", "451"):
        if code in low:
            return True, "Vom Server abgelehnt (HTTP %s)" % code
    if "out of memory" in low:
        return True, "Speicherfehler (out of memory)"
    if "keine videosegmente" in low:
        return True, "Kein gültiger Videostream"
    short = text.strip()
    if len(short) > 80:
        short = short[:77] + "..."
    return False, short


def _queue_error(download, msg):
    """on_error-Callback des Downloaders: Permanente Fehler (siehe
    _classify_download_error) sowie temporaere Fehler nach Ausschoepfen von
    MAX_QUEUE_RETRIES werden sofort als gescheitert verbucht und die Queue
    laeuft mit dem naechsten Eintrag weiter. Nur ein noch nicht ausgeschoepfter
    temporaerer Fehler wird mit steigendem Backoff (15/30/60s) automatisch
    erneut versucht, andere laufende Downloads laufen dabei weiter."""
    with _dl_lock:
        if not _release_download(download):
            return
        title = _b(download.title)
        # Benutzerabbruch am Flag des Downloaders erkennen, nicht am Meldungstext:
        # "Verbindung abgebrochen (keine Daten mehr empfangen)" ist ein echter
        # Fehler und muss wiederholt werden.
        if _user_cancelled_all or download._cancelled:
            # Kein Fehler-Eintrag, einfach mit der Queue weiter.
            _oem_retry_state["message"] = "Download abgebrochen: %s" % title if title else "Download abgebrochen."
            _queue_next()
            return
        item = download._oem_queue_item
        is_permanent, short_reason = _classify_download_error(str(msg))
        retry = int(item.get("_oem_retry_count", 0)) + 1
        if is_permanent or retry > MAX_QUEUE_RETRIES:
            # Endgueltig gescheitert, aber die Warteschlange macht garantiert weiter.
            _record_failure(title, short_reason)
            _queue_next()
            return
        item["_oem_retry_count"] = retry
        delay = min(60, 15 * (2 ** (retry - 1)))
        _download_queue.insert(0, item)
        _oem_retry_state["token"] += 1
        token = _oem_retry_state["token"]
        _oem_retry_state["waiting"] = True
        _oem_retry_state["until"]   = time.time() + delay
        _oem_retry_state["attempt"] = retry
        _oem_retry_state["message"] = "Download fehlgeschlagen, neuer Versuch in %d Sekunden." % delay

        def _retry_later():
            with _dl_lock:
                if _oem_retry_state.get("waiting") and _oem_retry_state.get("token") == token:
                    _oem_retry_state["waiting"] = False
                    _oem_retry_state["until"] = 0
                    _oem_retry_state["message"] = "Automatischer Retry wird gestartet ..."
                    _queue_next()
        timer = threading.Timer(delay, _retry_later)
        timer.daemon = True
        timer.start()


def _oem_queue_size_probe(item):
    """Ermittelt die Dateigroesse eines Queue-Eintrags per HEAD-Request im
    Hintergrund, ohne GUI oder Downloadthread zu blockieren. HLS-Playlists
    (.m3u8) haben keine sinnvolle Content-Length und werden ausgelassen."""
    def worker():
        size = 0
        try:
            url = item.get("url", "")
            if not url.split("?", 1)[0].lower().endswith((".m3u8", ".m3u")):
                size = int(get_content_length(url) or 0)
        except Exception:
            pass
        item["_oem_size"] = size
        item["_oem_size_ready"] = True
    t = threading.Thread(target=worker)
    t.daemon = True
    t.start()


def _enqueue_download(title, url, topic, description, duration, target_dir=None, subtitle_url=None, website=""):
    """Reiht einen Download ein und startet ihn sofort, falls gerade nichts
    laeuft. Gibt "queued", "started" oder "duplicate" zurueck."""
    global _user_cancelled_all, _failed_downloads, _succeeded_downloads
    entry = {
        "title":       title,
        "url":         url,
        "topic":       topic,
        "description": description,
        "duration":    duration,
        "target_dir":  target_dir,
        "subtitle_url": subtitle_url,
        "website":     website,
        "_oem_size":       0,
        "_oem_size_ready": False,
    }
    with _dl_lock:
        if _is_download_pending(url):
            return "duplicate"
        # Neuer Durchlauf aus komplettem Leerlauf: Fehler-/Erfolgszaehler des
        # vorigen Durchlaufs nicht mitschleppen (sonst bliebe z.B. ein alter
        # "last_error" auch nach erfolgreichen neuen Downloads stehen).
        if not _active_downloads and not _download_queue and not _oem_retry_state.get("waiting"):
            _failed_downloads = []
            _succeeded_downloads = 0
            _oem_retry_state["last_error"] = ""
            _oem_retry_state["failed_count"] = 0
        _user_cancelled_all = False
        _oem_queue_size_probe(entry)
        _download_queue.append(entry)
        _queue_next()
        return "queued" if any(x is entry for x in _download_queue) else "started"


def _is_download_pending(url):
    """True, wenn url gerade aktiv heruntergeladen wird oder noch in der
    Warteschlange steht (fuer das Download-Icon in der Episodenliste)."""
    if not url:
        return False
    if _find_active_download(url):
        return True
    for entry in _download_queue:
        if entry.get("url") == url:
            return True
    return False


def _fire_download_notification(message="Alle Downloads abgeschlossen", msg_type=None, timeout=5):
    """Läuft auf dem Enigma2-Hauptthread — zeigt Popup wenn Plugin geschlossen ist."""
    if _plugin_open:
        return
    try:
        from Tools.Notifications import AddPopup, current_notifications
        _id = "oemediathek_dl_done"
        AddPopup(message, msg_type if msg_type is not None else _MessageBox.TYPE_INFO, timeout=timeout, id=_id)

        def _set_title():
            global _notify_title_timers
            _notify_title_timers = []
            for entry in current_notifications:
                try:
                    if entry[0] == _id:
                        entry[1].origTitle = "\xc3\x96R Mediathek"
                        entry[1].setTitle("\xc3\x96R Mediathek")
                except Exception:
                    pass

        t = eTimer()
        t.callback.append(_set_title)
        t.start(100, True)
        _notify_title_timers.append(t)
    except Exception:
        pass


def _notify_downloads_done(message="Alle Downloads abgeschlossen", msg_type=None, timeout=5):
    """Wird aus dem Download-Thread aufgerufen — wechselt auf den Hauptthread."""
    if _plugin_open:
        return
    try:
        from twisted.internet import reactor
        reactor.callFromThread(_fire_download_notification, message, msg_type, timeout)
    except Exception:
        pass


# ------------------------------------------------------------------
# Hauptmenü – Vollbild-Kachelansicht mit Logos (Card Layout)
# ------------------------------------------------------------------
class OeMediathekMainScreen(_LcdIconSummaryMixin, Screen):

    _MAX_PAGE_DOTS = 8  # grosszuegiger Puffer, aktuell 3 Seiten (29 Sender / 12 pro Seite)

    @staticmethod
    def _make_skin():
        tiles_bg = ""
        logos    = ""
        page_dots = ""
        for i in range(OeMediathekMainScreen._MAX_PAGE_DOTS):
            # Position/Groesse wird bei jedem Seitenwechsel per _update_page_dots()
            # neu berechnet (Anzahl+Reihenfolge haengt von SOURCES/TILES_PER_PAGE ab),
            # hier nur als verstecktes Platzhalter-Widget angelegt.
            page_dots += '<widget name="page_dot_%d" position="0,0" size="1,1" backgroundColor="#44FFFFFF" zPosition="1" transparent="0" />\n' % i
        for r in range(TILE_ROWS):
            for c in range(TILE_COLS):
                i   = r * TILE_COLS + c
                tx  = _TX[c]
                ty  = _TY[r]
                # Logo vertikal zentriert in der Kachel (xpicons 220x132 / HD: 140x84)
                lw, lh = (220, 132) if IS_FHD else (140, 84)
                lx  = tx + (TILE_W - lw) // 2
                ly  = ty + (TILE_H - lh) // 2
                # tile_bg_X als benanntes Widget damit hide()/show() moeglich ist
                tiles_bg += '<widget name="tile_bg_%d" position="%d,%d" size="%d,%d" backgroundColor="#1A000000" zPosition="-4" />\n' \
                            % (i, tx, ty, TILE_W, TILE_H)
                logos    += '<widget name="logo_%d" position="%d,%d" size="%d,%d" alphatest="blend" scale="1" transparent="1" zPosition="1" />\n' \
                            % (i, lx, ly, lw, lh)

        if IS_FHD:
            sw, sh    = 1920, 1080
            hdr_y, hdr_h = 30, 80
            font_title   = 44
            bar_y, bar_h = 960, 100
            font_hint    = 32
            font_page    = 36
            hint_w       = 1560
            page_x, page_w = 1620, 240
        else:
            sw, sh    = 1280, 720
            hdr_y, hdr_h = 20, 53
            font_title   = 29
            bar_y, bar_h = 640, 66
            font_hint    = 21
            font_page    = 24
            hint_w       = 1040
            page_x, page_w = 1080, 160

        margin = 30

        if IS_FHD:
            return """
        <screen name="OeMediathekMainScreen" position="0,0" size="%d,%d" flags="wfNoBorder">
            <eLabel position="0,0" size="%d,%d" backgroundColor="#33000000" zPosition="-6" />
            <eLabel position="%d,%d" size="%d,%d" backgroundColor="#33000000" zPosition="-5" />
            <widget name="title_label" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1" />
            <widget name="selector" position="%d,%d" size="%d,%d" backgroundColor="#00253850" zPosition="-3" />
            %s%s%s
            <eLabel position="30,960" size="1860,100" backgroundColor="#1A000000" zPosition="-5" />
            <eLabel position="50,980" size="8,60" backgroundColor="#1AEE0000" zPosition="2" />
            <widget name="hint_red"    position="68,960"   size="244,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <eLabel position="337,980" size="8,60" backgroundColor="#1A00AA00" zPosition="2" />
            <widget name="hint_green"  position="355,960"  size="214,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_ok"     position="594,960"  size="215,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_ch"     position="834,960"  size="355,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_nav"    position="1214,960" size="255,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <eLabel position="1494,980" size="8,60" backgroundColor="#FFD700" zPosition="2" />
            <widget name="hint_yellow" position="1512,960" size="220,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="page_label"  position="1761,960" size="90,100"  font="Regular;28" halign="right" valign="center" foregroundColor="#AAAAAA" backgroundColor="#1A000000" transparent="1" />
            <widget name="version_label" position="1530,30" size="330,80" font="Regular;24" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1" />
        </screen>
        """ % (
                sw, sh, sw, sh,
                margin, hdr_y, sw - 2 * margin, hdr_h,
                margin, hdr_y, sw - 2 * margin, hdr_h, font_title,
                _TX[0], _TY[0], TILE_W, TILE_H,
                tiles_bg, logos, page_dots,
            )
        else:
            return """
        <screen name="OeMediathekMainScreen" position="0,0" size="%d,%d" flags="wfNoBorder">
            <eLabel position="0,0" size="%d,%d" backgroundColor="#33000000" zPosition="-6" />
            <eLabel position="%d,%d" size="%d,%d" backgroundColor="#33000000" zPosition="-5" />
            <widget name="title_label" position="%d,%d" size="%d,%d" font="Regular;%d" halign="center" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1" />
            <widget name="selector" position="%d,%d" size="%d,%d" backgroundColor="#00253850" zPosition="-3" />
            %s%s%s
            <eLabel position="30,634" size="1220,60" backgroundColor="#1A000000" zPosition="-5" />
            <eLabel position="33,649" size="5,30" backgroundColor="#1AEE0000" zPosition="2" />
            <widget name="hint_red"    position="42,634"  size="162,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <eLabel position="222,649" size="5,30" backgroundColor="#1A00AA00" zPosition="2" />
            <widget name="hint_green"  position="235,634" size="142,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_ok"     position="395,634" size="143,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_ch"     position="556,634" size="237,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_nav"    position="811,634" size="170,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <eLabel position="999,649" size="5,30" backgroundColor="#FFD700" zPosition="2" />
            <widget name="hint_yellow" position="1012,634" size="140,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1" />
            <widget name="page_label"  position="1170,634" size="80,60"  font="Regular;21" halign="right" valign="center" foregroundColor="#AAAAAA" backgroundColor="#1A000000" transparent="1" />
            <widget name="version_label" position="1010,20" size="220,53" font="Regular;16" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1" />
        </screen>
        """ % (
                sw, sh, sw, sh,
                margin, hdr_y, sw - 2 * margin, hdr_h,
                margin, hdr_y, sw - 2 * margin, hdr_h, font_title,
                _TX[0], _TY[0], TILE_W, TILE_H,
                tiles_bg, logos, page_dots,
            )

    def __init__(self, session):
        global _plugin_open
        _plugin_open = True
        self.skin = scale_skin(self._make_skin())
        _log("MainScreen init")
        Screen.__init__(self, session)
        self.onClose.append(self.__on_plugin_close)
        self.session       = session
        self.selected      = 0
        self.main_page     = 0
        self._sort_mode    = False   # Sortiermodus aktiv?
        self._sort_grabbed = None    # Index der angefassten Kachel (None = noch nichts gegriffen)
        self._sort_order_backup = None  # Backup der Reihenfolge fuer Reset

        # Als String gemerkt (nicht als eServiceReference-Objekt): der String ist
        # unveraenderlich und uebersteht Screen-/GC-Zyklen ohne Risiko einer stillen
        # Inkonsistenz des zugrundeliegenden SWIG/C++-Objekts, siehe __on_plugin_close.
        self._paused_live_ref_str = None
        if not get_live_tv_background():
            try:
                ref = session.nav.getCurrentlyPlayingServiceReference()
                if ref is not None:
                    self._paused_live_ref_str = ref.toString()
            except Exception:
                self._paused_live_ref_str = None

        self["title_label"]  = Label(_b("\xc3\x96R Mediathek"))
        self["selector"]     = Label("")
        self["hint_red"]     = Label(_b("Sortieren"))
        self["hint_green"]   = Label(_b("Einstellungen"))
        self["hint_ok"]      = Label(_b("OK = \xc3\x96ffnen"))
        self["hint_ch"]      = Label(_b("CH+/- = Seite bl\xc3\xa4ttern"))
        self["hint_nav"]     = Label(_b("EXIT = Beenden"))
        self["hint_yellow"]  = Label(_b(""))
        self["page_label"]   = Label("")
        self["version_label"] = Label(_b("v" + PLUGIN_VERSION))

        for i in range(TILES_PER_PAGE):
            try:
                self["logo_%d" % i] = _Pixmap() if _Pixmap else Label("")
            except Exception:
                self["logo_%d" % i] = Label("")
            self["tile_bg_%d" % i] = Label("")

        for i in range(self._MAX_PAGE_DOTS):
            self["page_dot_%d" % i] = Label(_b(""))
            self["page_dot_%d" % i].hide()

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "WizardActions",
             "ChannelSelectBaseActions", "ColorActions"],
            {
                "ok":           self.on_ok,
                "cancel":       self.on_cancel,
                "up":           self.key_up,
                "down":         self.key_down,
                "left":         self.key_left,
                "right":        self.key_right,
                "nextBouquet":  self.page_next,
                "prevBouquet":  self.page_prev,
                "red":          self.key_red,
                "green":        self.key_green,
                "yellow":       self.open_download_manager,
            },
            -1,
        )
        self.onShow.append(self.__on_show)
        _log("MainScreen init OK")

    def __on_plugin_close(self):
        global _plugin_open, _restore_live_timers
        _plugin_open = False
        if getattr(self, "_paused_live_ref_str", None):
            ref_str = self._paused_live_ref_str
            session = self.session
            # Gemerkten Live-TV-Service wiederherstellen. Der schwarze Platzhalter-Clip
            # (black_background.mp4, Typ 4097/GStreamer) belegt bis zum Teardown noch den
            # DVB-Hardware-Decoder (Typ 1 fuer Live-TV) - stopService() gibt ihn explizit
            # frei, die eTimer-Verzoegerung gibt dem asynchronen C++-Teardown zusaetzlich
            # etwas Zeit. eTimer statt reactor.callLater: Twisted-Reactor feuerte unter
            # OpenATV/Python 3.13 nicht zuverlaessig (kein Fehler, Callback lief teils
            # einfach nicht) - eTimer laeuft ueber den eApp-Mainloop, der garantiert
            # weiterlaeuft. Referenz als String statt als eServiceReference-Objekt gemerkt
            # und hier frisch rekonstruiert, um jede Abhaengigkeit von der Lebensdauer des
            # urspruenglichen SWIG-Objekts auszuschliessen.
            try:
                session.nav.stopService()
            except Exception:
                pass

            def _restore():
                global _restore_live_timers
                _restore_live_timers = []
                try:
                    session.nav.playService(eServiceReference(ref_str))
                except Exception:
                    _log("__on_plugin_close: verzoegerter playService Fehler: " + _fmt_exc())

            t = eTimer()
            t.callback.append(_restore)
            t.start(300, True)
            _restore_live_timers.append(t)
            self._paused_live_ref_str = None
        if getattr(self, "_dl_poll_timer", None):
            try:
                self._dl_poll_timer.stop()
            except Exception:
                pass
            self._dl_poll_timer = None

    def __on_show(self):
        if not get_live_tv_background():
            # Bei jedem Rueckkehren ins Hauptmenue erneut abspielen - einzelne
            # Listen-/Kachel-Widgets haben eigene halbtransparente Hintergrundfarben
            # und blenden unabhaengig vom Root-Layer direkt gegen die Video-Ebene,
            # ein blosses stopService() lasst dort ein haengengebliebenes Standbild
            # durchscheinen. Der schwarze Platzhalter-Clip ersetzt die Video-Ebene
            # komplett statt sie nur zu verdecken.
            try:
                self.session.nav.playService(black_background_ref())
            except Exception:
                pass
        try:
            self._refresh_page()
        except Exception as e:
            _log("MainScreen onShow: " + str(e))
        self._update_download_hint()
        self._update_legend()

    def _update_download_hint(self):
        n = len(_download_queue) + len(_active_downloads)
        if n:
            self["hint_yellow"].setText(_b("Downloads (%d)" % n))
            if not getattr(self, "_dl_poll_timer", None):
                self._dl_poll_timer = eTimer()
                self._dl_poll_timer.callback.append(self._update_download_hint)
            self._dl_poll_timer.start(2000, True)
        else:
            self["hint_yellow"].setText(_b(""))
            if getattr(self, "_dl_poll_timer", None):
                try:
                    self._dl_poll_timer.stop()
                except Exception:
                    pass
                self._dl_poll_timer = None

    def open_download_manager(self):
        if not (_active_downloads or _download_queue):
            return
        self.session.open(
            OeMediathekDownloadManagerScreen,
            lambda: list(_active_downloads),
            lambda: _download_queue,
            _cancel_all_downloads,
            _cancel_current_download,
            _get_cancel_choices,
            OeMediathekPickerScreen,
            _oem_download_status,
            _oem_retry_now,
        )

    def _refresh_page(self):
        """Kacheln und Logos der aktuellen Seite neu befuellen."""
        offset = self.main_page * TILES_PER_PAGE
        for i in range(TILES_PER_PAGE):
            src_idx = offset + i
            has_src = src_idx < len(SOURCES)
            # Logo leeren
            try:
                self["logo_%d" % i].instance.setPixmap(None)
            except Exception:
                pass
            # Kachelhintergrund und Logo ein- oder ausblenden
            try:
                if has_src:
                    self["tile_bg_%d" % i].instance.show()
                    self["logo_%d" % i].instance.show()
                else:
                    self["tile_bg_%d" % i].instance.hide()
                    self["logo_%d" % i].instance.hide()
            except Exception:
                pass

        total_pages = (len(SOURCES) + TILES_PER_PAGE - 1) // TILES_PER_PAGE
        self["page_label"].setText("%d / %d" % (self.main_page + 1, total_pages))

        self._move_selector()
        self._update_page_dots(total_pages)
        self._load_logos_page(self.main_page)

    def _update_page_dots(self, total_pages):
        """Zentrierte Pillen-Anzeige zwischen Kacheln und Fussleiste - wachsen
        dynamisch (schmaler Punkt -> breite Pille bei der aktiven Seite) bei
        konstantem Abstand. Positionen werden aus der tatsaechlichen Seiten-
        zahl berechnet, damit die Gruppe immer zentriert bleibt, auch wenn
        SOURCES irgendwann mehr/weniger Seiten ergibt."""
        total_pages = max(1, min(total_pages, self._MAX_PAGE_DOTS))
        sw      = 1920 if IS_FHD else 1280
        w_act   = 32 if IS_FHD else 21
        w_inact = 10 if IS_FHD else 7
        gap     = 12 if IS_FHD else 8
        h       = 6 if IS_FHD else 4
        y       = 889 if IS_FHD else 583

        if total_pages <= 1:
            for i in range(self._MAX_PAGE_DOTS):
                self["page_dot_%d" % i].hide()
            return

        from enigma import gRGB
        # Alpha bei Enigma2 invertiert: 0x00 = voll deckend, 0xFF = voll
        # transparent (siehe _set_selector_color) - deshalb 0x00 fuer die
        # opake aktive Pille, 0x44 fuer die dezent-transluzenten Punkte.
        col_active   = gRGB(0x25, 0x38, 0x50, 0x00)  # wie der Auswahlbalken (selector)
        col_inactive = gRGB(0xFF, 0xFF, 0xFF, 0x44)

        total_w = w_act + (total_pages - 1) * (w_inact + gap)
        x = (sw - total_w) // 2

        for i in range(self._MAX_PAGE_DOTS):
            widget = self["page_dot_%d" % i]
            if i >= total_pages:
                widget.hide()
                continue
            is_active = (i == self.main_page)
            w = w_act if is_active else w_inact
            try:
                widget.instance.resize(scale_size(w, h))
                widget.instance.move(scale_point(x, y))
                widget.instance.setBackgroundColor(col_active if is_active else col_inactive)
                widget.instance.invalidate()
                widget.show()
            except Exception:
                pass
            x += w + gap

    def _load_logos_page(self, page):
        if not _LoadPixmap:
            return
        offset = page * TILES_PER_PAGE
        for i in range(TILES_PER_PAGE):
            src_idx = offset + i
            if src_idx >= len(SOURCES):
                break
            _, _, logo = SOURCES[src_idx]
            if not logo:
                continue
            path = os.path.join(LOGO_DIR, logo)
            if not os.path.exists(path):
                _log("Logo fehlt: " + path)
                continue
            try:
                pix = _LoadPixmap(path)
                if pix:
                    self["logo_%d" % i].instance.setPixmap(pix)
            except Exception as e:
                _log("Logo %d Fehler: " % i + str(e))

    def _move_selector(self):
        try:
            tile_idx = self.selected % TILES_PER_PAGE
            x, y = TILE_POSITIONS[tile_idx]
            self["selector"].instance.move(scale_point(x, y))
        except Exception as e:
            _log("selector: " + str(e))

    def _set_selector_color(self, grabbed):
        """Selektor-Farbe: Gelb-transparent wenn Kachel gegriffen, sonst Grau-transparent."""
        try:
            from enigma import gRGB
            if grabbed:
                col = gRGB(0xFF, 0xD7, 0x00, 0x55)  # Gelb, halbtransparent (alpha=0x55)
            else:
                col = gRGB(0x25, 0x38, 0x50, 0x00)  # Blau, vollständig opak (wie Listenbalken)
            self["selector"].instance.setBackgroundColor(col)
            self._move_selector()
            try:
                self["selector"].instance.invalidate()
            except Exception:
                pass
        except Exception as e:
            _log("selector color: " + str(e))

    def _update_legend(self):
        """Legende je nach Modus aktualisieren."""
        if not self._sort_mode:
            self["hint_red"].setText(_b("Sortieren"))
            self["hint_green"].setText(_b("Einstellungen"))
            self["hint_ok"].setText(_b("OK = \xc3\x96ffnen"))
            self["hint_ch"].setText(_b("CH+/- = Seite bl\xc3\xa4ttern"))
            self["hint_nav"].setText(_b("EXIT = Beenden"))
        elif self._sort_grabbed is None:
            # Sortiermodus, noch nichts gegriffen
            self["hint_red"].setText(_b("Fertig"))
            self["hint_green"].setText(_b("R\xc3\xbcckg\xc3\xa4ngig"))
            self["hint_ok"].setText(_b("OK = Greifen"))
            self["hint_ch"].setText(_b("CH+/- = Seite bl\xc3\xa4ttern"))
            self["hint_nav"].setText(_b("EXIT = Abbrechen"))
        else:
            # Kachel gegriffen
            self["hint_red"].setText(_b("Fertig"))
            self["hint_green"].setText(_b("R\xc3\xbcckg\xc3\xa4ngig"))
            self["hint_ok"].setText(_b("OK = Ablegen"))
            self["hint_ch"].setText(_b("CH+/- = Seite bl\xc3\xa4ttern"))
            self["hint_nav"].setText(_b("EXIT = Abbrechen"))

    # ------------------------------------------------------------------
    # Sortiermodus
    # ------------------------------------------------------------------
    _ORDER_FILE = "/etc/enigma2/oemediathek_order.json"

    @staticmethod
    def _save_order():
        try:
            import json as _json
            order = [s[0] for s in SOURCES]
            with open(OeMediathekMainScreen._ORDER_FILE, "wb") as f:
                f.write(_json.dumps(order).encode("utf-8"))
            _log("Reihenfolge gespeichert")
        except Exception as e:
            _log("Reihenfolge speichern Fehler: " + str(e))

    @staticmethod
    def load_order():
        """Gespeicherte Reihenfolge auf SOURCES anwenden (beim Start aufrufen)."""
        try:
            import json as _json
            if not os.path.exists(OeMediathekMainScreen._ORDER_FILE):
                return
            with io.open(OeMediathekMainScreen._ORDER_FILE, "r", encoding="utf-8") as f:
                order = _json.load(f)
            name_to_src = {s[0]: s for s in SOURCES}
            reordered = []
            for name in order:
                if name in name_to_src:
                    reordered.append(name_to_src[name])
            # Sender die neu dazugekommen sind (nicht in der gespeicherten Reihenfolge) hinten anhaengen
            existing = set(order)
            for s in SOURCES:
                if s[0] not in existing:
                    reordered.append(s)
            SOURCES[:] = reordered
            _log("Reihenfolge geladen")
        except Exception as e:
            _log("Reihenfolge laden Fehler: " + str(e))

    def key_red(self):
        if not self._sort_mode:
            # Sortiermodus einschalten
            self._sort_mode = True
            self._sort_grabbed = None
            self._sort_order_backup = list(SOURCES)
            _log("Sortiermodus ein")
        else:
            # Sortiermodus verlassen und Reihenfolge speichern
            self._sort_mode = False
            self._sort_grabbed = None
            self._sort_order_backup = None
            self._set_selector_color(False)
            self._save_order()
            _log("Sortiermodus aus, Reihenfolge gespeichert")
        self._refresh_page()
        self._update_legend()

    def key_green(self):
        if self._sort_mode:
            # Reset auf Ausgangsreihenfolge
            SOURCES[:] = self._sort_order_backup
            self._sort_grabbed = None
            self._set_selector_color(False)
            self._refresh_page()
            self._update_legend()
            _log("Sortierung zurueckgesetzt")
        else:
            self.open_settings()

    def _sort_move(self, new_idx):
        """Kachel von self._sort_grabbed an new_idx einf\xc3\xbcgen (alle anderen rutschen)."""
        src = self._sort_grabbed
        if src == new_idx:
            self.selected = new_idx
            new_page = new_idx // TILES_PER_PAGE
            if new_page != self.main_page:
                self.main_page = new_page
                self._refresh_page()
            else:
                self._move_selector()
            return
        item = SOURCES.pop(src)
        SOURCES.insert(new_idx, item)
        self._sort_grabbed = new_idx
        self.selected = new_idx
        new_page = new_idx // TILES_PER_PAGE
        if new_page != self.main_page:
            self.main_page = new_page
        self._refresh_page()

    def on_cancel(self):
        if self._sort_mode:
            # Sortiermodus abbrechen ohne speichern
            if self._sort_order_backup is not None:
                SOURCES[:] = self._sort_order_backup
            self._sort_mode = False
            self._sort_grabbed = None
            self._sort_order_backup = None
            self._set_selector_color(False)
            self._refresh_page()
            self._update_legend()
        else:
            self.close()

    def doClose(self):
        if self._sort_mode and self._sort_order_backup is not None:
            SOURCES[:] = self._sort_order_backup
            _log("doClose: Sortiermodus verworfen")
        try:
            Screen.doClose(self)
        except TypeError as e:
            _log("doClose TypeError: " + str(e))

    def _select(self, idx):
        if idx < 0 or idx >= len(SOURCES):
            return
        if self._sort_mode and self._sort_grabbed is not None:
            self._sort_move(idx)
        else:
            self.selected = idx
            self._move_selector()

    def page_next(self):
        total_pages = (len(SOURCES) + TILES_PER_PAGE - 1) // TILES_PER_PAGE
        new_page = (self.main_page + 1) % total_pages
        new_idx = new_page * TILES_PER_PAGE
        if self._sort_mode and self._sort_grabbed is not None:
            self._sort_move(new_idx)
        else:
            self.main_page = new_page
            self.selected = new_idx
            self._refresh_page()

    def page_prev(self):
        total_pages = (len(SOURCES) + TILES_PER_PAGE - 1) // TILES_PER_PAGE
        new_page = (self.main_page - 1) % total_pages
        new_idx = new_page * TILES_PER_PAGE
        if self._sort_mode and self._sort_grabbed is not None:
            self._sort_move(new_idx)
        else:
            self.main_page = new_page
            self.selected = new_idx
            self._refresh_page()

    def key_right(self):
        tile_idx = self.selected % TILES_PER_PAGE
        col = tile_idx % TILE_COLS
        # Bei unvollstaendiger letzter Zeile (Kachelanzahl kein Vielfaches von
        # TILE_COLS) steht die letzte Kachel nicht zwingend in der letzten Spalte -
        # "at_end" faengt diesen Fall ab, sonst greift der Wrap-Around nie.
        at_end = self.selected == len(SOURCES) - 1
        if col == TILE_COLS - 1 or at_end:
            if not get_tile_wrap_lr():
                row = tile_idx // TILE_COLS
                new = self.main_page * TILES_PER_PAGE + row * TILE_COLS
                self._select(new)
            else:
                new = self.selected + 1
                if new >= len(SOURCES):
                    new = 0
                new_page = new // TILES_PER_PAGE
                self.main_page = new_page
                self.selected = new
                self._refresh_page()
        else:
            new = self.selected + 1
            if new < len(SOURCES):
                self._select(new)

    def key_left(self):
        tile_idx = self.selected % TILES_PER_PAGE
        col = tile_idx % TILE_COLS
        if col == 0:
            if not get_tile_wrap_lr():
                row = tile_idx // TILE_COLS
                new = self.main_page * TILES_PER_PAGE + row * TILE_COLS + (TILE_COLS - 1)
                if new >= len(SOURCES):
                    new = len(SOURCES) - 1
                self._select(new)
            else:
                new = self.selected - 1
                if new < 0:
                    new = len(SOURCES) - 1
                new_page = new // TILES_PER_PAGE
                self.main_page = new_page
                self.selected = new
                self._refresh_page()
        else:
            self._select(self.selected - 1)

    def key_down(self):
        tile_idx = self.selected % TILES_PER_PAGE
        row = tile_idx // TILE_COLS
        col = tile_idx % TILE_COLS
        new_tile = ((row + 1) % TILE_ROWS) * TILE_COLS + col
        new = self.main_page * TILES_PER_PAGE + new_tile
        if new >= len(SOURCES):
            new = self.main_page * TILES_PER_PAGE + col
        self._select(new)

    def key_up(self):
        tile_idx = self.selected % TILES_PER_PAGE
        row = tile_idx // TILE_COLS
        col = tile_idx % TILE_COLS
        new_tile = ((row - 1) % TILE_ROWS) * TILE_COLS + col
        new = self.main_page * TILES_PER_PAGE + new_tile
        if new >= len(SOURCES):
            new = self.main_page * TILES_PER_PAGE + col
        self._select(new)

    def on_ok(self):
        if self._sort_mode:
            if self._sort_grabbed is None:
                # Kachel greifen
                self._sort_grabbed = self.selected
                self._set_selector_color(True)
                _log("Sortierung: gegriffen idx=%d" % self.selected)
            else:
                # Kachel ablegen
                self._sort_grabbed = None
                self._set_selector_color(False)
                _log("Sortierung: abgelegt idx=%d" % self.selected)
            self._update_legend()
            return
        try:
            name, loader, _ = SOURCES[self.selected]
            _log("Oeffne: " + name)
            if loader is None:
                self.session.open(OeMediathekLiveScreen)
            elif loader is _LIVESTREAMS:
                self.session.open(OeMediathekLivestreamScreen)
            elif loader is _UHD_KACHEL:
                self.session.open(OeMediathekZdfUhdScreen)
            else:
                self.session.open(OeMediathekScreen, name, loader)
        except Exception:
            _log("on_ok: " + _fmt_exc())

    def open_settings(self):
        try:
            self.session.open(OeMediathekSettingsScreen)
        except Exception:
            _log("open_settings: " + _fmt_exc())


# ------------------------------------------------------------------
# Suchverlauf-Screen  (Vorschalt-Dialog vor der Tastatur)
# ------------------------------------------------------------------
class OeMediathekSearchHistoryScreen(_LcdIconSummaryMixin, _CustomListMixin, Screen):

    _CL_ROWS    = _SH_LIST_ROWS
    _NEW_SEARCH = ">> Neue Suche..."

    @staticmethod
    def _make_skin():
        if IS_FHD:
            lx, ly0, lw, rh, rf = 600, 320, 720, 56, 34
        else:
            lx, ly0, lw, rh, rf = 400, 213, 480, 37, 22
        rows = _SH_LIST_ROWS
        list_xml = ""
        for i in range(rows):
            y = ly0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw, lbx=lx + 12, lbw=lw - 12, rh=rh, rf=rf)

        if IS_FHD:
            return (
                '<screen name="OeMediathekSearchHistoryScreen" position="0,0" size="1920,1080" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1920,1080" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="560,200" size="800,680" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="600,230" size="720,60" font="Regular;38" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="600,306" size="720,2" backgroundColor="#33FFFFFF" zPosition="-4"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1330,320" size="6,392" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1330,320" size="6,56" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="560,770" size="800,110" backgroundColor="#1A000000" zPosition="-4"/>'
                '<eLabel position="580,790" size="8,60" backgroundColor="#1AEE0000" zPosition="2"/>'
                '<widget name="hint_red"   position="598,770" size="260,110" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_ok"    position="800,770" size="260,110" font="Regular;32" halign="center" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_label" position="560,770" size="780,110" font="Regular;32" halign="right" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )
        else:
            return (
                '<screen name="OeMediathekSearchHistoryScreen" position="0,0" size="1280,720" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1280,720" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="373,133" size="534,453" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="400,153" size="480,40" font="Regular;25" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="400,204" size="480,1" backgroundColor="#33FFFFFF" zPosition="-4"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="890,213" size="4,259" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="890,213" size="4,37" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="373,513" size="534,73" backgroundColor="#1A000000" zPosition="-4"/>'
                '<eLabel position="387,527" size="5,40" backgroundColor="#1AEE0000" zPosition="2"/>'
                '<widget name="hint_red"   position="399,513" size="170,73" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_ok"    position="533,513" size="170,73" font="Regular;21" halign="center" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_label" position="373,513" size="520,73" font="Regular;21" halign="right" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )

    def __init__(self, session):
        self.skin = scale_skin(self._make_skin())
        Screen.__init__(self, session)
        self._sb_x  = 1330 if IS_FHD else 890
        self._sb_y0 = 320 if IS_FHD else 213
        self._sb_rh = 56 if IS_FHD else 37
        self._cl_init()

        self["title_label"] = Label(_b("Letzte Suchen"))
        self["hint_red"]    = Label(_b("L\xc3\xb6schen"))
        self["hint_ok"]     = Label(_b("OK = Ausw\xc3\xa4hlen"))
        self["hint_label"]  = Label(_b("EXIT = Abbrechen"))

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "ListboxActions"],
            {
                "ok":           self.on_ok,
                "cancel":       self.on_cancel,
                "red":          self.on_delete,
                "up":           self.on_up,
                "down":         self.on_down,
                "upRepeated":   self.on_up,
                "downRepeated": self.on_down,
                "left":         self.on_page_up,
                "right":        self.on_page_down,
                "pageUp":       self.on_page_up,
                "pageDown":     self.on_page_down,
            },
            1,
        )
        self.onShow.append(self._populate)

    def _populate(self):
        history = load_search_history()
        entries = [self._NEW_SEARCH] + history
        self._set_list([_b(e) for e in entries])
        self._on_selection_changed()

    def _on_selection_changed(self):
        sel = self._get_list_current()
        try:
            text = sel.decode("utf-8", "replace") if sel else ""
        except Exception:
            text = str(sel) if sel else ""
        if text == self._NEW_SEARCH:
            self["hint_red"].setText(_b(""))
        else:
            self["hint_red"].setText(_b("L\xc3\xb6schen"))

    def on_up(self):
        self._list_step(-1)
        self._on_selection_changed()

    def on_down(self):
        self._list_step(1)
        self._on_selection_changed()

    def on_page_up(self):
        self._list_page(-1)
        self._on_selection_changed()

    def on_page_down(self):
        self._list_page(1)
        self._on_selection_changed()

    def on_ok(self):
        sel = self._get_list_current()
        if sel is None:
            self.close(None)
            return
        try:
            text = sel.decode("utf-8", "replace")
        except Exception:
            text = str(sel)
        if text == self._NEW_SEARCH:
            self.close("__new__")
        else:
            self.close(text)

    def on_delete(self):
        sel = self._get_list_current()
        if sel is None:
            return
        try:
            text = sel.decode("utf-8", "replace")
        except Exception:
            text = str(sel)
        if text == self._NEW_SEARCH:
            return
        from mediathek import load_search_history, SEARCH_HISTORY_FILE
        import json as _json
        history = load_search_history()
        history = [e for e in history if e != text]
        try:
            with open(SEARCH_HISTORY_FILE, "wb") as f:
                f.write(_json.dumps(history, ensure_ascii=False).encode("utf-8"))
        except Exception:
            pass
        self._populate()

    def on_cancel(self):
        self.close(None)

    def doClose(self):
        try:
            Screen.doClose(self)
        except TypeError:
            pass


# ------------------------------------------------------------------
# Generisches Auswahl-Popup  (Datum, Qualität, …)
# ------------------------------------------------------------------

class OeMediathekPickerScreen(_LcdIconSummaryMixin, _CustomListMixin, Screen):
    """Auswahl-Popup — Panel-Höhe passt sich automatisch der Eintragsanzahl an."""

    _CL_ROWS = 8  # Klassenwert, wird pro Instanz überschrieben

    @staticmethod
    def _build_skin(rows):
        if IS_FHD:
            px, pw  = 560, 800
            lx, lw  = 600, 720
            rh, rf  = 56, 34
            tf, hf  = 38, 32
            hint_h  = 104
            sep_h   = 2
            ph      = rows * rh + 258
            py      = max(80, (1080 - ph) // 2)
            title_y = py + 30
            sep_y   = py + 100
            list_y0 = py + 114
            hint_y  = list_y0 + rows * rh + 10
            sz      = "1920,1080"
        else:
            px, pw  = 373, 534
            lx, lw  = 400, 480
            rh, rf  = 37, 22
            tf, hf  = 25, 21
            hint_h  = 70
            sep_h   = 1
            ph      = rows * rh + 174
            py      = max(53, (720 - ph) // 2)
            title_y = py + 20
            sep_y   = py + 68
            list_y0 = py + 77
            hint_y  = list_y0 + rows * rh + 7
            sz      = "1280,720"

        list_xml = ""
        for i in range(rows):
            y = list_y0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw, lbx=lx+12, lbw=lw-12, rh=rh, rf=rf)

        sb_x = (1330 if IS_FHD else 890)
        sb_w = (6 if IS_FHD else 4)

        return (
            '<screen name="OeMediathekPickerScreen" position="0,0" size="{sz}" flags="wfNoBorder">'
            '<eLabel position="0,0" size="{sz}" backgroundColor="#66000000" zPosition="-6"/>'
            '<eLabel position="{px},{py}" size="{pw},{ph}" backgroundColor="#33000000" zPosition="-5"/>'
            '<widget name="title_label" position="{lx},{ty}" size="{lw},{rh}" font="Regular;{tf}" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
            '<eLabel position="{lx},{sy}" size="{lw},{sh}" backgroundColor="#33FFFFFF" zPosition="-4"/>'
        ).format(sz=sz, px=px, py=py, pw=pw, ph=ph, lx=lx, ty=title_y, lw=lw, rh=rh, tf=tf, sy=sep_y, sh=sep_h) + list_xml + (
            '<widget name="scrollbar_track" position="{sbx},{ly0}" size="{sbw},{sbh}" backgroundColor="#1AFFFFFF" zPosition="1"/>'
            '<widget name="scrollbar_thumb" position="{sbx},{ly0}" size="{sbw},{rh}" backgroundColor="#00253850" zPosition="2"/>'
        ).format(sbx=sb_x, ly0=list_y0, sbw=sb_w, sbh=rows * rh, rh=rh) + (
            '<eLabel position="{px},{hy}" size="{pw},{hh}" backgroundColor="#1A000000" zPosition="-4"/>'
            '<widget name="hint_ok"    position="{lx},{hy}" size="360,{hh}" font="Regular;{hf}" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
            '<widget name="hint_label" position="{px},{hy}" size="{hw},{hh}" font="Regular;{hf}" halign="right" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
            '</screen>'
        ).format(px=px, hy=hint_y, pw=pw, hh=hint_h, lx=lx, hf=hf, hw=pw-20)

    def __init__(self, session, title, choices):
        """choices: list of (label, value). Schließt mit value oder None."""
        rows = max(1, min(len(choices), 8))
        self._CL_ROWS = rows
        self.skin = scale_skin(OeMediathekPickerScreen._build_skin(rows))
        Screen.__init__(self, session)
        if IS_FHD:
            rh, ph = 56, rows * 56 + 258
            py = max(80, (1080 - ph) // 2)
            self._sb_y0, self._sb_rh = py + 114, rh
        else:
            rh, ph = 37, rows * 37 + 174
            py = max(53, (720 - ph) // 2)
            self._sb_y0, self._sb_rh = py + 77, rh
        self._sb_x = 1330 if IS_FHD else 890
        self._cl_init()
        self._choices = choices

        self["title_label"] = Label(_b(title))
        self["hint_ok"]     = Label(_b("OK = Ausw\xc3\xa4hlen"))
        self["hint_label"]  = Label(_b("EXIT = Abbrechen"))

        self._set_list([c[0] for c in choices])

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "ListboxActions"],
            {
                "ok":           self._on_ok,
                "cancel":       self._on_cancel,
                "up":           self._on_up,
                "down":         self._on_down,
                "upRepeated":   self._on_up,
                "downRepeated": self._on_down,
                "left":         self._on_page_up,
                "right":        self._on_page_down,
                "pageUp":       self._on_page_up,
                "pageDown":     self._on_page_down,
            },
            1,
        )

    def _on_up(self):
        self._list_step(-1)

    def _on_down(self):
        self._list_step(1)

    def _on_page_up(self):
        self._list_page(-1)

    def _on_page_down(self):
        self._list_page(1)

    def _on_ok(self):
        idx = self._get_list_index()
        if idx is None or idx >= len(self._choices):
            self.close(None)
            return
        self.close(self._choices[idx][1])

    def _on_cancel(self):
        self.close(None)

    def doClose(self):
        try:
            Screen.doClose(self)
        except TypeError:
            pass


# ------------------------------------------------------------------
# Live-Event-Screen  (gruppierte Stream-Liste mit Status-Check)
# ------------------------------------------------------------------

def _is_checkable(url):
    return True


def _check_stream_status(url, callback):
    def worker():
        code = 0
        try:
            try:
                from urllib2 import urlopen, Request, HTTPError
            except ImportError:
                from urllib.request import urlopen, Request
                from urllib.error import HTTPError
            req = Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")
            try:
                resp = urlopen(req, timeout=5)
                code = resp.getcode()
                master = resp.read().decode("utf-8", "replace")
                try:
                    resp.close()
                except Exception:
                    pass
                # HLS Live-Erkennung: Segment-Playlist laden und letzten
                # EXT-X-PROGRAM-DATE-TIME prüfen.
                # < 30s → "live", >= 30s → "slate", kein Tag → Fallback 200
                if code == 200 and ".m3u8" in url:
                    try:
                        import time as _time, calendar as _cal, datetime as _dt
                        try:
                            from urlparse import urlparse as _up
                        except ImportError:
                            from urllib.parse import urlparse as _up
                        seg_url = None
                        for line in master.splitlines():
                            line = line.strip()
                            if (line.startswith("https://") or line.startswith("http://")) and ".m3u8" in line:
                                seg_url = line
                                break
                            elif line.startswith("/") and ".m3u8" in line:
                                _pb = _up(url)
                                seg_url = _pb.scheme + "://" + _pb.netloc + line
                                break
                            elif line and not line.startswith("#") and ".m3u8" in line:
                                # relative URL: base = Verzeichnis der Master-Playlist
                                seg_url = url.rsplit("/", 1)[0] + "/" + line
                                break
                        if seg_url:
                            req2 = Request(seg_url)
                            req2.add_header("User-Agent", "Mozilla/5.0")
                            seg = urlopen(req2, timeout=5).read().decode("utf-8", "replace")
                            seg_lines = seg.splitlines()
                            last_idx = None
                            last_date = None
                            for i, l in enumerate(seg_lines):
                                if l.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
                                    last_idx = i
                                    last_date = l.split(":", 1)[1]
                            if last_date:
                                import re as _re
                                raw = last_date.strip()
                                offset_secs = 0
                                tz_m = _re.search(r'([+-])(\d{2}):?(\d{2})$', raw)
                                if tz_m:
                                    sign = 1 if tz_m.group(1) == '+' else -1
                                    offset_secs = sign * (int(tz_m.group(2)) * 3600 + int(tz_m.group(3)) * 60)
                                raw = _re.sub(r'[.,].*', '', raw)[:19]
                                dt = _dt.datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S")
                                utc_ts = _cal.timegm(dt.timetuple()) - offset_secs
                                # Manche Packager (z.B. ORF/ORS) setzen den Tag nur einmal
                                # am Playlist-Anfang statt pro Segment - verbleibende
                                # Segmentdauern bis zum Playlist-Ende addieren, sonst wirkt
                                # ein laufender Live-Stream faelschlich wie "slate".
                                for l in seg_lines[last_idx + 1:]:
                                    if l.startswith("#EXTINF:"):
                                        m = _re.match(r'#EXTINF:([\d.]+)', l)
                                        if m:
                                            utc_ts += float(m.group(1))
                                age = _time.time() - utc_ts
                                code = "live" if age < 30 else "slate"
                    except Exception:
                        pass  # Fallback: code bleibt 200
            except HTTPError as e:
                code = e.code
        except Exception:
            code = 0
        try:
            from twisted.internet import reactor
            reactor.callFromThread(callback, code)
        except Exception:
            pass
    t = threading.Thread(target=worker)
    t.daemon = True
    t.start()


# ------------------------------------------------------------------
# Live-Streams/Live-Events: A-Z/User-Sortierung der Gruppen
# ------------------------------------------------------------------
def _load_group_state(order_file, groups):
    """Gespeicherten Ansichtsmodus + User-Reihenfolge laden.
    Gibt (mode, order_liste_oder_None) zurueck. mode ist 'az' oder 'user'."""
    try:
        if not os.path.exists(order_file):
            return "az", None
        import json as _json
        with io.open(order_file, "r", encoding="utf-8") as f:
            data = _json.load(f)
        mode  = data.get("mode", "az") if isinstance(data, dict) else "az"
        order = data.get("order", [])  if isinstance(data, dict) else []
        name_to_group = {g[0]: g for g in groups}
        reordered = []
        for name in order:
            if name in name_to_group:
                reordered.append(name_to_group[name])
        existing = set(order)
        for g in groups:
            if g[0] not in existing:
                reordered.append(g)
        return mode, (reordered or None)
    except Exception as e:
        _log("Live-Zustand laden Fehler: " + str(e))
        return "az", None


def _save_group_state(order_file, mode, groups):
    try:
        import json as _json
        data = {"mode": mode, "order": [g[0] for g in groups]}
        with open(order_file, "wb") as f:
            f.write(_json.dumps(data).encode("utf-8"))
        _log("Live-Zustand gespeichert: " + order_file)
    except Exception as e:
        _log("Live-Zustand speichern Fehler: " + str(e))


# ------------------------------------------------------------------
# Filter-Auswahl (Fassungen, Trailer, Sprache)
# ------------------------------------------------------------------
def _open_filter(session, callback):
    """Auswahl, was gefiltert wird, danach der Wert. callback nur bei Aenderung."""
    def _value_chosen(name, value):
        if value and value != get_filter_value(name):
            set_filter_value(name, value)
            callback()

    def _name_chosen(name):
        for key, _, title, values in FILTERS:
            if key == name:
                session.openWithCallback(
                    lambda value: _value_chosen(name, value),
                    OeMediathekPickerScreen,
                    title=_b(title) + _b(":"),
                    choices=[(_b(label), value) for label, value in values],
                )

    session.openWithCallback(
        _name_chosen,
        OeMediathekPickerScreen,
        title="Filter",
        choices=[(_b(title) + _b(": ") + _b(get_filter_text(key)), key) for key, _, title, _values in FILTERS],
    )


# ------------------------------------------------------------------
# Live-Streams-Screen  (flache Liste aller Sender-Livestreams)
# ------------------------------------------------------------------
class OeMediathekLivestreamScreen(_LcdIconSummaryMixin, _CustomListMixin, Screen):

    _CL_ROWS = _LIST_ROWS
    _ORDER_FILE = "/etc/enigma2/oemediathek_livestream_order.json"

    @staticmethod
    def _make_skin():
        if IS_FHD:
            lx, ly0, lw, rh, rf = 40, 150, 1080, 58, 34
        else:
            lx, ly0, lw, rh, rf = 36, 97, 720, 38, 22
        list_xml = ""
        for i in range(_LIST_ROWS):
            y = ly0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_grab_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00503F00" zPosition="1" transparent="0"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw, lbx=lx + 12, lbw=lw - 12, rh=rh, rf=rf)

        if IS_FHD:
            return (
                '<screen name="OeMediathekLivestreamScreen" position="0,0" size="1920,1080" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1920,1080" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,30" size="1860,80" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="50,30" size="850,80" font="Regular;42" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="sort_label" position="910,30" size="220,80" font="Regular;28" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="status_label" position="1140,30" size="690,80" font="Regular;28" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,140" size="1100,780" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1142,150" size="6,754" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1142,150" size="6,58" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="1160,140" size="730,780" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="description_text" position="1190,160" size="670,740" font="Regular;34" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1"/>'
                '<eLabel position="30,960" size="1860,100" backgroundColor="#1A000000" zPosition="-5"/>'
                '<widget name="accent_red" position="50,980" size="8,60" backgroundColor="#EE0000" zPosition="2" transparent="0"/>'
                '<widget name="hint_red" position="68,960" size="350,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="accent_green" position="450,980" size="8,60" backgroundColor="#00AA00" zPosition="2" transparent="0"/>'
                '<widget name="hint_green" position="468,960" size="350,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_ok" position="850,960" size="380,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_exit" position="1260,960" size="400,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_page" position="1698,960" size="172,100" font="Regular;32" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )
        else:
            return (
                '<screen name="OeMediathekLivestreamScreen" position="0,0" size="1280,720" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1280,720" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,20" size="1220,53" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="43,20" size="560,53" font="Regular;28" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="sort_label" position="610,20" size="147,53" font="Regular;18" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="status_label" position="760,20" size="460,53" font="Regular;18" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,90" size="733,524" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="766,97" size="4,494" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="766,97" size="4,38" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="773,90" size="477,524" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="description_text" position="790,103" size="443,504" font="Regular;22" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1"/>'
                '<eLabel position="30,634" size="1220,60" backgroundColor="#1A000000" zPosition="-5"/>'
                '<widget name="accent_red" position="33,649" size="5,30" backgroundColor="#EE0000" zPosition="2" transparent="0"/>'
                '<widget name="hint_red" position="42,634" size="233,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="accent_green" position="290,649" size="5,30" backgroundColor="#00AA00" zPosition="2" transparent="0"/>'
                '<widget name="hint_green" position="299,634" size="233,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_ok" position="560,634" size="250,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_exit" position="830,634" size="280,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_page" position="1132,634" size="118,60" font="Regular;21" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )

    def __init__(self, session, streams=None, title=None):
        self.skin = scale_skin(panel_skin(self._make_skin(), "description_text"))
        Screen.__init__(self, session)
        self._sb_x  = 1142 if IS_FHD else 766
        self._sb_y0 = 150 if IS_FHD else 97
        self._sb_rh = 58 if IS_FHD else 38
        self._cl_init()
        self.session          = session
        self._streams         = streams
        self.last_index       = -1
        self._sort_az         = True
        self._reorder         = False
        self._grabbed         = False
        self._reorder_backup  = None
        self._view_groups     = []
        self._custom_order    = None

        for i in range(_LIST_ROWS):
            self["list_grab_%d" % i] = Label(_b(""))
            self["list_grab_%d" % i].hide()

        self["title_label"]      = Label(_b(""))
        self["sort_label"]       = Label(_b(""))
        self["status_label"]     = Label(_b(""))
        self["description_text"] = Label(_b(""))
        self["hint_red"]         = Label(_b(""))
        self["hint_green"]       = Label(_b(""))
        self["hint_reorder_ok"]   = Label(_b(""))
        self["hint_reorder_exit"] = Label(_b(""))
        self["hint_page"]        = Label(_b(""))
        self["accent_red"]       = Label(_b(""))
        self["accent_green"]     = Label(_b(""))
        if streams is not None:
            self["accent_red"].hide()
            self["accent_green"].hide()

        if streams is None:
            self["title_label"].setText(_b("Live-Streams"))
            mode, order = _load_group_state(self._ORDER_FILE, LIVE_STREAM_GROUPS)
            self._sort_az      = (mode != "user")
            self._custom_order = order
            self._rebuild_view()
        else:
            items = [name for name, _ in streams]
            self["title_label"].setText(_b(title or "Live-Streams"))
            self["status_label"].setText(_b(
                str(len(streams)) + (" Stream" if len(streams) == 1 else " Streams")))
            self._set_list([_b(i) for i in items])

        self._update_legend()

        actions = {
            "ok":           self.key_ok,
            "cancel":       self.key_cancel,
            "up":           self.key_up,
            "down":         self.key_down,
            "upRepeated":   self.key_up,
            "downRepeated": self.key_down,
            "left":         self.key_page_up,
            "right":        self.key_page_down,
            "pageUp":       self.key_page_up,
            "pageDown":     self.key_page_down,
        }
        if streams is None:
            actions["red"]   = self.key_red
            actions["green"] = self.key_green
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "ListboxActions"],
            actions,
            -1,
        )

        self._desc_timer = eTimer()
        self._desc_timer.callback.append(self._update_desc)
        self._desc_timer.start(250, False)

        self.onClose.append(self.__stop_timers)

    def __stop_timers(self):
        try:
            self._desc_timer.stop()
        except Exception:
            pass

    def _rebuild_view(self):
        if self._sort_az:
            self._view_groups = sorted(LIVE_STREAM_GROUPS, key=lambda g: g[0].lower())
        else:
            self._view_groups = list(self._custom_order) if self._custom_order else list(LIVE_STREAM_GROUPS)
        self["status_label"].setText(_b(str(len(self._view_groups)) + " Sender"))
        self._list_items = [_b(g[0]) for g in self._view_groups]
        self._list_focus(0)
        self.last_index = -1
        self._update_desc()
        self._update_grab_overlay()

    def _update_legend(self):
        if self._streams is not None:
            self["hint_red"].setText(_b(""))
            self["hint_green"].setText(_b(""))
            self["hint_reorder_ok"].setText(_b(""))
            self["hint_reorder_exit"].setText(_b(""))
            self["sort_label"].setText(_b(""))
            return
        current = "A-Z" if self._sort_az else "Eigene"
        self["sort_label"].setText(_b(current))
        if not self._reorder:
            self["hint_red"].setText(_b("Sortieren"))
            next_mode = "Eigene" if self._sort_az else "A-Z"
            self["hint_green"].setText(_b(current + " > " + next_mode))
            self["hint_reorder_ok"].setText(_b(""))
            self["hint_reorder_exit"].setText(_b(""))
        else:
            self["hint_red"].setText(_b("Fertig"))
            self["hint_green"].setText(_b("R\xc3\xbcckg\xc3\xa4ngig"))
            self["hint_reorder_ok"].setText(_b("OK = Ablegen" if self._grabbed else "OK = Greifen"))
            self["hint_reorder_exit"].setText(_b("EXIT = Abbrechen"))

    def _update_grab_overlay(self):
        for i in range(_LIST_ROWS):
            try:
                self["list_grab_%d" % i].hide()
            except Exception:
                pass
        if not self._grabbed:
            return
        row = self._list_sel - self._list_scroll
        if 0 <= row < _LIST_ROWS:
            try:
                self["list_sel_%d" % row].hide()
                self["list_grab_%d" % row].show()
            except Exception:
                pass

    def key_up(self):
        if self._streams is None and self._reorder and self._grabbed:
            self._move_grabbed(-1)
            return
        self._list_step(-1)
        self._update_desc()
        self._update_grab_overlay()

    def key_down(self):
        if self._streams is None and self._reorder and self._grabbed:
            self._move_grabbed(1)
            return
        self._list_step(1)
        self._update_desc()
        self._update_grab_overlay()

    def _move_grabbed(self, direction):
        old = self._list_sel
        new = old + direction
        if new < 0 or new >= len(self._view_groups):
            return
        self._view_groups[old], self._view_groups[new] = self._view_groups[new], self._view_groups[old]
        self._list_items[old], self._list_items[new] = self._list_items[new], self._list_items[old]
        self._list_focus(new)
        self._update_grab_overlay()

    def key_page_up(self):
        if self._streams is None and self._reorder and self._grabbed:
            return
        self._list_page(-1)
        self.last_index = -1
        self._update_desc()
        self._update_grab_overlay()

    def key_page_down(self):
        if self._streams is None and self._reorder and self._grabbed:
            return
        self._list_page(1)
        self.last_index = -1
        self._update_desc()
        self._update_grab_overlay()

    def _update_desc(self):
        idx = self._get_list_index()
        if idx is None or idx == self.last_index:
            return
        self.last_index = idx
        if self._streams is None:
            if idx >= len(self._view_groups):
                return
            group_name, streams = self._view_groups[idx]
            count = len(streams)
            self["description_text"].setText(_b(
                group_name + "\n\n" +
                str(count) + (" Stream" if count == 1 else " Streams")
            ))
        else:
            if idx >= len(self._streams):
                return
            name, url = self._streams[idx]
            self["description_text"].setText(_b(name + "\n\n" + url))

    def key_ok(self):
        if self._streams is None and self._reorder:
            self._grabbed = not self._grabbed
            self._update_legend()
            self._update_grab_overlay()
            return
        idx = self._get_list_index()
        if idx is None:
            return
        if self._streams is None:
            if idx >= len(self._view_groups):
                return
            group_name, streams = self._view_groups[idx]
            self.session.open(OeMediathekLivestreamScreen, streams, group_name)
        else:
            if idx >= len(self._streams):
                return
            name, url = self._streams[idx]
            _log("Livestream: " + name)
            flat = [(n, u) for _, grp in LIVE_STREAM_GROUPS for n, u in grp]
            try:
                flat_idx = next(i for i, (n, u) in enumerate(flat) if u == url)
            except StopIteration:
                flat_idx = 0
            play_stream_async(self.session, url, name, is_live=True,
                              autoconfigure_serviceapp=get_serviceapp_autoconfigure(),
                              streams=flat, stream_index=flat_idx, channel=name)

    def key_red(self):
        if self._streams is not None:
            return
        if not self._reorder:
            self._reorder = True
            self._grabbed = False
            if self._custom_order:
                # Vorhandene eigene Reihenfolge zum Weiterbearbeiten laden,
                # unabhaengig davon welche Ansicht gerade angezeigt wird -
                # verhindert versehentliches Ueberschreiben mit der A-Z-Ansicht.
                self._view_groups = list(self._custom_order)
                self._list_items = [_b(g[0]) for g in self._view_groups]
                self._list_focus(0)
                self._sort_az = False
            self._reorder_backup = list(self._view_groups)
        else:
            self._reorder = False
            self._grabbed = False
            changed = self._view_groups != self._reorder_backup
            self._reorder_backup = None
            if changed:
                self._custom_order = list(self._view_groups)
                self._sort_az = False
                _save_group_state(self._ORDER_FILE, "user", self._custom_order)
            else:
                self._rebuild_view()
        self._update_legend()
        self._update_grab_overlay()

    def key_green(self):
        if self._streams is not None:
            return
        if self._reorder:
            self._view_groups = list(self._reorder_backup)
            self._grabbed = False
            self._list_items = [_b(g[0]) for g in self._view_groups]
            idx = min(self._list_sel, len(self._view_groups) - 1) if self._view_groups else 0
            self._list_focus(idx)
            self._update_desc()
        else:
            self._sort_az = not self._sort_az
            _save_group_state(
                self._ORDER_FILE,
                "az" if self._sort_az else "user",
                self._custom_order if self._custom_order else LIVE_STREAM_GROUPS,
            )
            self._rebuild_view()
        self._update_legend()
        self._update_grab_overlay()

    def key_cancel(self):
        if self._streams is None and self._reorder:
            self._view_groups = list(self._reorder_backup)
            self._reorder = False
            self._grabbed = False
            self._reorder_backup = None
            self._list_items = [_b(g[0]) for g in self._view_groups]
            idx = min(self._list_sel, len(self._view_groups) - 1) if self._view_groups else 0
            self._list_focus(idx)
            self._update_legend()
            self._update_grab_overlay()
            return
        self.close()

    def doClose(self):
        self.__stop_timers()
        try:
            Screen.doClose(self)
        except TypeError:
            pass


class OeMediathekLiveScreen(_LcdIconSummaryMixin, _CustomListMixin, Screen):

    _CL_ROWS = _LIST_ROWS
    _ORDER_FILE = "/etc/enigma2/oemediathek_live_event_order.json"

    @staticmethod
    def _make_skin():
        if IS_FHD:
            lx, ly0, lw, rh, rf = 40, 140, 1080, 58, 34
            dw, dh, dx_off, dy_off, label_off = 22, 22, 12, 18, 38
        else:
            lx, ly0, lw, rh, rf = 36, 90, 720, 38, 22
            dw, dh, dx_off, dy_off, label_off = 14, 14, 8, 12, 26
        list_xml = ""
        for i in range(_LIST_ROWS):
            y = ly0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_grab_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00503F00" zPosition="1" transparent="0"/>'
                '<widget name="list_dot_{i}" position="{dx},{dy}" size="{dw},{dh}" '
                'alphatest="blend" scale="1" zPosition="3" transparent="1"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw,
                     dx=lx + dx_off, dy=y + dy_off, dw=dw, dh=dh,
                     lbx=lx + label_off, lbw=lw - label_off, rh=rh, rf=rf)

        if IS_FHD:
            return (
                '<screen name="OeMediathekLiveScreen" position="0,0" size="1920,1080" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1920,1080" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,30" size="1860,80" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="50,30" size="850,80" font="Regular;42" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="sort_label" position="910,30" size="220,80" font="Regular;28" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,130" size="1100,810" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1142,140" size="6,754" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1142,140" size="6,58" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="1160,130" size="730,810" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="info_text" position="1190,150" size="670,780" font="Regular;30" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1"/>'
                '<eLabel position="30,960" size="1860,100" backgroundColor="#1A000000" zPosition="-5"/>'
                '<widget name="accent_red" position="50,980" size="8,60" backgroundColor="#EE0000" zPosition="2" transparent="0"/>'
                '<widget name="hint_red" position="68,960" size="350,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_ok"   position="68,960"  size="350,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="accent_green" position="450,980" size="8,60" backgroundColor="#00AA00" zPosition="2" transparent="0"/>'
                '<widget name="hint_green" position="468,960" size="350,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_exit" position="468,960" size="350,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_ok" position="850,960" size="380,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_exit" position="1260,960" size="400,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )
        else:
            return (
                '<screen name="OeMediathekLiveScreen" position="0,0" size="1280,720" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1280,720" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,20" size="1220,53" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="43,20" size="560,53" font="Regular;28" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="sort_label" position="610,20" size="147,53" font="Regular;18" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,83" size="733,540" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="766,90" size="4,494" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="766,90" size="4,38" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="773,83" size="477,540" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="info_text" position="790,93" size="443,504" font="Regular;20" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1"/>'
                '<eLabel position="30,634" size="1220,60" backgroundColor="#1A000000" zPosition="-5"/>'
                '<widget name="accent_red" position="33,649" size="5,30" backgroundColor="#EE0000" zPosition="2" transparent="0"/>'
                '<widget name="hint_red" position="42,634" size="233,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_ok"   position="42,634"  size="233,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="accent_green" position="290,649" size="5,30" backgroundColor="#00AA00" zPosition="2" transparent="0"/>'
                '<widget name="hint_green" position="299,634" size="233,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_exit" position="290,634" size="233,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_ok" position="560,634" size="250,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_reorder_exit" position="830,634" size="280,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )

    def __init__(self, session, streams=None, title=None):
        self.skin = scale_skin(panel_skin(self._make_skin(), "info_text"))
        Screen.__init__(self, session)
        self._sb_x  = 1142 if IS_FHD else 766
        self._sb_y0 = 140 if IS_FHD else 90
        self._sb_rh = 58 if IS_FHD else 38
        self._cl_init()
        self.session  = session
        self._streams = streams
        self._status  = {}
        self._closed  = False
        self._pix_green  = None
        self._pix_yellow = None
        self._pix_red    = None
        self._sort_az         = True
        self._reorder         = False
        self._grabbed         = False
        self._reorder_backup  = None
        self._view_groups     = []
        self._custom_order    = None

        for i in range(_LIST_ROWS):
            try:
                self["list_dot_%d" % i] = _Pixmap() if _Pixmap else Label(_b(""))
            except Exception:
                self["list_dot_%d" % i] = Label(_b(""))
            self["list_dot_%d" % i].hide()
            self["list_grab_%d" % i] = Label(_b(""))
            self["list_grab_%d" % i].hide()

        self.onShow.append(self.__on_show)

        self["title_label"] = Label(_b(""))
        self["sort_label"]  = Label(_b(""))
        self["hint_ok"]     = Label(_b(""))
        self["hint_exit"]   = Label(_b(""))
        self["hint_red"]    = Label(_b(""))
        self["hint_green"]  = Label(_b(""))
        self["hint_reorder_ok"]   = Label(_b(""))
        self["hint_reorder_exit"] = Label(_b(""))
        self["accent_red"]  = Label(_b(""))
        self["accent_green"] = Label(_b(""))
        self["info_text"]   = Label(_b(""))

        if streams is None:
            self["title_label"].setText(_b("Live-Events"))
            mode, order = _load_group_state(self._ORDER_FILE, LIVE_EVENT_GROUPS)
            self._sort_az      = (mode != "user")
            self._custom_order = order
            self._rebuild_view()
        else:
            items = [name for name, _ in streams]
            self["title_label"].setText(_b(title or "Live-Events"))
            self["hint_ok"].setText(_b("OK = Abspielen"))
            self["hint_exit"].setText(_b("EXIT = Zur\xc3\xbcck"))
            self["accent_red"].hide()
            self["accent_green"].hide()
            self._set_list([_b(i) for i in items])

        actions = {
            "ok":           self.key_ok,
            "cancel":       self.key_cancel,
            "up":           self.key_up,
            "down":         self.key_down,
            "upRepeated":   self.key_up,
            "downRepeated": self.key_down,
            "left":         self.key_page_up,
            "right":        self.key_page_down,
            "pageUp":       self.key_page_up,
            "pageDown":     self.key_page_down,
        }
        if streams is None:
            actions["red"]   = self.key_red
            actions["green"] = self.key_green
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "ListboxActions"],
            actions,
            -1,
        )
        self._on_selection_changed()

    def __on_show(self):
        if self._pix_green is None and _Pixmap and _LoadPixmap:
            try:
                import os as _os
                _d = _os.path.dirname(__file__)
                self._pix_green  = _LoadPixmap(_os.path.join(_d, "live_green.png"))
                self._pix_yellow = _LoadPixmap(_os.path.join(_d, "live_yellow.png"))
                self._pix_red    = _LoadPixmap(_os.path.join(_d, "live_red.png"))
            except Exception as e:
                _log("live PNGs load failed: " + str(e))
        self._update_dots()

    def _status_to_pix(self, code):
        if code == "live":
            return self._pix_green
        if code in ("slate", 200):
            return self._pix_yellow
        if code == "checking" or code is None:
            return None
        return self._pix_red

    def _update_dots(self):
        if self._streams is None or not _Pixmap:
            for i in range(_LIST_ROWS):
                self["list_dot_%d" % i].hide()
            return
        scroll = self._list_scroll
        total  = len(self._list_items)
        for i in range(_LIST_ROWS):
            abs_idx = scroll + i
            if abs_idx >= total:
                self["list_dot_%d" % i].hide()
                continue
            name, url = self._streams[abs_idx]
            if _is_checkable(url) and abs_idx not in self._status:
                self._status[abs_idx] = "checking"
                self._start_check(abs_idx, url)
            pix = self._status_to_pix(self._status.get(abs_idx))
            if pix:
                try:
                    self["list_dot_%d" % i].instance.setPixmap(pix)
                    self["list_dot_%d" % i].show()
                except Exception:
                    self["list_dot_%d" % i].hide()
            else:
                self["list_dot_%d" % i].hide()

    def _start_check(self, idx, url):
        def on_result(code):
            if self._closed:
                return
            self._status[idx] = code
            self._update_dots()
            try:
                if self._get_list_index() == idx:
                    self._on_selection_changed()
            except Exception:
                pass
        _check_stream_status(url, on_result)

    def _rebuild_view(self):
        if self._sort_az:
            self._view_groups = sorted(LIVE_EVENT_GROUPS, key=lambda g: g[0].lower())
        else:
            self._view_groups = list(self._custom_order) if self._custom_order else list(LIVE_EVENT_GROUPS)
        self._list_items = [_b(g[0]) for g in self._view_groups]
        self._list_focus(0)
        self._on_selection_changed()
        self._update_grab_overlay()

    def _update_legend(self):
        if self._streams is not None:
            self["sort_label"].setText(_b(""))
            return
        current = "A-Z" if self._sort_az else "Eigene"
        self["sort_label"].setText(_b(current))
        if not self._reorder:
            self["hint_red"].setText(_b("Sortieren"))
            next_mode = "Eigene" if self._sort_az else "A-Z"
            self["hint_green"].setText(_b(current + " > " + next_mode))
            self["hint_reorder_ok"].setText(_b(""))
            self["hint_reorder_exit"].setText(_b(""))
        else:
            self["hint_red"].setText(_b("Fertig"))
            self["hint_green"].setText(_b("R\xc3\xbcckg\xc3\xa4ngig"))
            self["hint_reorder_ok"].setText(_b("OK = Ablegen" if self._grabbed else "OK = Greifen"))
            self["hint_reorder_exit"].setText(_b("EXIT = Abbrechen"))

    def _update_grab_overlay(self):
        for i in range(_LIST_ROWS):
            try:
                self["list_grab_%d" % i].hide()
            except Exception:
                pass
        if not self._grabbed:
            return
        row = self._list_sel - self._list_scroll
        if 0 <= row < _LIST_ROWS:
            try:
                self["list_sel_%d" % row].hide()
                self["list_grab_%d" % row].show()
            except Exception:
                pass

    def _move_grabbed(self, direction):
        old = self._list_sel
        new = old + direction
        if new < 0 or new >= len(self._view_groups):
            return
        self._view_groups[old], self._view_groups[new] = self._view_groups[new], self._view_groups[old]
        self._list_items[old], self._list_items[new] = self._list_items[new], self._list_items[old]
        self._list_focus(new)
        self._update_grab_overlay()

    def _on_selection_changed(self):
        idx = self._get_list_index()
        if idx is None:
            self["info_text"].setText(_b(""))
            return
        if self._streams is None:
            if idx >= len(self._view_groups):
                return
            group_name, streams = self._view_groups[idx]
            count = len(streams)
            self["info_text"].setText(_b(
                group_name + "\n\n" +
                str(count) + (" Stream" if count == 1 else " Streams")
            ))
            self._update_legend()
        else:
            if idx >= len(self._streams):
                return
            name, url = self._streams[idx]
            if _is_checkable(url):
                if idx not in self._status:
                    self._status[idx] = "checking"
                    self._start_check(idx, url)
                code = self._status[idx]
                if code == "checking":
                    status_line = "Status: pr\xc3\xbcfe..."
                elif code == "live":
                    status_line = "Stream aktiv"
                elif code == "slate":
                    status_line = "Tafel / Bereitschaft"
                elif code == 200:
                    status_line = "URL erreichbar"
                elif code == 403:
                    status_line = "kein Event"
                elif code == 0:
                    status_line = "nicht erreichbar"
                else:
                    status_line = "HTTP " + str(code)
            else:
                status_line = "Status: nicht pr\xc3\xbcfbar"
            self["info_text"].setText(_b(
                name + "\n\n" + status_line + "\n\n" + url
            ))
        self._update_dots()

    def key_up(self):
        if self._streams is None and self._reorder and self._grabbed:
            self._move_grabbed(-1)
            return
        self._list_step(-1)
        self._on_selection_changed()
        self._update_grab_overlay()

    def key_down(self):
        if self._streams is None and self._reorder and self._grabbed:
            self._move_grabbed(1)
            return
        self._list_step(1)
        self._on_selection_changed()
        self._update_grab_overlay()

    def key_page_up(self):
        if self._streams is None and self._reorder and self._grabbed:
            return
        self._list_page(-1)
        self._on_selection_changed()
        self._update_grab_overlay()

    def key_page_down(self):
        if self._streams is None and self._reorder and self._grabbed:
            return
        self._list_page(1)
        self._on_selection_changed()
        self._update_grab_overlay()

    def key_ok(self):
        if self._streams is None and self._reorder:
            self._grabbed = not self._grabbed
            self._update_legend()
            self._update_grab_overlay()
            return
        idx = self._get_list_index()
        if idx is None:
            return
        if self._streams is None:
            if idx >= len(self._view_groups):
                return
            group_name, streams = self._view_groups[idx]
            self.session.open(OeMediathekLiveScreen, streams, group_name)
        else:
            if idx >= len(self._streams):
                return
            name, url = self._streams[idx]
            _log("Live-Event: " + name)
            flat = [(n, u) for _, grp in LIVE_EVENT_GROUPS for n, u in grp]
            try:
                flat_idx = next(i for i, (n, u) in enumerate(flat) if u == url)
            except StopIteration:
                flat_idx = 0
            play_stream_async(self.session, url, name, is_live=True,
                              autoconfigure_serviceapp=get_serviceapp_autoconfigure(),
                              streams=flat, stream_index=flat_idx, channel=name)

    def key_red(self):
        if self._streams is not None:
            return
        if not self._reorder:
            self._reorder = True
            self._grabbed = False
            if self._custom_order:
                # Vorhandene eigene Reihenfolge zum Weiterbearbeiten laden,
                # unabhaengig davon welche Ansicht gerade angezeigt wird -
                # verhindert versehentliches Ueberschreiben mit der A-Z-Ansicht.
                self._view_groups = list(self._custom_order)
                self._list_items = [_b(g[0]) for g in self._view_groups]
                self._list_focus(0)
                self._sort_az = False
            self._reorder_backup = list(self._view_groups)
        else:
            self._reorder = False
            self._grabbed = False
            changed = self._view_groups != self._reorder_backup
            self._reorder_backup = None
            if changed:
                self._custom_order = list(self._view_groups)
                self._sort_az = False
                _save_group_state(self._ORDER_FILE, "user", self._custom_order)
            else:
                self._rebuild_view()
        self._update_legend()
        self._update_grab_overlay()

    def key_green(self):
        if self._streams is not None:
            return
        if self._reorder:
            self._view_groups = list(self._reorder_backup)
            self._grabbed = False
            self._list_items = [_b(g[0]) for g in self._view_groups]
            idx = min(self._list_sel, len(self._view_groups) - 1) if self._view_groups else 0
            self._list_focus(idx)
            self._on_selection_changed()
        else:
            self._sort_az = not self._sort_az
            _save_group_state(
                self._ORDER_FILE,
                "az" if self._sort_az else "user",
                self._custom_order if self._custom_order else LIVE_EVENT_GROUPS,
            )
            self._rebuild_view()
        self._update_legend()
        self._update_grab_overlay()

    def key_cancel(self):
        if self._streams is None and self._reorder:
            self._view_groups = list(self._reorder_backup)
            self._reorder = False
            self._grabbed = False
            self._reorder_backup = None
            self._list_items = [_b(g[0]) for g in self._view_groups]
            idx = min(self._list_sel, len(self._view_groups) - 1) if self._view_groups else 0
            self._list_focus(idx)
            self._update_legend()
            self._update_grab_overlay()
            return
        self.close()

    def doClose(self):
        self._closed = True
        try:
            Screen.doClose(self)
        except TypeError:
            pass


# ------------------------------------------------------------------
# Auto-Scroll fuer lange Beschreibungstexte (ScrollLabel-Widget)
# ------------------------------------------------------------------
# Enigma2s ScrollLabel-Komponente unterscheidet sich zwischen Images
# strukturell (bytecode-verifiziert auf echter Hardware, nicht nur anhand
# von Build-Sysroot-Quellen): VTi hat weder setPos() noch curPos, Position
# existiert dort nur als reale Widget-Koordinate (long_text); OpenATV hat
# ein oeffentliches setPos() und speichert die Gesamthoehe bereits
# pixelgenau in totalTextHeight. Beide Faelle werden hier abgedeckt, ohne
# eine der beiden Varianten als Normalfall anzunehmen.

def _scroll_total_height(widget):
    if hasattr(widget, "long_text") and widget.long_text:
        return widget.long_text.calculateSize().height()
    return getattr(widget, "totalTextHeight", 0)


def _scroll_max_offset(widget):
    return max(0, _scroll_total_height(widget) - getattr(widget, "pageHeight", 0))


def _scroll_set_pos(widget, pos):
    if hasattr(widget, "setPos"):
        widget.setPos(pos)
    elif hasattr(widget, "long_text") and widget.long_text:
        widget.long_text.move(ePoint(0, -pos))
        if hasattr(widget, "updateScrollbar"):
            widget.updateScrollbar()


# ------------------------------------------------------------------
# Inhalts-Screen  (Split-Screen Card Layout mit Deep-Fetch)
# ------------------------------------------------------------------
class OeMediathekScreen(ListPictureMixin, _LcdIconSummaryMixin, Screen):

    @staticmethod
    def _make_skin():
        if IS_FHD:
            lx, ly0, lw, rh, rf = 40, 150, 1080, 58, 34
            dw, dh, dx_off, dy_off, dl_off, label_off = 28, 24, 12, 17, 44, 80
        else:
            lx, ly0, lw, rh, rf = 36, 97, 720, 38, 22
            dw, dh, dx_off, dy_off, dl_off, label_off = 18, 16, 8, 11, 30, 54

        list_xml = ""
        for i in range(_LIST_ROWS):
            y = ly0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_dot_{i}" position="{dx},{dy}" size="{dw},{dh}" '
                'alphatest="blend" scale="1" zPosition="3" transparent="1"/>'
                '<widget name="list_dl_{i}" position="{dlx},{dy}" size="{dw},{dh}" '
                'alphatest="blend" scale="1" zPosition="3" transparent="1"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw,
                     dx=lx + dx_off, dlx=lx + dl_off, dy=y + dy_off, dw=dw, dh=dh,
                     lbx=lx + label_off, lbw=lw - label_off, rh=rh, rf=rf)

        if IS_FHD:
            return (
                '<screen name="OeMediathekScreen" position="0,0" size="1920,1080" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1920,1080" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,30" size="1860,80" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="50,30" size="850,80" font="Regular;42" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="sort_label" position="910,30" size="220,80" font="Regular;28" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="status_label" position="1140,30" size="690,80" font="Regular;28" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,140" size="1100,780" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1142,150" size="6,754" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1142,150" size="6,58" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="1160,140" size="730,780" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="description_text" position="1190,160" size="670,740" font="Regular;34" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1"/>'
                '<eLabel position="30,960" size="1860,100" backgroundColor="#1A000000" zPosition="-5"/>'
                '<eLabel position="50,980" size="8,60" backgroundColor="#1AEE0000" zPosition="2"/>'
                '<widget name="hint_red" position="68,965" size="350,45" font="Regular;30" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_menu" position="68,1010" size="350,40" font="Regular;22" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="450,980" size="8,60" backgroundColor="#1A00AA00" zPosition="2"/>'
                '<widget name="hint_green" position="468,960" size="300,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="808,980" size="8,60" backgroundColor="#1AAAAA00" zPosition="2"/>'
                '<widget name="hint_yellow" position="826,960" size="292,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="1158,980" size="8,60" backgroundColor="#1A0044DD" zPosition="2"/>'
                '<widget name="hint_blue" position="1176,960" size="242,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_info" position="1440,960" size="190,100" font="Regular;26" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_page" position="1635,960" size="235,100" font="Regular;32" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )
        else:
            return (
                '<screen name="OeMediathekScreen" position="0,0" size="1280,720" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1280,720" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,20" size="1220,53" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="43,20" size="560,53" font="Regular;28" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="sort_label" position="610,20" size="147,53" font="Regular;18" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="status_label" position="760,20" size="460,53" font="Regular;18" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,90" size="733,524" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="766,97" size="4,494" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="766,97" size="4,38" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="773,90" size="477,524" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="description_text" position="790,103" size="443,504" font="Regular;22" foregroundColor="#CCCCCC" backgroundColor="#33000000" valign="top" halign="left" transparent="1"/>'
                '<eLabel position="30,634" size="1220,60" backgroundColor="#1A000000" zPosition="-5"/>'
                '<eLabel position="33,649" size="5,30" backgroundColor="#1AEE0000" zPosition="2"/>'
                '<widget name="hint_red" position="42,636" size="233,28" font="Regular;20" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_menu" position="42,664" size="233,26" font="Regular;15" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="300,649" size="5,30" backgroundColor="#1A00AA00" zPosition="2"/>'
                '<widget name="hint_green" position="309,634" size="200,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="539,649" size="5,30" backgroundColor="#1AAAAA00" zPosition="2"/>'
                '<widget name="hint_yellow" position="548,634" size="195,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="772,649" size="5,30" backgroundColor="#1A0044DD" zPosition="2"/>'
                '<widget name="hint_blue" position="781,634" size="161,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_info" position="960,634" size="125,60" font="Regular;17" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_page" position="1090,634" size="160,60" font="Regular;21" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )

    def __init__(self, session, source_name, loader, force_uhd=False, zdf_uhd_static=False, initial_search=None):
        self.skin = scale_skin(panel_skin(self._make_skin(), "description_text", picture=show_list_pictures()))
        _log("ContentScreen init: " + source_name)
        Screen.__init__(self, session)
        self._picture_init()
        self.session       = session
        self.source_name   = source_name
        self.loader        = loader
        self.force_uhd     = force_uhd
        self.zdf_uhd_static = zdf_uhd_static
        self._is_history   = source_name == _HISTORY_KACHEL
        self._is_category  = source_name in _CATEGORY_KACHELN
        self._page_offsets = {}  # mit Filter kann eine Seite mehrere Abfragen brauchen

        self.page            = 0
        self.mode            = MODE_GROUPS
        self._has_more       = True
        self.all_items       = []
        self.groups          = []
        self.groups_filtered = []
        self.cur_episodes    = []
        self.cur_group_name  = b""
        self.ep_page         = 0
        self.ep_total        = 0
        self.ep_has_more     = False

        self.current_search  = initial_search if initial_search else None
        self.min_duration    = 0
        self.sort_mode       = "timestamp"
        self._sv_mode        = False   # True = Sendung-verpasst?-Filter aktiv
        self._sv_sn_items    = []      # gefilterte Items des aktiven Datumsfilters
        self._sv_sn_pending  = None    # "sv" oder "sn" — wartet auf Prefetch
        self._pre_sv_sn_state = None   # Backup von (all_items, groups, groups_filtered) vor dem SV/SN-Prefetch
        self._fav_sort_mode  = False   # True = Favoriten-Sortiermodus aktiv
        self._fav_grabbed    = None    # Index des gegriffenen Favoriten
        self._fav_order_backup = None  # Backup der Reihenfolge vor dem Sortieren
        self._fav_show_episodes = False      # True = Episode-Favoriten-Ansicht aktiv
        self._fav_allow_auto_switch = True   # False = User hat explizit Gruppen-Ansicht gewählt
        self._ep_fav_sort_mode = False   # True = Sortiermodus in Episode-Favoriten
        self._ep_fav_grabbed   = None    # Index des gegriffenen Episode-Favoriten
        self._ep_fav_order_backup = None # Backup der Reihenfolge
        self._ep_sort_mode     = "timestamp"  # Sortierung in Episodenansicht
        self._ep_api_has_more = False  # API hat noch Daten nach letztem Episoden-Fetch
        self._ep_next_api_offset = 0  # Naechster API-Offset fuer Episoden-Paging
        self._sn_mode        = False   # True = Demnächst-Filter aktiv
        self._sv_sn_date_str  = ""

        self._az_topics_cache = None

        self._fetching      = False
        self._loaded        = False   # False bis erster Fetch abgeschlossen
        self._fetch_target  = "groups"
        self._fetch_result  = []
        self._fetch_episodes_result = []
        self._fetch_alpha_result = []
        self._fetch_total   = 0
        self._fetch_error   = None
        self._paged_total   = 0   # _fetch_total des letzten normalen (paginieren) Fetches
        self._paged_has_more = False
        self._groups_next_api_offset = 0  # Naechster API-Offset fuer Gruppen-Paging

        self.last_index = -1
        self.cur_group_idx = -1
        self.cur_group_scroll = 0
        self.alpha_letter  = None

        self["title_label"]  = Label(source_name)
        self["status_label"] = Label("Lade Inhalte ...")
        self["description_text"] = ScrollLabel(_b(""))

        self._list_items  = []
        self._list_sel    = 0
        self._list_scroll = 0
        self._dot_pix = None
        self._fav_pix = None
        self._dl_pix  = None
        for i in range(_LIST_ROWS):
            self["list_sel_%d"   % i] = Label(_b(""))
            self["list_label_%d" % i] = Label(_b(""))
            try:
                self["list_dot_%d" % i] = _Pixmap() if _Pixmap else Label(_b(""))
            except Exception:
                self["list_dot_%d" % i] = Label(_b(""))
            try:
                self["list_dl_%d" % i] = _Pixmap() if _Pixmap else Label(_b(""))
            except Exception:
                self["list_dl_%d" % i] = Label(_b(""))
            self["list_sel_%d"   % i].hide()
            self["list_label_%d" % i].hide()
            self["list_dot_%d"   % i].hide()
            self["list_dl_%d"    % i].hide()
        self["scrollbar_track"] = Label(_b(""))
        self["scrollbar_thumb"] = Label(_b(""))
        self["scrollbar_track"].hide()
        self["scrollbar_thumb"].hide()

        self["sort_label"]   = Label("")
        self["hint_red"]     = Label("")
        self["hint_menu"]    = Label("")
        self["hint_green"]   = Label("")
        self["hint_yellow"]  = Label("")
        self["hint_blue"]    = Label("")
        self["hint_info"]    = Label("")
        self["hint_page"]    = Label("")

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions",
             "ChannelSelectBaseActions", "ListboxActions"],
            {
                "ok":           self.on_ok,
                "cancel":       self.on_cancel,
                "red":          self.on_red,
                "green":        self.on_green,
                "yellow":       self.on_yellow,
                "blue":         self.on_blue,
                "nextBouquet":  self.next_page,
                "prevBouquet":  self.prev_page,
                "up":           self.on_up,
                "upRepeated":   self.on_up,
                "down":         self.on_down,
                "downRepeated": self.on_down,
                "left":         self.on_page_up,
                "right":        self.on_page_down,
                "pageUp":       self.on_page_up,
                "pageDown":     self.on_page_down,
            },
            -1,
        )
        # Eigene ActionMap fuer EPGSelectActions: manche Images (z.B. OpenATV)
        # binden KEY_RED/YELLOW/BLUE dort zusaetzlich auf "red"/"yellow"/"blue"
        # (mit anderem make/break-Flag als ColorActions) -> waere die Aktion
        # im selben Dict gebunden, wuerde ein einzelner Tastendruck den
        # Handler zweimal feuern (einmal beim Druecken, einmal beim
        # Loslassen). Deshalb hier nur die tatsaechlich benoetigten Aktionen.
        self["actions_epg"] = ActionMap(
            ["EPGSelectActions"],
            {
                "info":         self.on_info,
                "epg":          self.on_info,
                "nextBouquet":  self.next_page,
                "prevBouquet":  self.prev_page,
            },
            -1,
        )
        # Eigene ActionMap fuer MenuActions: KEY_MENU ist in diesem Screen
        # bisher ungenutzt, "menu" (Make-Flag) ist auf VTi UND OpenATV im
        # selben Kontext definiert, kein Kollisionsrisiko mit den obigen
        # Kontexten. Bewusst nicht per Lang-Druck einer Farbtaste geloest
        # (siehe Commit-Historie) - Break/Long-Events feuern plattform-
        # abhaengig in unterschiedlicher Reihenfolge/zusaetzlich, MENU als
        # eigene Taste mit reinem Make-Event ist deutlich robuster.
        self["actions_menu"] = ActionMap(
            ["MenuActions"],
            {
                "menu": self.on_download_menu,
            },
            -1,
        )
        self.onShow.append(self.__on_show)

        self._start_timer = eTimer()
        self._start_timer.callback.append(self._start_fetch)
        self._start_timer.start(300, True)

        self._poll_timer = eTimer()
        self._poll_timer.callback.append(self._poll_fetch)
        
        self._desc_timer = eTimer()
        self._desc_timer.callback.append(self._update_desc)
        self._desc_timer.start(250, False)

        self._desc_scroll_pos = 0
        self._desc_scroll_max = 0
        self._desc_scroll_timer = eTimer()
        self._desc_scroll_timer.callback.append(self._desc_scroll_tick)

        self._toast_timer  = eTimer()
        self._toast_timer.callback.append(self._clear_toast)
        self._saved_status = None

        self._first_desc_timer = None

        self.onClose.append(self.__stop_timers)

    def __on_show(self):
        if self._dot_pix is None and _Pixmap and _LoadPixmap:
            try:
                import os as _os
                _path = _os.path.join(_os.path.dirname(__file__), "mark.png")
                self._dot_pix = _LoadPixmap(_path)
                if self._dot_pix:
                    for i in range(_LIST_ROWS):
                        try:
                            self["list_dot_%d" % i].instance.setPixmap(self._dot_pix)
                        except Exception:
                            pass
            except Exception as e:
                _log("mark.png load failed: " + str(e))
        if self._fav_pix is None and _Pixmap and _LoadPixmap:
            try:
                import os as _os
                _path = _os.path.join(_os.path.dirname(__file__), "bookmark.png")
                self._fav_pix = _LoadPixmap(_path)
            except Exception as e:
                _log("bookmark.png load failed: " + str(e))
        if self._dl_pix is None and _Pixmap and _LoadPixmap:
            try:
                import os as _os
                _path = _os.path.join(_os.path.dirname(__file__), "download.png")
                self._dl_pix = _LoadPixmap(_path)
                if self._dl_pix:
                    for i in range(_LIST_ROWS):
                        try:
                            self["list_dl_%d" % i].instance.setPixmap(self._dl_pix)
                        except Exception:
                            pass
            except Exception as e:
                _log("download.png load failed: " + str(e))

    def __stop_timers(self):
        try:
            self._first_desc_timer.stop()
        except Exception:
            pass
        for timer, cb in ((self._start_timer, self._start_fetch),
                          (self._poll_timer,  self._poll_fetch),
                          (self._desc_timer,  self._update_desc),
                          (self._desc_scroll_timer, self._desc_scroll_tick),
                          (self._toast_timer, self._clear_toast)):
            try:
                if timer:
                    timer.stop()
                    timer.callback.remove(cb)
            except Exception:
                pass
        self._start_timer = None
        self._poll_timer  = None
        self._desc_timer  = None
        self._desc_scroll_timer = None
        self._toast_timer = None
        if getattr(self, "_dl_poll_timer", None):
            try:
                self._dl_poll_timer.stop()
            except Exception:
                pass
            self._dl_poll_timer = None

    def doClose(self):
        _log("doClose")
        self.__stop_timers()
        try:
            Screen.doClose(self)
        except TypeError as e:
            _log("doClose TypeError: " + str(e))

    def _start_fetch(self):
        if self._fetching:
            return
        if self._is_history:
            self._show_history()
            return
        _log("Fetch Seite %d" % self.page)
        self._fetching     = True
        self._fetch_target = "groups"
        self._fetch_result = []
        self._fetch_error  = None
        self["status_label"].setText("Verbinde ...")
        t = threading.Thread(target=self._fetch_thread)
        t.daemon = True
        t.start()
        if self._poll_timer:
            self._poll_timer.start(300, True)

    def _fetch_thread(self):
        try:
            if self.sort_mode in ("az", "za") and not self._is_category:
                if self.page == 0:
                    self._az_topics_cache = None
                if self._az_topics_cache is None:
                    ch = _AZ_CH_MAP.get(self.source_name)
                    self._az_topics_cache = get_topics(channel=ch)
                start = self.page * AZ_PAGE_SIZE
                topics = self._az_topics_cache if self.sort_mode == "az" else self._az_topics_cache[::-1]
                page_topics = topics[start:start + AZ_PAGE_SIZE]
                ch_str = _AZ_CH_MAP.get(self.source_name)
                ch_bytes = ch_str.encode("utf-8") if ch_str else b""
                self._fetch_result = [
                    {"group": t.encode("utf-8"), "title": t.encode("utf-8"),
                     "channel": ch_bytes, "topic": t.encode("utf-8")}
                    for t in page_topics
                ]
                self._fetch_total = len(self._az_topics_cache)
                self._fetch_az_has_more = (start + AZ_PAGE_SIZE) < len(self._az_topics_cache)
            else:
                FETCH_SIZE = PAGE_SIZE * 5
                api_offset = self._groups_next_api_offset
                res, total, rc = self.loader(
                    offset=api_offset,
                    size=FETCH_SIZE,
                    search_term=self.current_search,
                    min_duration=self.min_duration,
                    sort_by=self.sort_mode,
                )
                api_offset += FETCH_SIZE
                if self.source_name != "Meine Favoriten" and is_filter_active():
                    # Der Filter kann fast alles aussortieren, dann noch etwas nachladen
                    rounds = 1
                    while len(res) < 30 and rc >= FETCH_SIZE and rounds < 4 and api_offset < total:
                        more, total, rc = self.loader(
                            offset=api_offset,
                            size=FETCH_SIZE,
                            search_term=self.current_search,
                            min_duration=self.min_duration,
                            sort_by=self.sort_mode,
                        )
                        res += more
                        api_offset += FETCH_SIZE
                        rounds += 1
                self._page_offsets[self.page + 1] = api_offset
                self._fetch_result = res
                self._fetch_total  = total
                self._fetch_next_api_offset = api_offset
                self._fetch_last_rc_full    = (rc >= FETCH_SIZE)
        except Exception:
            self._fetch_error = _fmt_exc()
        self._fetching = False

    def _poll_fetch(self):
        if self._fetching:
            if self._poll_timer:
                self._poll_timer.start(300, True)
            return

        if self._fetch_target == "episodes":
            self._on_episodes_fetch_done()
        elif self._fetch_target == "alpha":
            self._on_alpha_fetch_done()
        elif self._fetch_target == "sv_sn_prefetch":
            self._on_sv_sn_prefetch_done()
        else:
            self._on_fetch_done()

    def _on_fetch_done(self):
        if self._fetch_error:
            _log("Fehler: " + self._fetch_error)
            self["status_label"].setText("Fehler beim Laden!")
            return
        
        raw = self._fetch_result
        _log("Fetch ok: %d Eintraege Seite %d" % (len(raw), self.page))

        if not raw and self.page == 0:
            if self.source_name != "Meine Favoriten":
                self["status_label"].setText(self._with_filter("Keine Inhalte gefunden."))
                self._set_list([])
                self._loaded = True
                self._update_red_hint()  # Der Filter kann der Grund sein
                return
            self.groups = []
            self.groups_filtered = []
            self._show_groups()
            return

        if self.sort_mode in ("az", "za") and not self._is_category:
            self._has_more = getattr(self, "_fetch_az_has_more", False)
            self._paged_total    = self._fetch_total
            self._paged_has_more = self._has_more
        else:
            self._has_more = getattr(self, "_fetch_last_rc_full", False)
            self._groups_next_api_offset = getattr(self, "_fetch_next_api_offset", (self.page + 1) * PAGE_SIZE)
            self._paged_total    = self._fetch_total
            self._paged_has_more = self._has_more
        self.all_items = raw

        # Kategorien sortiert schon der Server
        self.groups          = _build_groups(raw, "timestamp" if self._is_category else self.sort_mode)
        self.groups_filtered = _relevance_sort(self.groups, self.current_search)
        self.groups_filtered = _inject_direct_hits(self.groups_filtered, self.current_search)
        self._show_groups()

    def _update_desc(self):
        global _bg_download_result
        if _bg_download_result is not None:
            result = _bg_download_result
            _bg_download_result = None
            if result == "ok":
                self["status_label"].setText(_b("Alle Downloads abgeschlossen!"))
            elif result == "cancelled":
                self["status_label"].setText(_b("Downloads abgebrochen"))
            else:
                reason = result[4:] if result.startswith("err:") else result
                self._show_toast("Fehlgeschlagen: %s" % reason, added=False)
        try:
            idx = self._get_list_index()
            if idx is None or idx < 0:
                self._picture_clear()
                return
            if idx == self.last_index:
                return
            self.last_index = idx

            if self._fetching or not self._loaded:
                return

            website, channel = b"", self.source_name
            if self.mode == MODE_GROUPS:
                self._update_red_hint()
                self._update_blue_hint()
                offset = self._sv_sn_offset()
                if idx is not None and idx >= offset:
                    real_idx = idx - offset
                    if real_idx < len(self.groups_filtered):
                        gname, gitems = self.groups_filtered[real_idx]
                        for it in gitems:
                            channel = it.get("channel") or channel
                            website = it.get("url_website") or b""
                            if website:
                                break
                        try:
                            gname_str = gname.decode("utf-8", "replace") if isinstance(gname, bytes) else gname
                        except Exception:
                            gname_str = str(gname)
                        import time as _time
                        _now = _time.time()
                        def _fmt_ts(ts):
                            t = _time.localtime(ts)
                            return "%02d.%02d.%02d" % (t.tm_mday, t.tm_mon, t.tm_year % 100)
                        # Echtes Einzelelement (nicht A-Z/ABC/Favoriten-Platzhalter,
                        # nicht ">> Direkte Treffer", und Titel == Gruppenname damit
                        # Serien/Reihen mit zufaellig nur 1 Folge im aktuellen Batch
                        # - z.B. "Zimmer mit Stall" - nicht als Einzelfilm gelten):
                        # Laufzeit+Beschreibung+Datum direkt am Unterordner zeigen.
                        single_item = None
                        if (len(gitems) == 1 and not gname.startswith(b">> Direkte Treffer")
                                and (gitems[0].get("stream_url_hd") or gitems[0].get("stream_url_sd"))):
                            try:
                                _t0 = gitems[0]["title"].decode("utf-8", "replace") if isinstance(gitems[0]["title"], bytes) else gitems[0]["title"]
                            except Exception:
                                _t0 = ""
                            _norm = lambda s: s.replace(u"\u2013", u"-").replace(u"\u2014", u"-").strip().lower()
                            # Gegen beide Varianten vergleichen (voller Gruppenname UND
                            # ohne vermeintlichen Sender-Praefix) - sonst wuerde ein
                            # Filmtitel, der selbst einen Doppelpunkt enthaelt (z.B.
                            # "BACH: Ein Weihnachtswunder" ohne echten Sender-Praefix),
                            # durch das Abschneiden faelschlich nicht mehr matchen.
                            _g_cands = [_norm(gname_str)]
                            if self.source_name in ("Alle Mediatheken", "Meine Favoriten") + _CATEGORY_KACHELN and ": " in gname_str:
                                _g_cands.append(_norm(gname_str.split(": ", 1)[1]))
                            if _t0 and _norm(_t0) in _g_cands:
                                single_item = gitems[0]
                        if single_item is not None:
                            full_text = _b(gname_str)
                            dur = single_item.get("duration", b"")
                            dur_str = dur.decode("utf-8", "replace") if isinstance(dur, bytes) else dur
                            if dur_str and dur_str != "Unbekannt":
                                full_text = full_text + _b("\n\n[") + _b(dur_str) + _b("]")
                            desc = single_item.get("description") or _b("Keine Beschreibung verfügbar.")
                            full_text = full_text + _b("\n\n") + _b(desc)
                            ts = single_item.get("timestamp", 0)
                            if ts:
                                t = _time.localtime(ts)
                                ts_str = "%02d.%02d.%02d %d:%02d" % (t.tm_mday, t.tm_mon, t.tm_year % 100, t.tm_hour, t.tm_min)
                                ts_label = "Geplant" if ts > _now else "Hinzugef\xc3\xbcgt"
                                full_text = full_text + _b("\n\n" + ts_label + ": " + ts_str)
                            self["description_text"].setText(full_text)
                        else:
                            past_ts   = [it.get("timestamp", 0) for it in gitems if it.get("timestamp", 0) and it.get("timestamp", 0) <= _now]
                            future_ts = [it.get("timestamp", 0) for it in gitems if it.get("timestamp", 0) and it.get("timestamp", 0) >  _now]
                            lines = [_b(gname_str)]
                            dur_range = _format_group_duration(gitems)
                            if dur_range:
                                lines.append(_b("Laufzeit: " + dur_range))
                            if past_ts:
                                lines.append(_b("Letzter Eintrag: " + _fmt_ts(max(past_ts))))
                            if future_ts:
                                lines.append(_b("N\xc3\xa4chster Termin: " + _fmt_ts(min(future_ts))))
                            self["description_text"].setText(_b("\n").join(lines))
                    else:
                        self["description_text"].setText(_b(""))
                else:
                    self["description_text"].setText(_b(""))
            elif self.mode == MODE_EPISODES:
                self._update_blue_hint()
                self._update_info_hint()
                self._update_ep_sort_hint()
                if idx is not None and idx < len(self.cur_episodes):
                    item = self.cur_episodes[idx]
                    website, channel = item.get("url_website") or b"", item.get("channel") or channel
                    try:
                        title = item["title"].decode("utf-8", "replace") if isinstance(item["title"], bytes) else item["title"]
                    except Exception:
                        title = str(item["title"])
                    desc = item.get("description") or _b("Keine Beschreibung verfügbar.")
                    dur  = item.get("duration", b"Unbekannt")
                    quality = item.get("quality")
                    if quality:
                        bracket = _b(quality) + (_b(" \xc2\xb7 ") + _b(dur) if dur else _b(""))
                    else:
                        bracket = _b(dur)
                    full_text = _b(title) + _b("\n\n[") + bracket + _b("]\n\n") + _b(desc)
                    ts = item.get("timestamp", 0)
                    if ts:
                        import time as _time
                        t = _time.localtime(ts)
                        ts_str = "%02d.%02d.%02d %d:%02d" % (t.tm_mday, t.tm_mon, t.tm_year % 100, t.tm_hour, t.tm_min)
                        ts_label = "Geplant" if ts > _time.time() else "Hinzugef\xc3\xbcgt"
                        full_text = full_text + _b("\n\n" + ts_label + ": " + ts_str)
                    self["description_text"].setText(full_text)
            self._picture_select(website, channel)
            self._desc_scroll_restart()
        except Exception:
            pass

    def _desc_scroll_restart(self):
        """Nach jeder neu gesetzten Beschreibung (Fokuswechsel) Auto-Scroll
        neu einrichten. Harter Stop+Reset verhindert, dass ein bereits
        laufender Timer-Tick noch auf die neue Beschreibung durchschlaegt,
        wenn der User schnell durch die Liste blaettert."""
        self._desc_scroll_timer.stop()
        self._desc_scroll_pos = 0
        self._desc_scroll_max = _scroll_max_offset(self["description_text"])
        if self._desc_scroll_max > 0:
            self._desc_scroll_timer.start(5000, True)

    def _desc_scroll_tick(self):
        """Scrollt description_text in 2px-Schritten alle 60ms (~1 Zeile/s),
        5s Lesepause oben, 4s Pause unten, dann zurueck auf Anfang. Nur
        ueber _desc_scroll_restart() gestartet, daher hier kein erneuter
        Laengencheck noetig."""
        try:
            widget = self["description_text"]
            if self._desc_scroll_pos >= self._desc_scroll_max:
                self._desc_scroll_pos = 0
                _scroll_set_pos(widget, 0)
                self._desc_scroll_timer.start(5000, True)
                return
            self._desc_scroll_pos = min(self._desc_scroll_pos + 2, self._desc_scroll_max)
            _scroll_set_pos(widget, self._desc_scroll_pos)
            at_bottom = self._desc_scroll_pos >= self._desc_scroll_max
            self._desc_scroll_timer.start(4000 if at_bottom else 60, True)
        except Exception:
            pass

    def _force_first_desc(self):
        """Einmaliger Timer-Callback: erzwingt Beschreibung nach VTi-Rendering."""
        self.last_index = -2
        self._update_desc()


    # Sender mit zu wenigen Eintraegen fuer "Sendung verpasst?" / "Demnaechst" (< 50/Woche)
    _NO_SN_SOURCES = frozenset([
        "funk", "DW", "ZDF Info", "ZDF Neo",
        "KiKA", "tagesschau24", "ORF", "SRF",
    ])

    def _sv_sn_offset(self):
        """Offset der echten Gruppen in der MenuList — 1 oder 2 wenn SV/SN eingeblendet, sonst 0."""
        if self.current_search:
            return 0
        if self.alpha_letter:
            return 0
        if self.force_uhd:
            return 0
        if self.source_name in ("Meine Favoriten", "Alle Mediatheken") or self._is_category:
            return 0
        if self.source_name in self._NO_SN_SOURCES:
            return 1  # nur SV
        return 2  # SV + SN

    def _show_groups(self, restore_pos=False):
        # UHD-Direktmodus: Gruppenansicht komplett überspringen
        if self.force_uhd and self.groups_filtered:
            self._loaded = True
            self._start_episode_fetch(0)
            return

        self.mode = MODE_GROUPS
        self._loaded = True
        self.last_index = -1
        self._update_sort_label()
        # Sondereinträge nur bei echten Mediatheken, nicht bei Favoriten, "Alle" oder aktiver Suche
        offset = self._sv_sn_offset() if not self.current_search else 0
        if offset == 2:
            entries = [_SV_ENTRY, _SN_ENTRY]
        elif offset == 1:
            entries = [_SV_ENTRY]
        else:
            entries = []
        for gname, gitems in self.groups_filtered:
            # Keine Zahlen mehr in der Vorschau anhängen
            entries.append(gname)
        self._set_list(entries)

        if self._sv_mode:
            status_text = "Sendung verpasst? \xe2\x80\x94 %d Sendungen" % len(self.groups_filtered)
        elif self._sn_mode:
            status_text = "Demn\xc3\xa4chst \xe2\x80\x94 %d Sendungen" % len(self.groups_filtered)
        else:
            status_text = "%d Sendungen" % len(self.groups_filtered)
        if self.current_search:
            status_text += " (Suche: %s)" % self.current_search
        elif self.alpha_letter:
            status_text += "  [%s]" % self.alpha_letter
        if self.source_name != "Meine Favoriten":
            status_text = self._with_filter(status_text)
        self["status_label"].setText(_b(status_text))

        # Keine Gruppen-Favoriten aber Episoden-Favoriten vorhanden → direkt wechseln.
        # Nur wenn der User nicht explizit die Gruppen-Ansicht gewählt hat (Yellow-Button).
        if (self.source_name == "Meine Favoriten"
                and not self._fav_sort_mode
                and not self.groups_filtered
                and self._fav_allow_auto_switch
                and get_episode_favorites()):
            self._fav_show_episodes = True
            self._show_episode_favorites()
            return

        if self._fav_sort_mode:
            # Im Sortiermodus: Hints werden von _fav_update_hints gesetzt
            self._fav_update_hints()
        else:
            self._update_red_hint()
            current = self._current_sort_label()
            next_hint = self._next_sort_hint()
            if next_hint:
                self["hint_green"].setText(_b(current + " > " + next_hint))
            else:
                self["hint_green"].setText(_b(current))
            if self.source_name != "Meine Favoriten":
                self["hint_yellow"].setText("Suche (Server)")
                self._update_blue_hint()
            else:
                self._fav_update_hints()
                self._update_blue_hint()

        self["hint_info"].setText(_b(""))
        self._update_page_hint()
        pos = self.cur_group_idx if restore_pos and self.cur_group_idx is not None else 0
        scroll = self.cur_group_scroll if restore_pos and self.cur_group_idx is not None else None
        self._list_focus(pos, scroll=scroll)
        self.last_index = -2
        # Einmaliger Timer: nach 300ms nochmals erzwingen, damit VTi das Widget
        # tatsaechlich neu zeichnet (setText direkt nach setList wird ignoriert).
        try:
            self._first_desc_timer.stop()
        except Exception:
            pass
        self._first_desc_timer = eTimer()
        self._first_desc_timer.callback.append(self._force_first_desc)
        self._first_desc_timer.start(300, True)

    def _with_filter(self, text):
        active = "" if self.force_uhd else get_active_filter_text()
        return _b(text) + _b("  \xc2\xb7  ") + _b(active) if active else text

    def _can_filter(self):
        return not self.force_uhd and self.source_name != "Meine Favoriten"

    def _open_filter(self):
        if not self._fetching and self._can_filter():
            _open_filter(self.session, self._filter_changed)

    def _filter_changed(self):
        self._sv_mode = False
        self._sn_mode = False
        self._pre_sv_sn_state = None
        self.alpha_letter = None
        self._groups_next_api_offset = 0
        self["title_label"].setText(self.source_name)
        self._reload_favorites()  # laedt trotz des Namens die Gruppen jeder Quelle

    def _show_history(self):
        self.cur_episodes = get_history()
        self.mode = MODE_EPISODES
        self._loaded = True
        self.last_index = -1
        count = len(self.cur_episodes)
        self["status_label"].setText(_b("%d Sendungen" % count if count else "Noch nichts abgespielt"))
        self._set_list(self._history_labels())
        if count:
            self["hint_green"].setText(_b("Eintrag entfernen"))
            self["hint_yellow"].setText(_b("Liste leeren"))
            self._update_red_hint()
            self._update_blue_hint()
            self._update_info_hint()
        else:
            self._set_hint_menu("")
            for name in ("description_text", "hint_red", "hint_green", "hint_yellow", "hint_blue", "hint_info"):
                self[name].setText(_b(""))

    def _history_labels(self):
        labels = []
        for it in self.cur_episodes:
            channel = it.get("channel") or b""
            group = it.get("group") or b""
            # Der Sender steht schon am Ende der Zeile
            prefix = _channel_display_name(channel) + b": "
            if group.startswith(prefix):
                group = group[len(prefix):]
            url = it.get("stream_url_hd") or it.get("stream_url_sd") or b""
            labels.append(_episode_label(it["title"], group, watched=is_watched(url), season=it.get("season"), episode=it.get("episode"), channel_bytes=channel))
        return labels

    def _remove_history_entry(self):
        idx = self._get_list_index()
        if idx is not None and idx < len(self.cur_episodes):
            remove_from_history(self.cur_episodes[idx])
            self._show_history()
            self._list_focus(min(idx, max(0, len(self.cur_episodes) - 1)))

    def _clear_history(self):
        def _chosen(value):
            if value:
                clear_history()
                self._show_history()

        if self.cur_episodes:
            self.session.openWithCallback(
                _chosen,
                OeMediathekPickerScreen,
                title="Liste wirklich leeren?",
                choices=[(_b("Nein"), False), (_b("Ja"), True)],
            )

    def _prefetch_sv_sn(self, mode):
        """Laedt bis zu 1000 Eintraege bevor SV/SN-Datepicker geoeffnet wird."""
        SV_SN_FETCH_SIZE = 1000
        if len(self.all_items) >= SV_SN_FETCH_SIZE:
            # Genug Daten vorhanden
            if mode == "sv":
                self._open_sv_date_picker()
            else:
                self._open_sn_date_picker()
            return
        if self._fetching:
            if self._fetch_target == "sv_sn_prefetch":
                # Prefetch laeuft bereits — Ergebnis wird in _on_sv_sn_prefetch_done verarbeitet
                self._sv_sn_pending = mode
            # Anderer Fetch laeuft (z.B. Gruppen) — SV/SN erst nach Fertigstellung starten
            return
        self["status_label"].setText("Lade Sendungen ...")
        self._fetching = True
        self._fetch_target = "sv_sn_prefetch"
        self._sv_sn_pending = mode
        self._fetch_result = []
        self._fetch_error = None
        t = threading.Thread(target=self._sv_sn_prefetch_thread, args=(SV_SN_FETCH_SIZE,))
        t.daemon = True
        t.start()
        if self._poll_timer:
            self._poll_timer.start(300, True)

    def _sv_sn_prefetch_thread(self, size):
        try:
            self._fetch_result, self._fetch_total, _rc = self.loader(
                offset=0,
                size=size,
                search_term=None,
                min_duration=0,
                sort_by="timestamp",
            )
        except Exception:
            self._fetch_error = _fmt_exc()
        self._fetching = False

    def _on_sv_sn_prefetch_done(self):
        if self._fetch_error:
            _log("SV/SN Prefetch Fehler: " + self._fetch_error)
            self["status_label"].setText("Fehler beim Laden!")
            return
        # Normale Gruppenansicht sichern, bevor sie fuer die Datumsfilterung mit dem
        # groesseren SV/SN-Batch ueberschrieben wird - sonst zeigt die Ansicht nach dem
        # Verlassen von Sendung verpasst?/Demnaechst dauerhaft mehr/andere Gruppen als
        # vorher, je nachdem ob dieser Prefetch schon gelaufen ist oder nicht.
        if self._pre_sv_sn_state is None:
            self._pre_sv_sn_state = (self.all_items, self.groups, self.groups_filtered)
        self.all_items = self._fetch_result
        self.groups = _build_groups(self.all_items, self.sort_mode)
        self.groups_filtered = list(self.groups)
        self._show_groups()
        if getattr(self, "_sv_sn_pending", None) == "sv":
            self._open_sv_date_picker()
        else:
            self._open_sn_date_picker()

    def _open_sv_date_picker(self):
        import time as _time
        _WEEKDAYS = [
            b"Montag", b"Dienstag", b"Mittwoch", b"Donnerstag",
            b"Freitag", b"Samstag", b"Sonntag",
        ]
        choices = []
        now    = _time.localtime()
        # Mitternacht des heutigen Tages als Ankerpunkt — vermeidet Sommerzeit-Fehler
        today_midnight = int(_time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1)))
        all_items = getattr(self, "all_items", []) or []
        for i in range(8):
            day_ts   = today_midnight - i * 86400
            t        = _time.localtime(day_ts)
            ds       = "%04d-%02d-%02d" % (t.tm_year, t.tm_mon, t.tm_mday)
            dsp      = "%02d.%02d.%04d" % (t.tm_mday, t.tm_mon, t.tm_year)
            start_ts = int(_time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)))
            end_ts   = start_ts + 86399
            count    = sum(1 for item in all_items
                           if start_ts <= item.get("timestamp", 0) <= end_ts)
            if i == 0:
                label = _b("Heute (%s) - %d" % (dsp, count))
            elif i == 1:
                label = _b("Gestern (%s) - %d" % (dsp, count))
            else:
                wd    = _WEEKDAYS[t.tm_wday]
                label = wd + _b(" (%s) - %d" % (dsp, count))
            choices.append((label, ds))
        self.session.openWithCallback(
            self._on_sv_date_chosen,
            OeMediathekPickerScreen,
            title="Sendung verpasst? \xe2\x80\x94 Datum w\xc3\xa4hlen:",
            choices=choices,
        )

    def _on_sv_date_chosen(self, date_str):
        if not date_str:
            self._sv_reset()
            return
        try:
            import time as _time
            parts = date_str.split("-")
            y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
            # Mitternacht bis 23:59:59 in der Lokalzeit der Box
            start_ts = int(_time.mktime((y, m, d, 0, 0, 0, 0, 0, -1)))
            end_ts   = start_ts + 86399
        except Exception:
            self["status_label"].setText(_b("Datum ungueltig!"))
            return

        filtered = [item for item in self.all_items
                    if start_ts <= item.get("timestamp", 0) <= end_ts]

        self._sv_mode = True
        self._sv_sn_items = filtered
        if not filtered:
            self.groups_filtered = []
            self._show_groups()
            self["status_label"].setText(_b("Keine Sendungen am %s" % date_str))
            return

        self._show_sv_sn_flat(date_str)

    def _open_sn_date_picker(self):
        import time as _time
        _WEEKDAYS = [
            b"Montag", b"Dienstag", b"Mittwoch", b"Donnerstag",
            b"Freitag", b"Samstag", b"Sonntag",
        ]
        choices = []
        now    = _time.localtime()
        today_midnight = int(_time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1)))
        all_items = getattr(self, "all_items", []) or []
        for i in range(1, 8):
            day_ts   = today_midnight + i * 86400
            t        = _time.localtime(day_ts)
            ds       = "%04d-%02d-%02d" % (t.tm_year, t.tm_mon, t.tm_mday)
            dsp      = "%02d.%02d.%04d" % (t.tm_mday, t.tm_mon, t.tm_year)
            start_ts = int(_time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1)))
            end_ts   = start_ts + 86399
            count    = sum(1 for item in all_items
                           if start_ts <= item.get("timestamp", 0) <= end_ts)
            if i == 1:
                label = _b("Morgen (%s) - %d" % (dsp, count))
            else:
                wd    = _WEEKDAYS[t.tm_wday]
                label = wd + _b(" (%s) - %d" % (dsp, count))
            choices.append((label, ds))
        self.session.openWithCallback(
            self._on_sn_date_chosen,
            OeMediathekPickerScreen,
            title="Demn\xc3\xa4chst \xe2\x80\x94 Datum w\xc3\xa4hlen:",
            choices=choices,
        )

    def _on_sn_date_chosen(self, date_str):
        if not date_str:
            self._sv_reset()
            return
        try:
            import time as _time
            parts = date_str.split("-")
            y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
            # Mitternacht bis 23:59:59 in der Lokalzeit der Box
            start_ts = int(_time.mktime((y, m, d, 0, 0, 0, 0, 0, -1)))
            end_ts   = start_ts + 86399
        except Exception:
            self["status_label"].setText(_b("Datum ungueltig!"))
            return

        filtered = [item for item in self.all_items
                    if start_ts <= item.get("timestamp", 0) <= end_ts]

        self._sn_mode = True
        self._sv_sn_items = filtered
        if not filtered:
            self.groups_filtered = []
            self._show_groups()
            self["status_label"].setText(_b("Keine Sendungen am %s" % date_str))
            return

        self._show_sv_sn_flat(date_str)

    def _sv_reset(self):
        """SV/SN-Filter aufheben — zurück zur vollständigen Gruppenansicht."""
        self._sv_mode = False
        self._sn_mode = False
        if self._pre_sv_sn_state is not None:
            self.all_items, self.groups, _ = self._pre_sv_sn_state
            self._pre_sv_sn_state = None
        self.groups_filtered = _relevance_sort(self.groups, self.current_search)
        self._show_groups()

    def _show_sv_sn_flat(self, date_str):
        """Zeigt SV/SN-Items direkt als flache Episodenliste, ohne Gruppen-Zwischenschritt."""
        self._sv_sn_date_str = date_str
        if self._ep_sort_mode == "title":
            # Sortierschluessel MUSS exakt dem Anzeigetext entsprechen (inkl. Topic-
            # Praefix) - sonst landen Episoden wie bei "Der Elefant" (Topic steht nicht
            # im Titel, wird beim Anzeigen vorangestellt) an der falschen Position,
            # weil nach dem reinen Titel statt dem sichtbaren Text sortiert wuerde.
            def _sk(i):
                lb = _episode_label(i["title"], i.get("group"), season=i.get("season"), episode=i.get("episode"))
                try: return lb.decode("utf-8", "replace").lower()
                except Exception: return str(lb).lower()
            items = sorted(self._sv_sn_items, key=_sk)
        else:
            items = sorted(self._sv_sn_items, key=lambda i: i.get("timestamp", 0))
        self.mode = MODE_EPISODES
        self.cur_episodes = items
        self.cur_group_name = b""
        self.ep_page = 0
        self.ep_total = len(items)
        self.ep_has_more = False
        self._ep_next_api_offset = 0

        self["title_label"].setText(self.source_name + b" | " + _b(date_str))
        self._set_list([
            _episode_label(i["title"], i.get("group"),
                           watched=is_watched(i.get("stream_url_hd") or i.get("stream_url_sd") or b""),
                           season=i.get("season"), episode=i.get("episode"))
            for i in items
        ])
        self["status_label"].setText(_b("%d Sendungen" % len(items)))
        self["sort_label"].setText(_b("A-Z" if self._ep_sort_mode == "title" else "nach Uhrzeit"))
        self["hint_red"].setText(_b("Download"))
        self._set_hint_menu(self._episode_menu_hint())
        self["hint_yellow"].setText(_b("Suche (Server)"))
        self["hint_blue"].setText(_b("Favorit"))
        self["hint_page"].setText(_b(""))
        self._update_ep_sort_hint()
        self._update_info_hint()
        self._list_focus(0)
        self.last_index = -2

    def _update_page_hint(self):
        if self.mode == MODE_EPISODES:
            if self.ep_has_more:
                self["hint_page"].setText("CH+/- Seite %d" % (self.ep_page + 1))
            elif self.ep_page > 0:
                self["hint_page"].setText("Seite %d (letzte)" % (self.ep_page + 1))
            else:
                self["hint_page"].setText(_b(""))
            return
        if self._fav_sort_mode:
            return
        if self.source_name == "Meine Favoriten":
            self["hint_page"].setText(_b(""))
            return
        if self._sv_mode or self._sn_mode:
            self["hint_page"].setText(_b(""))
            return
        page_num = self.page + 1
        has_more = self._paged_has_more if self._paged_total > 0 else self._has_more
        if not has_more:
            page_info = "Seite %d (letzte)" % page_num
        else:
            page_info = "CH+/- Seite %d" % page_num
        self["hint_page"].setText(page_info)

    def _start_episode_fetch(self, group_idx, reset_sort=True):
        if self._fetching:
            return
        if reset_sort:
            self._ep_sort_mode = "timestamp"
        self.mode = MODE_EPISODES
        self.last_index = -1
        self.cur_group_idx = group_idx + self._sv_sn_offset()
        self.cur_group_scroll = self._list_scroll
        self.ep_page = 0
        self.ep_total = 0
        self.ep_has_more = False
        self._ep_next_api_offset = 0
        if not self._is_category:
            self.sort_mode = "timestamp"
        self._fetching = True
        self._fetch_target = "episodes"
        self._fetch_episodes_result = []
        
        gname, gitems = self.groups_filtered[group_idx]
        self.cur_group_name = gname
        
        try:
            group_str = gname.decode("utf-8", "replace").encode("utf-8")
        except Exception:
            group_str = gname
            
        title_text = self.source_name
        if not (gitems and gitems[0].get("single")):
            # Der Titel eines Films steht schon in der Liste
            title_text = title_text + b" | " + group_str
        self["title_label"].setText(title_text)
        
        self["status_label"].setText("Lade alle Folgen ...")
        self["hint_info"].setText(_b(""))

        self._set_list([])
        self["description_text"].setText(_b(""))
        
        self._update_red_hint()
        self._update_page_hint()
        
        t = threading.Thread(target=self._fetch_episodes_thread, args=(gname, gitems))
        t.daemon = True
        t.start()
        if self._poll_timer:
            self._poll_timer.start(300, True)

    def _fetch_episodes_thread(self, gname, local_items):
        try:
            # UHD-Modus: pre-verifizierte Episoden direkt verwenden, kein MVW-Refetch
            if local_items and (self.force_uhd or local_items[0].get("single")):
                self._fetch_episodes_result = list(local_items)
                self._fetch_error = None
                self._fetching = False
                return

            try:
                raw_str = gname.decode("utf-8", "replace")
            except Exception:
                raw_str = str(gname)

            # Trennt Sender-Praefixe wie "NDR: " vom eigentlichen Sendungsnamen
            if ": " in raw_str:
                pure_topic = raw_str.split(": ", 1)[1]
            else:
                pure_topic = raw_str

            api_sort = "title" if self._ep_sort_mode == "title_all" else "timestamp"

            # Sender aus erstem lokalem Item lesen fuer gezielten Channel-Filter
            ch = None
            if local_items:
                ch_bytes = local_items[0].get("channel", b"") or b""
                try:
                    ch = ch_bytes.decode("utf-8", "replace") or None
                except Exception:
                    ch = None

            # ZDF UHD Favoriten: lokale UHD-Items direkt verwenden, kein MVW-Refetch
            if local_items and ch == "ZDF UHD":
                self._fetch_episodes_result = list(local_items)
                self._fetch_error = None
                self._fetching = False
                return
            if ch == "ZDF UHD":
                ch = "ZDF"

            # Adaptiver Fetch: solange nachladen bis PAGE_SIZE Treffer gesammelt
            # oder keine weiteren Daten mehr kommen. Jeder Schritt laedt PAGE_SIZE
            # Eintraege, da AD/GS-Filter viele rauswirft.
            exact_items = []
            api_offset = self._ep_next_api_offset
            total = 0
            last_res_full = False
            MAX_ROUNDS = 10  # max. 10x PAGE_SIZE = 1000 Eintraege pro Seite
            max_exact = 1000 if self._ep_sort_mode == "title" else PAGE_SIZE
            for _ in range(MAX_ROUNDS):
                res, total, raw_cnt = _mvw_query(
                    channel=ch,
                    offset=api_offset,
                    size=PAGE_SIZE,
                    search_term=pure_topic,
                    min_duration=self.min_duration,
                    sort_by=api_sort,
                    search_fields=["topic"],
                )
                for item in res:
                    ig = item.get("group", b"")
                    try:
                        ig_str = ig.decode("utf-8", "replace")
                    except Exception:
                        ig_str = str(ig)
                    # Sender-Prefix aus dem API-group_key herausrechnen (z.B. "ARD: Sportschau" → "Sportschau"),
                    # damit der Vergleich auch ohne Channel-Filter funktioniert (A-Z bei "Alle Mediatheken").
                    ig_pure = ig_str.split(": ", 1)[-1] if ": " in ig_str else ig_str
                    # Bei generischen Film/Doku-Containern (_FILM_TOPICS, z.B. "Kino",
                    # "Dokumentation") ist "group" der Filmtitel, nicht das Topic - ohne
                    # diesen Zusatzvergleich ueber das originale API-topic landen solche
                    # Rubriken aus A-Z/ABC sonst immer bei 0 Treffern.
                    it_topic = item.get("topic", b"")
                    try:
                        it_topic_str = it_topic.decode("utf-8", "replace") if isinstance(it_topic, bytes) else str(it_topic)
                    except Exception:
                        it_topic_str = ""
                    if ig_str == (pure_topic if ch else raw_str) or ig_pure == pure_topic or (it_topic_str and it_topic_str == pure_topic):
                        exact_items.append(item)
                api_offset += PAGE_SIZE
                last_res_full = (raw_cnt >= PAGE_SIZE)
                if not last_res_full:
                    break
                if len(exact_items) >= max_exact:
                    break
            self.ep_total = total
            self._ep_api_has_more = last_res_full
            self._ep_next_api_offset = api_offset

            if not exact_items:
                # Aus der A-Z-Liste kommen nur Namen ohne Stream
                exact_items = [it for it in local_items if it.get("stream_url_hd") or it.get("stream_url_sd")]

            self._fetch_episodes_result = exact_items
            self._fetch_error = None
        except Exception:
            self._fetch_error = _fmt_exc()
            self._fetch_episodes_result = list(local_items)
            
        self._fetching = False

    def _on_episodes_fetch_done(self):
        if self._fetch_error:
            _log("Episoden Fetch Fehler: " + str(self._fetch_error))

        is_direct_hits = self.cur_group_name.startswith(b">> Direkte Treffer")
        show_group = is_direct_hits or self.source_name == "Meine Favoriten"

        if self._ep_sort_mode == "title":
            # Sortierschluessel MUSS exakt dem Anzeigetext entsprechen (inkl. Topic-
            # Praefix bei show_group) - siehe _show_sv_sn_flat fuer denselben Fix.
            def _sort_key(i):
                lb = _episode_label(i["title"], i.get("group") if show_group else None, season=i.get("season"), episode=i.get("episode"))
                try:
                    return lb.decode("utf-8", "replace").lower()
                except Exception:
                    return str(lb).lower()
            self.cur_episodes = sorted(self._fetch_episodes_result, key=_sort_key)
            self.ep_has_more = False
        else:
            self.cur_episodes = self._fetch_episodes_result
            self.ep_has_more = getattr(self, "_ep_api_has_more", False)

        self._set_list([_episode_label(i["title"], i.get("group") if show_group else None, watched=is_watched(i.get("stream_url_hd") or i.get("stream_url_sd") or b""), season=i.get("season"), episode=i.get("episode")) for i in self.cur_episodes])

        if self.ep_total > 0 and (self.ep_has_more or self.ep_page > 0):
            self["status_label"].setText(_b("%d  \xc2\xb7  ~%d gesamt" % (len(self.cur_episodes), self.ep_total)))
        else:
            self["status_label"].setText(self._with_filter("%d Folgen" % len(self.cur_episodes)))
        if self._ep_sort_mode == "title":
            _ep_sort_lbl = "A-Z lokal (1000)"
        elif self._ep_sort_mode == "title_all":
            _ep_sort_lbl = "A-Z (alle)"
        else:
            _ep_sort_lbl = "Neueste zuerst"
        self["sort_label"].setText(_b(_ep_sort_lbl))

        self["hint_red"].setText(_b("Download"))
        self._set_hint_menu(self._episode_menu_hint())
        if self.source_name != "Meine Favoriten":
            self["hint_yellow"].setText("Suche (Server)")
        else:
            self["hint_yellow"].setText(_b(""))
        self["hint_blue"].setText(_b("Favorit"))
        self._update_ep_sort_hint()

        self._update_page_hint()
        self._update_info_hint()
        self._list_focus(0)
        self.last_index = -2
        try:
            self._first_desc_timer.stop()
        except Exception:
            pass
        self._first_desc_timer = eTimer()
        self._first_desc_timer.callback.append(self._force_first_desc)
        self._first_desc_timer.start(300, True)

    def _set_list(self, items):
        self._list_items  = list(items)
        self._list_sel    = 0
        self._list_scroll = 0
        self._render_list()

    def _get_list_index(self):
        if not self._list_items:
            return None
        return self._list_sel

    def _list_focus(self, idx, scroll=None):
        if not self._list_items:
            return
        self._list_sel = max(0, min(idx, len(self._list_items) - 1))
        if scroll is not None:
            self._list_scroll = max(0, scroll)
        if self._list_sel < self._list_scroll:
            self._list_scroll = self._list_sel
        elif self._list_sel >= self._list_scroll + _LIST_ROWS:
            self._list_scroll = self._list_sel - _LIST_ROWS + 1
        self._list_scroll = max(0, self._list_scroll)
        self._render_list()

    def _render_list(self):
        total = len(self._list_items)
        if total == 0:
            self._list_sel = self._list_scroll = 0
        else:
            self._list_sel = max(0, min(self._list_sel, total - 1))
            if self._list_sel < self._list_scroll:
                self._list_scroll = self._list_sel
            elif self._list_sel >= self._list_scroll + _LIST_ROWS:
                self._list_scroll = self._list_sel - _LIST_ROWS + 1
            # Kein oberes Clamping auf total-_LIST_ROWS: die letzte Seite darf
            # eine echte, nicht zurueckgezogene Teil-Seite sein (leere Zeilen
            # statt Ueberlappung mit der vorherigen Seite), siehe _list_step().
            self._list_scroll = max(0, self._list_scroll)
        # Offset der echten Gruppen in der MenuList (SV/SN-Sondereintraege davor,
        # siehe _sv_sn_offset()) - fuer den Favoriten-Check unten gebraucht, um
        # abs_idx auf den passenden groups_filtered-Eintrag (und damit Sender) abzubilden.
        group_offset = self._sv_sn_offset() if not self.current_search else 0
        for i in range(_LIST_ROWS):
            abs_idx = self._list_scroll + i
            if abs_idx < total:
                item = self._list_items[abs_idx]
                if isinstance(item, bytes):
                    try:
                        item = item.decode("utf-8", "replace")
                    except Exception:
                        item = str(item)
                if item.startswith("* "):
                    if self._dot_pix:
                        try:
                            self["list_dot_%d" % i].instance.setPixmap(self._dot_pix)
                        except Exception:
                            pass
                    self["list_dot_%d" % i].show()
                    item = item[2:]
                elif self.mode == MODE_GROUPS and is_favorite(_fav_group_key(_b(item), _group_channel(self, abs_idx - group_offset))):
                    if self._fav_pix:
                        try:
                            self["list_dot_%d" % i].instance.setPixmap(self._fav_pix)
                        except Exception:
                            pass
                    self["list_dot_%d" % i].show()
                elif self.mode == MODE_EPISODES and abs_idx < len(self.cur_episodes):
                    ep  = self.cur_episodes[abs_idx]
                    url = ep.get("stream_url_hd", b"") or ep.get("stream_url_sd", b"")
                    if url and is_episode_favorite(url):
                        if self._fav_pix:
                            try:
                                self["list_dot_%d" % i].instance.setPixmap(self._fav_pix)
                            except Exception:
                                pass
                        self["list_dot_%d" % i].show()
                    else:
                        self["list_dot_%d" % i].hide()
                else:
                    self["list_dot_%d" % i].hide()
                if self.mode == MODE_EPISODES and abs_idx < len(self.cur_episodes):
                    ep = self.cur_episodes[abs_idx]
                    if self.force_uhd:
                        base = _episode_stream_url(ep)
                        cands = uhd_url_candidates(base) if base else [base]
                        dl_pending = any(_is_download_pending(c) for c in cands) or _is_download_pending(base)
                    else:
                        dl_pending = _is_download_pending(_episode_stream_url(ep, prefer_720p=(get_download_quality() == "720p")))
                    if dl_pending:
                        self["list_dl_%d" % i].show()
                    else:
                        self["list_dl_%d" % i].hide()
                else:
                    self["list_dl_%d" % i].hide()
                self["list_label_%d" % i].setText(_b(item))
                self["list_label_%d" % i].show()
                if abs_idx == self._list_sel:
                    self["list_sel_%d" % i].show()
                else:
                    self["list_sel_%d" % i].hide()
            else:
                self["list_sel_%d"   % i].hide()
                self["list_label_%d" % i].hide()
                self["list_dot_%d"   % i].hide()
                self["list_dl_%d"    % i].hide()
        if self.mode == MODE_EPISODES:
            self._update_red_hint()
        _update_scrollbar_widget(
            self,
            1142 if IS_FHD else 766,
            150 if IS_FHD else 97,
            58 if IS_FHD else 38,
            _LIST_ROWS,
        )
        self._sync_dl_poll()

    def _sync_dl_poll(self):
        pending = self.mode == MODE_EPISODES and bool(
            _download_queue or _active_downloads)
        if pending:
            if not getattr(self, "_dl_poll_timer", None):
                self._dl_poll_timer = eTimer()
                self._dl_poll_timer.callback.append(self._poll_dl_icons)
            self._dl_poll_timer.start(2000, True)
        elif getattr(self, "_dl_poll_timer", None):
            try:
                self._dl_poll_timer.stop()
            except Exception:
                pass

    def _poll_dl_icons(self):
        self._render_list()

    def _list_step(self, step):
        total = len(self._list_items)
        if total == 0:
            return
        old_sel    = self._list_sel
        old_scroll = self._list_scroll
        new_sel    = (old_sel + step) % total
        self._list_sel = new_sel
        if self._list_sel < old_scroll or self._list_sel >= old_scroll + _LIST_ROWS:
            # Beim Verlassen der sichtbaren Seite springt der neue Eintrag an den
            # Seitenrand in Bewegungsrichtung (Systemlisten-Verhalten: runter ->
            # Eintrag oben, hoch -> Eintrag unten), statt zeilenweise mit dem
            # Cursor am Rand kleben zu bleiben. Deckt Wrap-around automatisch mit ab.
            if step > 0:
                self._list_scroll = self._list_sel
            else:
                self._list_scroll = self._list_sel - _LIST_ROWS + 1
        # Kein oberes Clamping auf total-_LIST_ROWS: die letzte Seite darf eine
        # echte, nicht zurueckgezogene Teil-Seite sein (leere Zeilen unterhalb
        # des letzten Eintrags statt Ueberlappung mit der vorherigen Seite).
        self._list_scroll = max(0, self._list_scroll)
        if self._list_scroll != old_scroll:
            self._render_list()
        else:
            old_row = old_sel - old_scroll
            new_row = self._list_sel - self._list_scroll
            if 0 <= old_row < _LIST_ROWS:
                self["list_sel_%d" % old_row].hide()
            if 0 <= new_row < _LIST_ROWS:
                self["list_sel_%d" % new_row].show()
        # hint_red haengt vom Pending-Status der jeweils markierten Folge ab
        # (siehe on_download/_cancel_pending_download) - ohne diesen Aufruf
        # bleibt "Download abbrechen" beim Weiterblaettern faelschlich stehen.
        if self.mode == MODE_EPISODES:
            self._update_red_hint()

    def _enqueue_single_episode(self, item, callback, target_dir=None):
        """Loest die Stream-URL einer Episode auf und reiht sie in die
        Download-Queue ein. Ruft callback(state) GENAU EINMAL auf, state ist
        "started"/"queued"/"duplicate"/"failed" - bei ZDF UHD (force_uhd)
        asynchron per Hintergrund-Thread + reactor.callFromThread, sonst
        synchron. Gemeinsame Basis fuer Einzel- (on_download) und
        Sammel-Downloads (_do_bulk_download). target_dir wird nur bei
        Sammel-Downloads gesetzt (eigener Unterordner je Seite/Staffel)."""
        try:
            if self.force_uhd or item.get("uhd"):
                base = _episode_stream_url(item)
                if not base:
                    callback("failed")
                    return
                desc     = item.get("description", b"")
                dur      = item.get("duration", b"")
                dl_topic = item.get("group") or self.cur_group_name if self.cur_group_name.startswith(b">> Direkte Treffer") else self.cur_group_name
                _title   = _download_title(item["title"], item.get("season"), item.get("episode"))
                _web = item.get("url_website", b"")
                _sub = item.get("url_subtitle", b"")
                def _enqueue_uhd(_u=base, _tl=_title, _dt=dl_topic, _d=desc, _dr=dur, _w=_web, _su=_sub, _cb=callback, _td=target_dir):
                    from twisted.internet import reactor
                    try:
                        final = (resolve_uhd_url_via_document_api(_w) if _w else None) or resolve_uhd_url(_u)
                    except Exception:
                        final = _u
                    def _do():
                        state = _enqueue_download(_tl, final, _dt, _d, _dr, target_dir=_td, subtitle_url=_su, website=_w)
                        _cb(state)
                    reactor.callFromThread(_do)
                t = threading.Thread(target=_enqueue_uhd)
                t.daemon = True
                t.start()
                return

            url = _episode_stream_url(item, prefer_720p=(get_download_quality() == "720p"))
            if not url:
                callback("failed")
                return

            desc = item.get("description", b"")
            dur  = item.get("duration", b"")
            dl_topic = item.get("group") or self.cur_group_name if self.cur_group_name.startswith(b">> Direkte Treffer") else self.cur_group_name
            sub_url = item.get("url_subtitle", b"")

            state = _enqueue_download(_download_title(item["title"], item.get("season"), item.get("episode")), url, dl_topic, desc, dur, target_dir=target_dir, subtitle_url=sub_url, website=item.get("url_website") or b"")
            callback(state)
        except Exception:
            _log("_enqueue_single_episode Fehler: " + _fmt_exc())
            callback("failed")

    def on_download(self):
        if self.mode != MODE_EPISODES:
            return
        idx = self._get_list_index()
        if idx is None or idx >= len(self.cur_episodes):
            return
        item = self.cur_episodes[idx]

        # Laeuft dieser Download bereits (aktiv oder in der Warteschlange)?
        # Dann bricht Rot ihn stattdessen ab, statt einen Duplikat-Hinweis zu
        # zeigen. Nur fuer den Normalfall, nicht bei ZDF UHD (force_uhd) -
        # dort ist die tatsaechlich eingereihte URL erst nach der
        # asynchronen Document-API-Aufloesung bekannt, ein Pending-Check
        # vorher ist nicht zuverlaessig moeglich.
        if not self.force_uhd:
            url = _episode_stream_url(item, prefer_720p=(get_download_quality() == "720p"))
            if url and _is_download_pending(url):
                self._cancel_pending_download(url)
                return

        def _done(state):
            if state == "duplicate":
                self._show_toast("Bereits in der Warteschlange")
            elif state == "queued":
                self._show_toast("Zur Warteschlange hinzugef\xc3\xbcgt", added=True)
            elif state == "started":
                self._show_toast("Download gestartet", added=True)
            else:
                self["status_label"].setText(_b("Kein Stream verf\xc3\xbcgbar"))
                return
            self._update_red_hint()
            self._render_list()

        target_dir = None
        if get_download_subfolder():
            show = item.get("group") or self.cur_group_name
            if show and not show.startswith(b">> "):
                target_dir = _show_target_dir(show)[0]
        self._enqueue_single_episode(item, _done, target_dir=target_dir)

    def _cancel_pending_download(self, url):
        """Bricht einen bereits laufenden oder wartenden Download ab (per
        URL) - Gegenstueck zum Enqueue in on_download()."""
        was_active = _find_active_download(url)
        if was_active:
            _cancel_current_download(was_active)
            self._show_toast("Download wird abgebrochen", added=False)
        elif _cancel_queued_download(url):
            self._show_toast("Aus Warteschlange entfernt", added=False)
        else:
            self._show_toast("Bereits abgeschlossen")
        self._update_red_hint()
        self._render_list()
        if was_active:
            # cancel() setzt nur ein Signal - der Downloader-Thread braucht
            # noch einen Moment, bis er es bemerkt und wirklich stoppt.
            # _render_list() direkt danach sieht ihn daher oft noch als
            # aktiv, "Download abbrechen" bliebe faelschlich stehen (der
            # 2s-Poll in _sync_dl_poll() haette sich zu diesem Zeitpunkt
            # bereits selbst abgeschaltet). Ein einmaliger Nachtrigger holt
            # den korrekten Zustand zuverlaessig nach.
            t = eTimer()
            t.callback.append(self._render_list)
            t.start(1000, True)
            self._cancel_recheck_timer = t

    def on_download_menu(self):
        """MENU in der Episodenansicht: Auswahlmenu fuer Sammel-Downloads
        (ganze Seite, oder eine auf der aktuellen Seite erkannte Staffel) und
        TMDb-Infos. Die Gruppenansicht hat ein eigenes Menue, siehe _on_group_menu.
        VTis Keymap bindet KEY_MENU mit "mr" (Make+Repeat) statt nur "m" wie
        bei OpenATV - bei laengerem Halten koennte das mehrfach feuern und
        mehrere Picker-Fenster stapeln, daher die Sperre unten."""
        if self.mode == MODE_GROUPS:
            self._on_group_menu()
            return
        if not self.cur_episodes:
            return
        if getattr(self, "_download_menu_open", False):
            return
        seasons_found = []
        seen = set()
        for it in self.cur_episodes:
            s = _effective_season(it)
            if s is not None and s not in seen:
                seen.add(s)
                seasons_found.append(s)
        seasons_found.sort()

        marked = [it for it in self.cur_episodes
                  if is_watched(it.get("stream_url_hd") or it.get("stream_url_sd") or b"")]

        choices = [(_b("Alle Eintr\xc3\xa4ge dieser Seite downloaden (%d)" % len(self.cur_episodes)), ("page", None))]
        for s in seasons_found:
            cnt = sum(1 for it in self.cur_episodes if _effective_season(it) == s)
            choices.append((_b("Staffel %d downloaden (%d Folgen)" % (s, cnt)), ("season", s)))
        if marked:
            choices.append((_b("Nur markierte Folgen downloaden (%d)" % len(marked)), ("marked", None)))
        tmdb_queries = self._tmdb_episode_queries()
        for label, query in tmdb_queries:
            choices.append((label, ("tmdb", query)))

        def _cb(res):
            self._download_menu_open = False
            if not res:
                return
            kind, val = res
            if kind == "page":
                self._do_bulk_download(list(self.cur_episodes))
            elif kind == "season":
                matching = [it for it in self.cur_episodes if _effective_season(it) == val]
                self._do_bulk_download(matching)
            elif kind == "marked":
                self._do_bulk_download(marked)
            elif kind == "tmdb":
                self._open_tmdb(val)

        self._download_menu_open = True
        self.session.openWithCallback(_cb, OeMediathekPickerScreen, _b("Optionen" if tmdb_queries else "Download-Optionen"), choices)

    def _do_bulk_download(self, items):
        if not items:
            return
        # Nach Staffel/Folge sortieren, falls vorhanden, sonst Originalreihenfolge
        # beibehalten (siehe _episode_order_key).
        indexed = list(enumerate(items))
        indexed.sort(key=lambda pair: _episode_order_key(pair[1], pair[0]))
        sorted_items = [it for _, it in indexed]

        target_dir, folder = _show_target_dir(self.cur_group_name)

        counts = {"started": 0, "queued": 0, "duplicate": 0, "failed": 0}
        remaining = [len(sorted_items)]

        def _one_done(state):
            counts[state] = counts.get(state, 0) + 1
            remaining[0] -= 1
            if remaining[0] <= 0:
                added = counts["started"] + counts["queued"]
                if target_dir:
                    msg = "%d Folgen in Ordner \"%s\" hinzugef\xc3\xbcgt" % (added, folder)
                else:
                    msg = "%d Folgen zur Warteschlange hinzugef\xc3\xbcgt" % added
                extra = []
                if counts["duplicate"]:
                    extra.append("%d bereits vorhanden" % counts["duplicate"])
                if counts["failed"]:
                    extra.append("%d ohne Stream" % counts["failed"])
                if extra:
                    msg += " (" + ", ".join(extra) + ")"
                self._show_toast(msg, added=bool(added))
                self._render_list()

        if self.force_uhd:
            # Bei ZDF UHD serialisiert im Hintergrund-Thread auflösen und
            # einreihen: _enqueue_single_episode() würde hier pro Folge einen
            # eigenen Thread für die Document-API-Auflösung starten, die
            # Einreihung in die Queue haette dann rein vom Netzwerk-Timing
            # abgehangen (Race Condition) statt von sorted_items' Reihenfolge.
            def _bulk_uhd_worker():
                from twisted.internet import reactor
                for it in sorted_items:
                    base = _episode_stream_url(it)
                    if not base:
                        reactor.callFromThread(_one_done, "failed")
                        continue
                    desc     = it.get("description", b"")
                    dur      = it.get("duration", b"")
                    dl_topic = it.get("group") or self.cur_group_name if self.cur_group_name.startswith(b">> Direkte Treffer") else self.cur_group_name
                    _title   = _download_title(it["title"], it.get("season"), it.get("episode"))
                    _web     = it.get("url_website", b"")
                    _sub     = it.get("url_subtitle", b"")
                    try:
                        final = (resolve_uhd_url_via_document_api(_web) if _web else None) or resolve_uhd_url(base)
                    except Exception:
                        final = base
                    def _do(_tl=_title, _f=final, _dt=dl_topic, _d=desc, _dr=dur, _td=target_dir, _su=_sub, _w=_web):
                        st = _enqueue_download(_tl, _f, _dt, _d, _dr, target_dir=_td, subtitle_url=_su, website=_w)
                        _one_done(st)
                    reactor.callFromThread(_do)
            t = threading.Thread(target=_bulk_uhd_worker)
            t.daemon = True
            t.start()
        else:
            for it in sorted_items:
                self._enqueue_single_episode(it, _one_done, target_dir=target_dir)

    def on_ok(self):
        try:
            idx = self._get_list_index()
            _log("on_ok mode=%d idx=%s" % (self.mode, str(idx)))
            if idx is None:
                return
            # Episode-Favoriten-Sortiermodus: OK = Greifen oder Ablegen
            if self._ep_fav_sort_mode:
                if self._ep_fav_grabbed is None:
                    self._ep_fav_grabbed = idx
                    self._list_items = self._ep_fav_list_entries()
                    self._list_focus(idx)
                    self._ep_fav_update_hints()
                else:
                    self._ep_fav_grabbed = None
                    self._list_items = self._ep_fav_list_entries()
                    self._render_list()
                    self._ep_fav_update_hints()
                return
            # Favoriten-Sortiermodus: OK = Greifen oder Ablegen
            if self._fav_sort_mode:
                if self._fav_grabbed is None:
                    self._fav_grabbed = idx
                    self._list_items = self._fav_list_entries()
                    self._list_focus(idx)
                    self._fav_update_hints()
                else:
                    self._fav_grabbed = None
                    self._show_groups(restore_pos=True)
                return
            if self.mode == MODE_GROUPS:
                offset = self._sv_sn_offset()
                if offset >= 1 and idx == 0:
                    self._prefetch_sv_sn("sv")
                elif offset == 2 and idx == 1:
                    self._prefetch_sv_sn("sn")
                elif idx - offset < len(self.groups_filtered):
                    self._start_episode_fetch(idx - offset)
            else:
                if idx < len(self.cur_episodes):
                    item = self.cur_episodes[idx]

                    if self.force_uhd or item.get("uhd"):
                        base = _episode_stream_url(item)
                        if not base:
                            self["status_label"].setText(_b("Kein Stream verf\xc3\xbcgbar"))
                            return
                        add_to_history(item, uhd=True)
                        _title = item["title"]
                        _sess  = self.session
                        _web   = item.get("url_website", b"")
                        _ch    = item.get("channel") or b"ZDF"
                        def _play_uhd(_u=base, _t=_title, _s=_sess, _w=_web, _c=_ch):
                            from twisted.internet import reactor
                            try:
                                final = (resolve_uhd_url_via_document_api(_w) if _w else None) or resolve_uhd_url(_u)
                            except Exception:
                                final = _u
                            reactor.callFromThread(play_stream_async, _s, final, _t, website=_w, channel=_c)
                        t = threading.Thread(target=_play_uhd)
                        t.daemon = True
                        t.start()
                        return

                    url_hd = item.get("stream_url_hd", b"")
                    url_sd = item.get("stream_url_sd", b"")

                    options = []
                    if url_hd:
                        options.append((_b("Hohe Qualit\xc3\xa4t (1080p)"), url_hd))
                    if url_sd and url_sd != url_hd:
                        options.append((_b("720p"), url_sd))

                    sq = get_stream_quality()
                    if len(options) > 1 and sq == "ask":
                        self.session.openWithCallback(
                            lambda url, it=item: self.play_selected_quality(url, it),
                            OeMediathekPickerScreen,
                            title="Qualit\xc3\xa4t w\xc3\xa4hlen:",
                            choices=options,
                        )
                    elif options:
                        url = (url_sd if (url_sd and url_sd != url_hd) else url_hd) if sq == "720p" else (url_hd if url_hd else url_sd)
                        _log("Starte direkt: " + str(item["title"]))
                        add_to_history(item)
                        play_stream_async(self.session, url, item["title"], website=item.get("url_website") or b"", channel=item.get("channel") or b"")
                    else:
                        self["status_label"].setText("Kein Stream gefunden!")
                        _log("Kein abspielbarer Stream fuer: " + str(item["title"]))
        except Exception:
            _log("on_ok Fehler: " + _fmt_exc())

    def play_selected_quality(self, url, item):
        if url:
            _log("Starte (Auswahl): " + str(item["title"]))
            add_to_history(item)
            play_stream_async(self.session, url, item["title"], website=item.get("url_website") or b"", channel=item.get("channel") or b"")

    def on_cancel(self):
        if self._ep_fav_sort_mode:
            if self._ep_fav_order_backup is not None:
                self.cur_episodes = list(self._ep_fav_order_backup)
            self._ep_fav_sort_mode = False
            self._ep_fav_grabbed = None
            self._ep_fav_order_backup = None
            self._list_items = self._ep_fav_list_entries()
            self._render_list()
            self._ep_fav_update_hints()
            return
        if self._fav_sort_mode:
            # Sortiermodus abbrechen: Reihenfolge wiederherstellen
            if self._fav_order_backup is not None:
                orig = self._fav_order_backup
                backed = {gname: gitems for gname, gitems in self.groups_filtered}
                self.groups_filtered = [(g, backed.get(g, [])) for g in orig if g in backed]
            self._fav_sort_mode = False
            self._fav_grabbed = None
            self._fav_order_backup = None
            self._show_groups()
            return
        if self.mode == MODE_EPISODES:
            if self._fav_show_episodes or self._is_history:
                self.close()
                return
            if self._sv_mode or self._sn_mode:
                self._sv_reset()
                return
            if self.force_uhd:
                self.close()
                return
            self["title_label"].setText(self.source_name)
            self._show_groups(restore_pos=True)
            return
        elif self._sv_mode or self._sn_mode:
            self._sv_reset()
        elif self.alpha_letter:
            self.alpha_letter = None
            self.page = 0
            self._paged_total = 0
            self._paged_has_more = False
            self._groups_next_api_offset = 0
            self.all_items = []
            self.groups = []
            self.groups_filtered = []
            self._set_list([])
            self["description_text"].setText(_b(""))
            self._start_fetch()
        else:
            self.close()

    def on_red(self):
        if self.mode == MODE_EPISODES:
            if self._ep_fav_sort_mode:
                self._ep_fav_toggle_sort_mode()
                return
            self.on_download()
            return
        elif self.source_name == "Meine Favoriten":
            self._fav_toggle_sort_mode()
        elif self._is_category:
            self._open_filter()
        else:
            self.open_alpha_picker()

    # ------------------------------------------------------------------
    # Favoriten-Sortiermodus
    # ------------------------------------------------------------------
    def _fav_toggle_sort_mode(self):
        if not self._fav_sort_mode:
            # Sortiermodus einschalten
            self._fav_sort_mode = True
            self._fav_grabbed = None
            self._fav_order_backup = [gname for gname, _ in self.groups_filtered]
            self._fav_update_hints()
            self._show_groups(restore_pos=True)
        else:
            # Sortiermodus beenden und speichern
            self._fav_sort_mode = False
            self._fav_grabbed = None
            self._fav_order_backup = None
            reorder_favorites([gname for gname, _ in self.groups_filtered])
            self._show_toast(_b("Reihenfolge gespeichert"), added=True)
            self._show_groups()

    def _fav_update_hints(self):
        if self._fav_sort_mode:
            self["hint_red"].setText(_b("Fertig"))
            self._set_hint_menu("")
            self["hint_info"].setText(_b(""))
            self["hint_green"].setText(_b("R\xc3\xbcckg\xc3\xa4ngig"))
            self["hint_yellow"].setText(_b(""))
            self["hint_blue"].setText(_b("Favorit l\xc3\xb6schen"))
            if self._fav_grabbed is None:
                self["hint_page"].setText(_b("OK = Greifen"))
            else:
                self["hint_page"].setText(_b("OK = Ablegen"))
        else:
            self._update_red_hint()
            self["hint_green"].setText(_b(""))
            if self._fav_show_episodes:
                self["hint_yellow"].setText(_b("Folgen > Gruppen"))
            else:
                self["hint_yellow"].setText(_b("Gruppen > Folgen"))
            self["hint_page"].setText(_b(""))

    def _fav_move(self, direction):
        """Gegriffenen Favoriten um eine Position nach oben (-1) oder unten (+1) verschieben."""
        if not self._fav_sort_mode or self._fav_grabbed is None:
            return
        idx = self._fav_grabbed
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.groups_filtered):
            return
        # Tauschen
        self.groups_filtered[idx], self.groups_filtered[new_idx] = \
            self.groups_filtered[new_idx], self.groups_filtered[idx]
        self._fav_grabbed = new_idx
        # Liste neu aufbauen und Cursor auf neuer Position setzen
        self._list_items = self._fav_list_entries()
        self._list_focus(new_idx)

    def _fav_list_entries(self):
        """Erstellt die MenuList-Eintraege fuer den Favoriten-Sortiermodus.
        Der gegriffene Eintrag bekommt einen Pfeil-Prefix als visuellen Marker."""
        entries = []
        for i, (gname, _) in enumerate(self.groups_filtered):
            if i == self._fav_grabbed:
                entries.append(_b("\xc2\xbb ") + gname)
            else:
                entries.append(gname)
        return entries

    def _list_len(self):
        if self.mode == MODE_EPISODES:
            return len(self.cur_episodes)
        # SV/SN-Sondereinträge sind in der MenuList, aber nicht in groups_filtered
        return len(self.groups_filtered) + (self._sv_sn_offset() if not self.current_search else 0)

    def on_up(self):
        if self._ep_fav_sort_mode and self._ep_fav_grabbed is not None:
            self._ep_fav_move(-1)
        elif self._fav_sort_mode and self._fav_grabbed is not None:
            self._fav_move(-1)
        else:
            self._list_step(-1)

    def on_down(self):
        if self._ep_fav_sort_mode and self._ep_fav_grabbed is not None:
            self._ep_fav_move(1)
        elif self._fav_sort_mode and self._fav_grabbed is not None:
            self._fav_move(1)
        else:
            self._list_step(1)

    def on_page_up(self):
        if self._fav_sort_mode and self._fav_grabbed is not None:
            return
        if self._ep_fav_sort_mode and self._ep_fav_grabbed is not None:
            return
        if not self._list_items:
            return
        cur_page = self._list_scroll // _LIST_ROWS
        if self._list_scroll > 0:
            new_scroll = max(0, (cur_page - 1) * _LIST_ROWS)
            new_sel = new_scroll
        else:
            new_scroll = 0
            new_sel = 0
        self._list_focus(new_sel, scroll=new_scroll)

    def on_page_down(self):
        if self._fav_sort_mode and self._fav_grabbed is not None:
            return
        if self._ep_fav_sort_mode and self._ep_fav_grabbed is not None:
            return
        if not self._list_items:
            return
        total = len(self._list_items)
        cur_page = self._list_scroll // _LIST_ROWS
        next_scroll = (cur_page + 1) * _LIST_ROWS
        if next_scroll < total:
            new_scroll = next_scroll
            new_sel = new_scroll
        else:
            new_scroll = self._list_scroll
            new_sel = total - 1
        self._list_focus(new_sel, scroll=new_scroll)

    def open_alpha_picker(self):
        try:
            self.session.openWithCallback(self.do_alpha_filter, OeMediathekAlphaPickerScreen)
        except Exception:
            _log("open_alpha_picker: " + _fmt_exc())

    def do_alpha_filter(self, letter):
        if letter is None:
            return
        _log("Starte ABC Deep-Fetch fuer: " + letter)
        self.alpha_letter = letter
        self.page = 0
        self.mode = MODE_GROUPS

        self["status_label"].setText("Suche '%s' ..." % letter)
        self._set_list([])
        self["description_text"].setText(_b(""))

        self._fetching = True
        self._fetch_target = "alpha"
        self._fetch_alpha_result = []
        self._fetch_error = None

        t = threading.Thread(target=self._fetch_alpha_thread, args=(letter,))
        t.daemon = True
        t.start()
        if self._poll_timer:
            self._poll_timer.start(300, True)

    def _fetch_alpha_thread(self, letter):
        try:
            ch = _AZ_CH_MAP.get(self.source_name)

            # Topics direkt vom /api/topics-Endpunkt holen (vollstaendig, auch ohne Sender-Filter)
            all_topics = get_topics(channel=ch)
            if letter == "#":
                filtered_topics = [t for t in all_topics
                                   if t[0:1].upper() not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
            else:
                filtered_topics = [t for t in all_topics
                                   if t[0:1].upper() == letter]
            ch_bytes = ch.encode("utf-8") if ch else b""
            self._fetch_alpha_result = [
                {"group": t.encode("utf-8"), "title": t.encode("utf-8"),
                 "channel": ch_bytes, "topic": t.encode("utf-8")}
                for t in filtered_topics
            ]
        except Exception:
            self._fetch_error = _fmt_exc()
        self._fetching = False

    def _on_alpha_fetch_done(self):
        if self._fetch_error:
            _log("Alpha Fetch Fehler: " + str(self._fetch_error))
            self["status_label"].setText("Fehler bei der Suche!")
            return

        self._has_more = False
        self._paged_has_more = False
        self.groups = _build_groups(self._fetch_alpha_result, self.sort_mode)
        self.groups_filtered = list(self.groups)

        _log("Alpha Deep-Fetch beendet: %d Gruppen" % len(self.groups_filtered))
        self._show_groups()

    def toggle_favorite(self):
        try:
            idx = self._get_list_index()
            if idx is None:
                return
            # Sondereintraege koennen nicht als Favorit hinzugefuegt werden,
            # aber falls versehentlich gespeichert: loeschen ermoeglichen
            offset = self._sv_sn_offset()
            if idx < offset:
                return
            real_idx = idx - offset
            if real_idx >= len(self.groups_filtered):
                return
            gname, gitems = self.groups_filtered[real_idx]

            # Andere Sondergruppen koennen nicht als Favorit gespeichert werden
            if gname.startswith(b">> "):
                return

            # Kanal direkt aus dem ersten Item der Gruppe lesen — zuverlaessig auch
            # in der Favoriten-Ansicht und bei "Alle Mediatheken"
            channel = b""
            if gitems:
                channel = gitems[0].get("channel", b"") or b""
            # Praefixierter Key statt blossem Titel - sonst kollidieren gleichnamige
            # Sendungen verschiedener Sender (z.B. "Die Bergretter" in ZDF Mediathek
            # UND ZDF UHD), siehe _fav_group_key().
            fav_key = _fav_group_key(gname, channel)

            if is_favorite(fav_key):
                remove_favorite(fav_key)
                self._show_toast("Favorit entfernt", added=False)
                # In der Favoriten-Ansicht den Eintrag sofort aus der Liste entfernen
                if self.source_name == "Meine Favoriten":
                    self.groups = [(n, i) for n, i in self.groups if n != gname]
                    self.groups_filtered = [(n, i) for n, i in self.groups_filtered if n != gname]
                    self._show_groups()
                    # Cursor auf sinnvolle Position setzen (bleibt beim gleichen Index, clamped)
                    new_len = len(self.groups_filtered)
                    if new_len > 0:
                        new_pos = min(real_idx, new_len - 1)
                        self._list_focus(new_pos)
            else:
                add_favorite(fav_key, channel)
                self._show_toast("Favorit hinzugefügt!", added=True)
            self._update_red_hint()
            self._update_blue_hint()
            self._render_list()
        except Exception:
            _log("toggle_favorite: " + _fmt_exc())

    def _show_toast(self, msg, added=True):
        try:
            self._toast_timer.stop()
            if self._saved_status is None:
                try:
                    self._saved_status = self["status_label"].getText()
                except Exception:
                    self._saved_status = ""
            prefix = "[+] " if added else "[-] "
            self["status_label"].setText(_b(prefix + msg))
            self._toast_timer.start(2500, True)
        except Exception:
            pass

    def _clear_toast(self):
        try:
            if self._saved_status is not None:
                self["status_label"].setText(_b(self._saved_status))
                self._saved_status = None
            else:
                self["status_label"].setText(_b(""))
        except Exception:
            pass

    def _update_info_hint(self):
        if self.mode != MODE_EPISODES:
            return
        try:
            idx = self._get_list_index()
            if idx is not None and idx < len(self.cur_episodes):
                item = self.cur_episodes[idx]
                url = item.get("stream_url_hd") or item.get("stream_url_sd") or b""
                if url and is_watched(url):
                    self["hint_info"].setText(_b("INFO / EPG\nDemarkieren"))
                    return
        except Exception:
            pass
        self["hint_info"].setText(_b("INFO / EPG\nMarkieren"))

    def _update_ep_sort_hint(self):
        if self.mode != MODE_EPISODES or self._is_history:
            return
        if self.source_name == "Meine Favoriten" and self._fav_show_episodes:
            return
        if self.force_uhd and self.zdf_uhd_static:
            self["hint_green"].setText(_b(""))
            return
        if self._sv_mode or self._sn_mode:
            if self._ep_sort_mode == "timestamp":
                self["hint_green"].setText(_b("nach Uhrzeit > A-Z"))
            else:
                self["hint_green"].setText(_b("A-Z > nach Uhrzeit"))
            return
        if self._ep_sort_mode == "timestamp":
            self["hint_green"].setText(_b("Neueste zuerst > A-Z lokal (1000)"))
        elif self._ep_sort_mode == "title":
            self["hint_green"].setText(_b("A-Z lokal (1000) > A-Z (alle)"))
        else:
            self["hint_green"].setText(_b("A-Z (alle) > Neueste zuerst"))

    def cycle_ep_sort(self):
        if self._sv_mode or self._sn_mode:
            self._ep_sort_mode = "title" if self._ep_sort_mode == "timestamp" else "timestamp"
            self["description_text"].setText(_b(""))
            self._show_sv_sn_flat(self._sv_sn_date_str)
            return
        if self._ep_sort_mode == "timestamp":
            self._ep_sort_mode = "title"
        elif self._ep_sort_mode == "title":
            self._ep_sort_mode = "title_all"
        else:
            self._ep_sort_mode = "timestamp"
        self.ep_page = 0
        self._ep_next_api_offset = 0
        self.ep_has_more = False
        self._set_list([])
        self["description_text"].setText(_b(""))
        self._start_episode_fetch(self.cur_group_idx - self._sv_sn_offset(), reset_sort=False)

    def _update_blue_hint(self):
        if self.mode == MODE_EPISODES:
            try:
                idx = self._get_list_index()
                if idx is not None and idx < len(self.cur_episodes):
                    item = self.cur_episodes[idx]
                    url = item.get("stream_url_hd") or item.get("stream_url_sd") or b""
                    if url and is_episode_favorite(url):
                        self["hint_blue"].setText(_b("Favorit l\xc3\xb6schen"))
                        return
            except Exception:
                pass
            self["hint_blue"].setText(_b("Favorit"))
            return
        try:
            idx = self._get_list_index()
            if idx is not None:
                offset = self._sv_sn_offset()
                if idx < offset:
                    self["hint_blue"].setText(_b(""))
                    return
                real_idx = idx - offset
                if real_idx < len(self.groups_filtered):
                    gname, gitems = self.groups_filtered[real_idx]
                    if gname.startswith(b">> "):
                        self["hint_blue"].setText(_b(""))
                        return
                    channel = (gitems[0].get("channel", b"") or b"") if gitems else b""
                    if is_favorite(_fav_group_key(gname, channel)):
                        self["hint_blue"].setText(_b("Favorit l\xc3\xb6schen"))
                        return
        except Exception:
            pass
        self["hint_blue"].setText(_b("Favorit"))

    def _set_hint_menu(self, text):
        """Setzt hint_menu und passt die Groesse/Position von hint_red an -
        zweizeilig (Status oben, MENU-Hinweis darunter) wenn text gesetzt
        ist, sonst wieder die volle Zeilenhoehe wie die anderen Farbtasten
        (z.B. "ABC-Auswahl", "Sortieren"), damit der Text dort nicht nach
        oben verschoben wirkt."""
        self["hint_menu"].setText(_b(text))
        try:
            if text:
                if IS_FHD:
                    self["hint_red"].instance.resize(scale_size(350, 45))
                    self["hint_red"].instance.move(scale_point(68, 965))
                else:
                    self["hint_red"].instance.resize(scale_size(233, 28))
                    self["hint_red"].instance.move(scale_point(42, 636))
            else:
                if IS_FHD:
                    self["hint_red"].instance.resize(scale_size(350, 100))
                    self["hint_red"].instance.move(scale_point(68, 960))
                else:
                    self["hint_red"].instance.resize(scale_size(233, 60))
                    self["hint_red"].instance.move(scale_point(42, 634))
        except Exception:
            pass

    def _episode_menu_hint(self):
        return "MENU = Optionen" if _tmdb_opener() else "MENU = Sammel-Download"

    def _group_menu_hint(self):
        if self._tmdb_group_query():
            return "MENU = Optionen" if self._can_filter() else "MENU = TMDb-Infos"
        return "MENU = Filter" if self._can_filter() else ""

    def _on_group_menu(self):
        """MENU in der Gruppenansicht: Filter und TMDb-Infos. Gibt es nur
        eines davon, oeffnet es sich ohne Auswahl."""
        # execing: unter VTi feuert MENU beim Halten mehrfach, siehe on_download_menu
        if not self.execing or self._fetching:
            return
        query = self._tmdb_group_query()
        if not self._can_filter():
            if query:
                self._open_tmdb(query)
        elif not query:
            self._open_filter()
        else:
            def _cb(choice):
                if choice == "filter":
                    self._open_filter()
                elif choice == "tmdb":
                    self._open_tmdb(query)

            choices = [("Filter", "filter"), (_b("TMDb-Infos: ") + query, "tmdb")]
            self.session.openWithCallback(_cb, OeMediathekPickerScreen, "Optionen", choices)

    def _tmdb_group_query(self):
        """TMDb-Suchbegriff der markierten Gruppe, leer wenn das TMDb-Plugin
        fehlt oder ein Sondereintrag markiert ist."""
        if self.mode != MODE_GROUPS or self._fav_sort_mode or not _tmdb_opener():
            return _b("")
        idx = self._get_list_index()
        if idx is None:
            return _b("")
        real_idx = idx - self._sv_sn_offset()
        if real_idx < 0 or real_idx >= len(self.groups_filtered):
            return _b("")
        gname = _b(self.groups_filtered[real_idx][0])
        if gname.startswith(_b(">> ")):
            return _b("")
        return _tmdb_query(gname, _group_channel(self, real_idx))

    def _tmdb_episode_queries(self):
        """TMDb-Suchen zur markierten Folge als Liste von (Beschriftung,
        Suchbegriff). TMDb findet nur Filme und ganze Serien, keine einzelnen
        Folgentitel: bei erkannter Staffel daher nur der Sendungsname, bei
        Film-Rubriken ("Filme in der ARD") nur der Titel, sonst beides."""
        import re
        idx = self._get_list_index()
        if not _tmdb_opener() or idx is None or idx >= len(self.cur_episodes):
            return []
        item = self.cur_episodes[idx]
        channel = item.get("channel") or b""
        title = _tmdb_query(item.get("title") or b"", channel)
        show = _tmdb_query(item.get("group") or b"", channel)
        film = (_b("TMDb Film: ") + title, title)
        series = (_b("TMDb Sendung: ") + show, show)
        if not show or show == title:
            return [film] if title else []
        if not title or _effective_season(item) is not None:
            return [series]
        show_text = show.decode("utf-8", "replace") if isinstance(show, bytes) else show
        if re.search(r'\b(spiel|fernseh|kurz)?filme?\b', show_text, re.IGNORECASE | re.UNICODE):
            return [film]
        return [series, film]

    def _open_tmdb(self, query):
        try:
            _tmdb_opener()(self.session, query)
        except Exception:
            _log("_open_tmdb: " + _fmt_exc())
            self._show_toast(_b("TMDb-Suche nicht m\xc3\xb6glich"), added=False)

    def _update_red_hint(self):
        if self._ep_fav_sort_mode:
            # Waehrend des Episoden-Favoriten-Sortiermodus verwaltet
            # _ep_fav_update_hints() Rot ("Fertig") selbst - _render_list()
            # ruft diese Funktion aber unconditional bei MODE_EPISODES auf,
            # ohne diesen Guard wuerde sie "Fertig" sofort wieder auf
            # "Download" zuruecksetzen.
            return
        if self.mode == MODE_EPISODES:
            try:
                idx = self._get_list_index()
                if idx is not None and idx < len(self.cur_episodes) and not self.force_uhd:
                    item = self.cur_episodes[idx]
                    url = _episode_stream_url(item, prefer_720p=(get_download_quality() == "720p"))
                    if url and _is_download_pending(url):
                        self["hint_red"].setText(_b("Download abbrechen"))
                        self._set_hint_menu(self._episode_menu_hint())
                        return
            except Exception:
                pass
            self["hint_red"].setText(_b("Download"))
            self._set_hint_menu(self._episode_menu_hint())
        elif self.source_name == "Meine Favoriten":
            self._set_hint_menu(self._group_menu_hint())
            if self._fav_sort_mode:
                self["hint_red"].setText(_b("Fertig"))
            else:
                self["hint_red"].setText(_b("Sortieren"))
        elif self._is_category:
            self._set_hint_menu(self._group_menu_hint())
            self["hint_red"].setText("Filter")
        else:
            self._set_hint_menu(self._group_menu_hint())
            self["hint_red"].setText("ABC-Auswahl")

    def next_page(self):
        if self._fetching:
            return
        if self.mode == MODE_EPISODES:
            if not self.ep_has_more:
                return
            self.ep_page += 1
            self._start_episode_page_fetch()
            return
        if not self._has_more:
            _log("Keine weiteren Seiten")
            return
        if self._sv_mode or self._sn_mode:
            return
        self.page += 1
        self._start_fetch()

    def prev_page(self):
        if self._fetching:
            return
        if self.mode == MODE_EPISODES:
            if self.ep_page == 0:
                return
            self.ep_page -= 1
            self._ep_next_api_offset = self.ep_page * PAGE_SIZE
            self._start_episode_page_fetch()
            return
        if self.page == 0:
            return
        if self._sv_mode or self._sn_mode:
            return
        self.page -= 1
        self._groups_next_api_offset = self._page_offsets.get(self.page, 0) if self.page else 0
        self._paged_total = 0
        self._paged_has_more = False
        self.all_items = []
        self._start_fetch()

    def _start_episode_page_fetch(self):
        """Laedt eine andere Seite der aktuell geoeffneten Gruppe nach."""
        if self._fetching:
            return
        # Aktuelle Gruppe aus groups_filtered holen
        real_idx = self.cur_group_idx - self._sv_sn_offset()
        if real_idx < 0 or real_idx >= len(self.groups_filtered):
            return
        gname, gitems = self.groups_filtered[real_idx]
        self._fetching = True
        self._fetch_target = "episodes"
        self._fetch_episodes_result = []
        self["status_label"].setText("Lade Seite %d ..." % (self.ep_page + 1))
        self._set_list([])
        self._update_page_hint()
        t = threading.Thread(target=self._fetch_episodes_thread, args=(gname, gitems))
        t.daemon = True
        t.start()
        if self._poll_timer:
            self._poll_timer.start(300, True)

    # In der Episodenansicht nur "timestamp" (kein "az" — wuerde nur aktuelle Seite sortieren)
    _SORT_CYCLE_GROUPS   = ["timestamp", "az", "za"]
    _SORT_CYCLE_EPISODES = ["timestamp"]
    _SORT_CYCLE_CATEGORY = ["timestamp", "az"]  # die Namen der Themen sagen nichts ueber die Kategorie
    _SORT_LABELS = {
        "timestamp": "Neueste zuerst",
        "az":        "A-Z",
        "za":        "Z-A",
    }

    def _update_sort_label(self):
        if self.mode == MODE_GROUPS:
            self["sort_label"].setText(_b(self._current_sort_label()))

    def _current_sort_label(self):
        return OeMediathekScreen._SORT_LABELS.get(self.sort_mode, "Neueste zuerst")

    def _sort_cycle(self):
        if self.mode != MODE_GROUPS:
            return self._SORT_CYCLE_EPISODES
        return self._SORT_CYCLE_CATEGORY if self._is_category else self._SORT_CYCLE_GROUPS

    def _next_sort_hint(self):
        """Gibt das Label des naechsten Sortier-Modus zurueck (ohne Prefix)."""
        cycle = self._sort_cycle()
        if len(cycle) <= 1:
            return ""
        idx = cycle.index(self.sort_mode) if self.sort_mode in cycle else 0
        next_mode = cycle[(idx + 1) % len(cycle)]
        return OeMediathekScreen._SORT_LABELS.get(next_mode, "Neueste zuerst")

    def cycle_sort(self):
        try:
            # Im Episode-Favoriten-Sortiermodus: Gruen = Rückgängig
            if self._ep_fav_sort_mode:
                if self._ep_fav_order_backup is not None:
                    self.cur_episodes = list(self._ep_fav_order_backup)
                    self._ep_fav_grabbed = None
                    self._list_items = self._ep_fav_list_entries()
                    self._render_list()
                    self._ep_fav_update_hints()
                    self._show_toast(_b("Reihenfolge zur\xc3\xbcckgesetzt"), added=True)
                return
            # Im Favoriten-Sortiermodus: Gruen = Rückgängig
            if self._fav_sort_mode:
                if self._fav_order_backup is not None:
                    backed = {gname: gitems for gname, gitems in self.groups_filtered}
                    self.groups_filtered = [(g, backed.get(g, [])) for g in self._fav_order_backup if g in backed]
                    self._fav_grabbed = None
                    self._list_items = self._fav_list_entries()
                    self._render_list()
                    self._fav_update_hints()
                    self._show_toast(_b("Reihenfolge zur\xc3\xbcckgesetzt"), added=True)
                return
            cycle = self._sort_cycle()
            if len(cycle) <= 1:
                return
            idx = cycle.index(self.sort_mode) if self.sort_mode in cycle else 0
            self.sort_mode = cycle[(idx + 1) % len(cycle)]
            _log("Sortierung: " + self.sort_mode)

            if self.mode == MODE_GROUPS:
                if self._sv_mode or self._sn_mode:
                    return
                elif self.sort_mode in ("az", "za"):
                    if self.alpha_letter:
                        self.groups = _build_groups(self._fetch_alpha_result, self.sort_mode)
                        self.groups_filtered = list(self.groups)
                        self._show_groups()
                    else:
                        self.page = 0
                        self._groups_next_api_offset = 0
                        self.groups = []
                        self.groups_filtered = []
                        self._set_list([])
                        self["description_text"].setText(_b(""))
                        self._start_fetch()
                else:
                    if self.alpha_letter:
                        self.groups = _build_groups(self._fetch_alpha_result, self.sort_mode)
                        self.groups_filtered = list(self.groups)
                        self._show_groups()
                    else:
                        self.page = 0
                        self._groups_next_api_offset = 0
                        self._paged_total = 0
                        self._paged_has_more = False
                        self.all_items = []
                        self.groups = []
                        self.groups_filtered = []
                        self._set_list([])
                        self["description_text"].setText(_b(""))
                        self._start_fetch()
            else:
                self.ep_page = 0
                self._set_list([])
                self["description_text"].setText(_b(""))
                self._start_episode_fetch(self.cur_group_idx - self._sv_sn_offset())
        except Exception:
            _log("cycle_sort: " + _fmt_exc())

    def on_green(self):
        if self._is_history:
            self._remove_history_entry()
        elif self._ep_fav_sort_mode or self._fav_sort_mode:
            self.cycle_sort()
        elif self.source_name == "Meine Favoriten" and self.mode == MODE_GROUPS:
            # Die Favoriten-Gruppenliste ist lokal zusammengestellt, kein per
            # API nachladbares Thema - cycle_sort() wuerde hier faelschlich
            # ein zufaelliges Thema live nachladen. Sortieren laeuft dort ueber Rot.
            pass
        elif self.source_name == "Meine Favoriten" and self._fav_show_episodes:
            # Flache Einzelfolgen-Favoriten (ebenfalls lokal): Gruen startet den
            # manuellen Sortiermodus (frueher auf Rot).
            self._ep_fav_toggle_sort_mode()
        elif self.mode == MODE_EPISODES and self.force_uhd and self.zdf_uhd_static:
            # Statische ZDF-UHD-Liste kennt keine Sortierung (get_zdf_uhd_static_episodes
            # hat keinen sort_by-Parameter) - Gruen bleibt hier ohne Wirkung.
            pass
        elif self.mode == MODE_EPISODES:
            self.cycle_ep_sort()
        else:
            self.cycle_sort()

    def on_info(self):
        if self.mode == MODE_EPISODES:
            self.on_toggle_watched()

    def on_toggle_watched(self):
        try:
            idx = self._get_list_index()
            if idx is None or idx >= len(self.cur_episodes):
                return
            item = self.cur_episodes[idx]
            url = item.get("stream_url_hd") or item.get("stream_url_sd") or b""
            if not url:
                return
            toggle_watched(url)
            is_direct_hits = self.cur_group_name.startswith(b">> Direkte Treffer")
            show_group = is_direct_hits or self.source_name == "Meine Favoriten"
            self._list_items = self._history_labels() if self._is_history else [_episode_label(i["title"], i.get("group") if show_group else None, watched=is_watched(i.get("stream_url_hd") or i.get("stream_url_sd") or b""), season=i.get("season"), episode=i.get("episode"), channel_bytes=i.get("channel") if self._fav_show_episodes else None) for i in self.cur_episodes]
            self._list_focus(idx)
            self._update_info_hint()
        except Exception:
            _log("on_toggle_watched: " + _fmt_exc())

    def toggle_episode_favorite(self):
        try:
            idx = self._get_list_index()
            if idx is None or idx >= len(self.cur_episodes):
                return
            item = self.cur_episodes[idx]
            url = item.get("stream_url_hd") or item.get("stream_url_sd") or b""
            if not url:
                return
            if is_episode_favorite(url):
                remove_episode_favorite(url)
                self._show_toast(_b("Favorit entfernt"), added=False)
                if self.source_name == "Meine Favoriten" and self._fav_show_episodes:
                    self.cur_episodes = [i for i in self.cur_episodes if (i.get("stream_url_hd") or i.get("stream_url_sd") or b"") != url]
                    self._list_items = self._ep_fav_list_entries()
                    self["status_label"].setText(_b("%d Einzelfolgen" % len(self.cur_episodes)))
                    new_idx = min(idx, len(self.cur_episodes) - 1)
                    if new_idx >= 0:
                        self._list_focus(new_idx)
                    else:
                        self._render_list()
            else:
                add_episode_favorite(item)
                self._show_toast(_b("Favorit hinzugef\xc3\xbcgt!"), added=True)
            self._update_blue_hint()
            self._render_list()
        except Exception:
            _log("toggle_episode_favorite: " + _fmt_exc())

    def on_blue(self):
        if self.mode == MODE_EPISODES:
            self.toggle_episode_favorite()
        else:
            self.toggle_favorite()

    def on_yellow(self):
        if self.source_name == "Meine Favoriten" and not self._fav_sort_mode:
            self._fav_toggle_episode_view()
        elif self._is_history:
            self._clear_history()
        else:
            self.open_search()

    def _fav_toggle_episode_view(self):
        if self._fav_sort_mode or self._ep_fav_sort_mode:
            return
        self._fav_show_episodes = not self._fav_show_episodes
        self._fav_update_hints()
        if self._fav_show_episodes:
            self._fav_allow_auto_switch = True
            self._show_episode_favorites()
        else:
            self._fav_allow_auto_switch = False
            self._reload_favorites()

    def _show_episode_favorites(self):
        items = get_episode_favorites()
        self["status_label"].setText(_b("%d Einzelfolgen" % len(items)))
        # cur_episodes/mode MUESSEN vor _set_list() gesetzt werden: _set_list()
        # rendert die Liste synchron ueber _render_list(), das den Favoriten-
        # Stern nur zeichnet wenn self.mode bereits MODE_EPISODES ist. War das
        # noch der alte Wert (Wechsel aus der Gruppen-Favoriten-Ansicht),
        # fehlte der Stern beim ersten Anzeigen komplett.
        self.cur_episodes = items
        self.mode = MODE_EPISODES
        self._ep_fav_sort_mode = False
        self._ep_fav_grabbed   = None
        self._ep_fav_order_backup = None
        self._set_list(self._ep_fav_list_entries())
        self.last_index = -1
        self._ep_fav_update_hints()
        self._update_info_hint()

    def _ep_fav_update_hints(self):
        if self._ep_fav_sort_mode:
            self["hint_red"].setText(_b("Fertig"))
            self._set_hint_menu("")
            self["hint_green"].setText(_b("R\xc3\xbcckg\xc3\xa4ngig"))
            self["hint_yellow"].setText(_b(""))
            self["hint_blue"].setText(_b("Favorit l\xc3\xb6schen"))
            if self._ep_fav_grabbed is None:
                self["hint_page"].setText(_b("OK = Greifen"))
            else:
                self["hint_page"].setText(_b("OK = Ablegen"))
        else:
            self._update_red_hint()
            self["hint_green"].setText(_b("Sortieren"))
            self["hint_yellow"].setText(_b("Folgen > Gruppen"))
            self["hint_blue"].setText(_b("Favorit l\xc3\xb6schen"))
            self["hint_info"].setText(_b("INFO / EPG\nMarkieren"))
            self["hint_page"].setText(_b(""))

    def _ep_fav_toggle_sort_mode(self):
        if not self._ep_fav_sort_mode:
            self._ep_fav_sort_mode = True
            self._ep_fav_grabbed = None
            self._ep_fav_order_backup = list(self.cur_episodes)
            self._ep_fav_update_hints()
            self._list_items = self._ep_fav_list_entries()
            self._render_list()
        else:
            self._ep_fav_sort_mode = False
            self._ep_fav_grabbed = None
            self._ep_fav_order_backup = None
            from mediathek import _save_episode_favorites, _item_to_unicode
            _save_episode_favorites([_item_to_unicode(i) for i in self.cur_episodes])
            self._show_toast(_b("Reihenfolge gespeichert"), added=True)
            self._list_items = self._ep_fav_list_entries()
            self._render_list()
            self._ep_fav_update_hints()

    def _ep_fav_list_entries(self):
        entries = []
        for i, item in enumerate(self.cur_episodes):
            label = _episode_label(item["title"], item.get("group"), watched=is_watched(item.get("stream_url_hd") or item.get("stream_url_sd") or b""), season=item.get("season"), episode=item.get("episode"), channel_bytes=item.get("channel"))
            if i == self._ep_fav_grabbed:
                label = _b("\xc2\xbb ") + label
            entries.append(label)
        return entries

    def _ep_fav_move(self, direction):
        if not self._ep_fav_sort_mode or self._ep_fav_grabbed is None:
            return
        idx = self._ep_fav_grabbed
        new_idx = idx + direction
        if new_idx < 0 or new_idx >= len(self.cur_episodes):
            return
        self.cur_episodes[idx], self.cur_episodes[new_idx] = \
            self.cur_episodes[new_idx], self.cur_episodes[idx]
        self._ep_fav_grabbed = new_idx
        self._list_items = self._ep_fav_list_entries()
        self._list_focus(new_idx)

    def _reload_favorites(self):
        self.mode = MODE_GROUPS
        self.page = 0
        self._paged_total = 0
        self._paged_has_more = False
        self.all_items = []
        self.groups = []
        self.groups_filtered = []
        self._set_list([])
        self["description_text"].setText(_b(""))
        self._start_fetch()

    def open_search(self):
        if self.source_name == "Meine Favoriten":
            return
        try:
            self.session.openWithCallback(
                self._on_history_choice,
                OeMediathekSearchHistoryScreen,
            )
        except Exception:
            _log("open_search: " + _fmt_exc())

    def _on_history_choice(self, choice):
        """Callback vom History-Screen: None=Abbruch, '__new__'=Tastatur, sonst direkt suchen."""
        if choice is None:
            return
        if choice == "__new__":
            try:
                self.session.openWithCallback(
                    self.do_search, VirtualKeyBoard,
                    title="Suchen:", text="",
                )
            except Exception:
                _log("open_search VirtualKeyBoard: " + _fmt_exc())
        else:
            self.do_search(choice)

    def do_search(self, term):
        try:
            if term is not None:
                # Sicherstellen dass term ein str ist (kein unicode in Python 2)
                if isinstance(term, bytes):
                    term = term.decode("utf-8", "replace")
                try:
                    if isinstance(term, unicode):
                        term = term.encode("utf-8")
                except NameError:
                    pass  # Python 3: unicode == str, kein encode noetig
                term = term.strip()
                if not term:
                    self.current_search = None
                else:
                    self.current_search = term
                    save_search_history(term)

                self.page = 0
                self._paged_total = 0
                self._paged_has_more = False
                self._groups_next_api_offset = 0
                self.all_items = []
                self.groups = []
                self.groups_filtered = []
                self._set_list([])
                self["description_text"].setText(_b(""))
                self._start_fetch()
        except Exception:
            _log("do_search: " + _fmt_exc())


# --------------------------------------------------------------------------
# Dateibrowser für Ordnerauswahl
# --------------------------------------------------------------------------

class OeMediathekDirBrowser(_LcdIconSummaryMixin, _CustomListMixin, Screen):

    _CL_ROWS = _DB_LIST_ROWS

    @staticmethod
    def _make_skin():
        if IS_FHD:
            lx, ly0, lw, rh, rf = 40, 150, 1320, 58, 34
        else:
            lx, ly0, lw, rh, rf = 27, 100, 880, 38, 22
        list_xml = ""
        for i in range(_DB_LIST_ROWS):
            y = ly0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw, lbx=lx + 12, lbw=lw - 12, rh=rh, rf=rf)

        if IS_FHD:
            return (
                '<screen name="OeMediathekDirBrowser" position="260,140" size="1400,800" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1400,800" backgroundColor="#33000000" zPosition="-6"/>'
                '<widget name="title_label" position="40,20" size="1320,60" font="Regular;38" halign="center" foregroundColor="#FFFFFF" transparent="1"/>'
                '<widget name="path_label" position="40,90" size="1320,50" font="Regular;32" foregroundColor="#AAAAAA" transparent="1"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1370,150" size="6,522" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1370,150" size="6,58" backgroundColor="#00253850" zPosition="2"/>'
                '<widget name="hint_label" position="40,730" size="1320,50" font="Regular;32" halign="center" foregroundColor="#AAAAAA" transparent="1"/>'
                '</screen>'
            )
        else:
            return (
                '<screen name="OeMediathekDirBrowser" position="173,93" size="933,534" flags="wfNoBorder">'
                '<eLabel position="0,0" size="933,534" backgroundColor="#33000000" zPosition="-6"/>'
                '<widget name="title_label" position="27,13" size="880,40" font="Regular;25" halign="center" foregroundColor="#FFFFFF" transparent="1"/>'
                '<widget name="path_label" position="27,60" size="880,33" font="Regular;21" foregroundColor="#AAAAAA" transparent="1"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="915,100" size="4,342" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="915,100" size="4,38" backgroundColor="#00253850" zPosition="2"/>'
                '<widget name="hint_label" position="27,487" size="880,33" font="Regular;21" halign="center" foregroundColor="#AAAAAA" transparent="1"/>'
                '</screen>'
            )

    def __init__(self, session, start_dir=None):
        self.skin = scale_skin(self._make_skin())
        Screen.__init__(self, session)
        self._sb_x  = 1370 if IS_FHD else 915
        self._sb_y0 = 150 if IS_FHD else 100
        self._sb_rh = 58 if IS_FHD else 38
        self._cl_init()
        self._cur = start_dir or "/"

        self["title_label"] = Label(_b("Ordner auswählen"))
        self["path_label"]  = Label(_b(self._cur))
        self["hint_label"]  = Label(_b("OK = Öffnen/Wählen   |   Gelb = Neuer Ordner   |   EXIT = Abbrechen"))

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions", "ColorActions", "ListboxActions"],
            {
                "ok":           self._on_ok,
                "cancel":       self._on_cancel,
                "yellow":       self._new_folder,
                "up":           self._on_up,
                "down":         self._on_down,
                "upRepeated":   self._on_up,
                "downRepeated": self._on_down,
                "left":         self._on_page_up,
                "right":        self._on_page_down,
                "pageUp":       self._on_page_up,
                "pageDown":     self._on_page_down,
            },
            -1,
        )

        self._entries = []
        self._fill(self._cur)
        self.onClose.append(self._on_close_cb)
        self._result = None

    @staticmethod
    def _normalize_path(path):
        """Pfad immer als UTF-8 Byte-String zurückgeben (Python 2 kompatibel)."""
        try:
            if isinstance(path, unicode):
                return path.encode("utf-8")
        except NameError:
            pass  # Python 3: unicode == str, kein encode noetig
        return path

    def _fill(self, path):
        path = self._normalize_path(path)
        self._cur = path  # _cur immer synchron halten
        entries = []
        # ".." falls nicht Wurzel
        if path not in (b"/", "/"):
            entries.append(("[..] Übergeordneter Ordner", None))
        # "Hier speichern" direkt oben — nicht erst nach Scrollen durch Dateien
        entries.append(("»  Hier speichern", path))
        try:
            names = sorted(os.listdir(path))
            for name in names:
                try:
                    if isinstance(name, unicode):
                        name = name.encode("utf-8")
                except NameError:
                    pass  # Python 3: unicode == str, kein encode noetig
                full = os.path.join(path, name)
                if os.path.isdir(full):
                    if isinstance(name, bytes):
                        label = "[" + name.decode("utf-8", "replace") + "]"
                    else:
                        label = "[" + name + "]"
                    entries.append((label, full))
        except Exception:
            _log("DirBrowser _fill Fehler: " + _fmt_exc())

        self._entries = entries
        self._set_list([_b(e[0]) for e in entries])
        self["path_label"].setText(_b(path))

    def _on_up(self):
        self._list_step(-1)

    def _on_down(self):
        self._list_step(1)

    def _on_page_up(self):
        self._list_page(-1)

    def _on_page_down(self):
        self._list_page(1)

    def _on_ok(self):
        idx = self._get_list_index()
        if idx is None or idx >= len(self._entries):
            return
        label, full = self._entries[idx]
        if full is None:
            # ".." — eine Ebene hoch
            cur = self._cur if isinstance(self._cur, str) else self._cur.decode("utf-8", "replace")
            parent = os.path.dirname(cur.rstrip("/")) or "/"
            self._fill(parent)
        elif full == self._cur:
            # "Hier speichern"
            self._result = self._cur
            self.close()
        else:
            self._cur = full
            self._fill(full)

    def _new_folder(self):
        try:
            self.session.openWithCallback(self._create_folder, VirtualKeyBoard,
                title="Neuer Ordnername:", text="")
        except Exception:
            _log("DirBrowser _new_folder: " + _fmt_exc())

    def _create_folder(self, name):
        if not name:
            return
        name = name.strip()
        if not name:
            return
        try:
            new_path = os.path.join(self._cur, self._normalize_path(name))
            os.makedirs(new_path)
            self._fill(self._cur)
        except Exception as e:
            _log("DirBrowser _create_folder: " + str(e))

    def _on_cancel(self):
        self._result = None
        self.close()

    def _on_close_cb(self):
        pass

    def doClose(self):
        try:
            Screen.doClose(self)
        except TypeError:
            pass


# --------------------------------------------------------------------------
# ZDF UHD – Sendungsauswahl-Screen
# --------------------------------------------------------------------------

class OeMediathekZdfUhdScreen(_LcdIconSummaryMixin, _CustomListMixin, Screen):

    _CL_ROWS = _LIST_ROWS

    @staticmethod
    def _make_skin():
        if IS_FHD:
            lx, ly0, lw, rh, rf = 40, 150, 1820, 58, 34
            label_off = 80
            dw, dh, dx_off, dy_off = 28, 24, 12, 17
        else:
            lx, ly0, lw, rh, rf = 36, 97, 1194, 38, 22
            label_off = 54
            dw, dh, dx_off, dy_off = 18, 16, 8, 11
        list_xml = ""
        for i in range(_LIST_ROWS):
            y = ly0 + i * rh
            list_xml += (
                '<widget name="list_sel_{i}" position="{x},{y}" size="{w},{rh}" '
                'backgroundColor="#00253850" zPosition="1" transparent="0"/>'
                '<widget name="list_dot_{i}" position="{dx},{dy}" size="{dw},{dh}" '
                'alphatest="blend" scale="1" zPosition="3" transparent="1"/>'
                '<widget name="list_label_{i}" position="{lbx},{y}" size="{lbw},{rh}" '
                'zPosition="2" font="Regular;{rf}" halign="left" valign="center" '
                'foregroundColor="#CCCCCC" backgroundColor="#33000000" transparent="1" noWrap="1"/>'
            ).format(i=i, x=lx, y=y, w=lw,
                     dx=lx + dx_off, dy=y + dy_off, dw=dw, dh=dh,
                     lbx=lx + label_off, lbw=lw - label_off, rh=rh, rf=rf)

        if IS_FHD:
            return (
                '<screen name="OeMediathekZdfUhdScreen" position="0,0" size="1920,1080" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1920,1080" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,30" size="1860,80" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="50,30" size="850,80" font="Regular;42" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="status_label" position="910,30" size="920,80" font="Regular;28" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,140" size="1860,790" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1866,150" size="6,754" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1866,150" size="6,58" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="30,960" size="1860,100" backgroundColor="#1A000000" zPosition="-5"/>'
                '<eLabel position="50,980" size="8,60" backgroundColor="#1AEE0000" zPosition="2"/>'
                '<widget name="hint_red" position="68,960" size="330,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="417,980" size="8,60" backgroundColor="#1A00AA00" zPosition="2"/>'
                '<widget name="hint_green" position="435,960" size="260,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="810,980" size="8,60" backgroundColor="#1A0000AA" zPosition="2"/>'
                '<widget name="hint_blue" position="828,960" size="230,100" font="Regular;32" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_menu" position="1100,960" size="560,100" font="Regular;28" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_page" position="1698,960" size="172,100" font="Regular;32" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )
        else:
            return (
                '<screen name="OeMediathekZdfUhdScreen" position="0,0" size="1280,720" flags="wfNoBorder">'
                '<eLabel position="0,0" size="1280,720" backgroundColor="#66000000" zPosition="-6"/>'
                '<eLabel position="30,20" size="1220,53" backgroundColor="#33000000" zPosition="-5"/>'
                '<widget name="title_label" position="43,20" size="560,53" font="Regular;28" halign="left" valign="center" foregroundColor="#E0E0E0" backgroundColor="#33000000" transparent="1"/>'
                '<widget name="status_label" position="610,20" size="610,53" font="Regular;18" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#33000000" transparent="1"/>'
                '<eLabel position="30,90" size="1220,525" backgroundColor="#33000000" zPosition="-5"/>'
                + list_xml +
                '<widget name="scrollbar_track" position="1234,97" size="4,494" backgroundColor="#1AFFFFFF" zPosition="1"/>'
                '<widget name="scrollbar_thumb" position="1234,97" size="4,38" backgroundColor="#00253850" zPosition="2"/>'
                '<eLabel position="30,634" size="1220,60" backgroundColor="#1A000000" zPosition="-5"/>'
                '<eLabel position="33,649" size="5,30" backgroundColor="#1AEE0000" zPosition="2"/>'
                '<widget name="hint_red" position="42,634" size="220,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="270,649" size="5,30" backgroundColor="#1A00AA00" zPosition="2"/>'
                '<widget name="hint_green" position="279,634" size="175,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<eLabel position="462,649" size="5,30" backgroundColor="#1A0000AA" zPosition="2"/>'
                '<widget name="hint_blue" position="471,634" size="155,60" font="Regular;21" halign="left" valign="center" foregroundColor="#CCCCCC" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_menu" position="660,634" size="450,60" font="Regular;18" halign="left" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '<widget name="hint_page" position="1132,634" size="118,60" font="Regular;21" halign="right" valign="center" foregroundColor="#888888" backgroundColor="#1A000000" transparent="1"/>'
                '</screen>'
            )

    def __init__(self, session):
        self.skin = scale_skin(self._make_skin())
        Screen.__init__(self, session)
        self._sb_x  = 1866 if IS_FHD else 1234
        self._sb_y0 = 150 if IS_FHD else 97
        self._sb_rh = 58 if IS_FHD else 38
        self._cl_init()
        self.session = session
        self._shows  = []

        self._updating          = False
        self._sort_az           = False
        self._shows_orig        = []
        self._dot_pix           = None
        self._pre_refresh_count = None
        self._refresh_note      = None

        for i in range(_LIST_ROWS):
            try:
                self["list_dot_%d" % i] = _Pixmap() if _Pixmap else Label(_b(""))
            except Exception:
                self["list_dot_%d" % i] = Label(_b(""))
            self["list_dot_%d" % i].hide()

        self["title_label"]  = Label(_b("ZDF UHD"))
        self["status_label"] = Label(_b("Lade..."))
        self["hint_red"]     = Label(_b("Aktualisieren"))
        self["hint_green"]   = Label(_b("Datum > A-Z"))
        self["hint_blue"]    = Label(_b("Favorit"))
        self["hint_menu"]    = Label(_b("MENU = TMDb-Infos" if _tmdb_opener() else ""))
        self["hint_page"]    = Label(_b(""))

        self.onShow.append(self.__on_show)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "ListboxActions"],
            {
                "ok":           self.key_ok,
                "cancel":       self.key_cancel,
                "red":          self.key_refresh,
                "green":        self.key_sort_az,
                "blue":         self.key_blue,
                "up":           self.key_up,
                "down":         self.key_down,
                "upRepeated":   self.key_up,
                "downRepeated": self.key_down,
                "left":         self.key_page_up,
                "right":        self.key_page_down,
                "pageUp":       self.key_page_up,
                "pageDown":     self.key_page_down,
            },
            -1,
        )
        self["actions_menu"] = ActionMap(["MenuActions"], {"menu": self.key_menu}, -1)

        t = threading.Thread(target=self._fetch)
        t.daemon = True
        t.start()

    def _fetch(self):
        try:
            shows = get_zdf_uhd_shows()
        except Exception as e:
            from twisted.internet import reactor
            reactor.callFromThread(self._on_shows, [], str(e))
            return
        try:
            # GraphQL-Einträge ohne verifizierten HDR-Stream herausfiltern
            no_hdr = set(get_zdf_uhd_no_hdr_topics())
            shows = [s for s in shows if s.get("title", "") not in no_hdr]
            # Statische Topics ergänzen (nur die, die nicht schon in GraphQL-Liste sind)
            dyn_titles = set(s.get("title", "") for s in shows)
            for topic in get_zdf_uhd_static_topics():
                if topic not in dyn_titles:
                    shows.append({"title": topic, "static": True})
            shows = sort_zdf_uhd_shows_by_date(shows)
        except Exception:
            pass
        from twisted.internet import reactor
        reactor.callFromThread(self._on_shows, shows, None)

    def _show_label(self, show):
        """Sendungsname, ergaenzt um die Qualitaet (z.B. "PUSH  [4K HDR]") wenn
        die Sendung schon in der statischen Liste steht - rein lokal, kein
        Netzwerkzugriff (siehe get_zdf_uhd_topic_quality). Neue Sendungen, die
        noch nicht bestaetigt sind (nur GraphQL, siehe self._shows), bekommen
        kein Tag, bis "Aktualisieren" sie in die statische Liste aufnimmt."""
        title = show.get("title", "")
        quality = get_zdf_uhd_topic_quality(title)
        if quality:
            return _b(title + "  [" + quality + "]")
        return _b(title)

    def _on_shows(self, shows, err):
        self._shows      = shows
        self._shows_orig = list(shows)
        self._sort_az    = False
        self["hint_green"].setText(_b("Datum > A-Z"))
        if err:
            self["status_label"].setText(_b("Fehler beim Laden"))
            _log("ZDF UHD Ladefehler: " + str(err))
        else:
            n = len(shows)
            ep_count = get_zdf_uhd_static_count()
            show_txt = "%d Sendung%s" % (n, "en" if n != 1 else "")
            if ep_count > 0:
                ep_txt = "%d %s" % (ep_count, "Eintrag" if ep_count == 1 else "Eintr\xc3\xa4ge")
                status_txt = "%s  \xc2\xb7  %s" % (show_txt, ep_txt)
            else:
                status_txt = show_txt
            if self._refresh_note:
                status_txt = "%s %s" % (status_txt, self._refresh_note)
            self["status_label"].setText(_b(status_txt))
            self._set_list([self._show_label(s) for s in shows])
            self._update_hint_page()
        self._update_dots()

    def _update_hint_page(self):
        total = len(self._list_items)
        if total > _LIST_ROWS:
            self["hint_page"].setText(_b("%d/%d" % (self._list_sel + 1, total)))
        else:
            self["hint_page"].setText(_b(""))
        self._update_hint_blue()

    def _update_hint_blue(self):
        idx = self._get_list_index()
        if idx is None or not self._shows or idx >= len(self._shows):
            self["hint_blue"].setText(_b("Favorit"))
            return
        title = self._shows[idx].get("title", "")
        if is_favorite(_fav_group_key(_b(title), b"ZDF UHD")):
            self["hint_blue"].setText(_b("Favorit l\xc3\xb6schen"))
        else:
            self["hint_blue"].setText(_b("Favorit"))

    def __on_show(self):
        if self._dot_pix is None and _Pixmap and _LoadPixmap:
            try:
                import os as _os
                _path = _os.path.join(_os.path.dirname(__file__), "bookmark.png")
                self._dot_pix = _LoadPixmap(_path)
                if self._dot_pix:
                    for i in range(_LIST_ROWS):
                        try:
                            self["list_dot_%d" % i].instance.setPixmap(self._dot_pix)
                        except Exception:
                            pass
            except Exception as e:
                _log("ZDF UHD bookmark.png load failed: " + str(e))
        self._update_dots()

    def _update_dots(self):
        scroll = self._list_scroll
        total  = len(self._list_items)
        for i in range(_LIST_ROWS):
            abs_idx = scroll + i
            if abs_idx >= total or not self._shows or abs_idx >= len(self._shows):
                self["list_dot_%d" % i].hide()
                continue
            title = self._shows[abs_idx].get("title", "")
            if is_favorite(_fav_group_key(_b(title), b"ZDF UHD")):
                if self._dot_pix:
                    try:
                        self["list_dot_%d" % i].instance.setPixmap(self._dot_pix)
                    except Exception:
                        pass
                self["list_dot_%d" % i].show()
            else:
                self["list_dot_%d" % i].hide()
        self._update_hint_blue()

    def key_up(self):
        self._list_step(-1)
        self._update_hint_page()
        self._update_dots()

    def key_down(self):
        self._list_step(1)
        self._update_hint_page()
        self._update_dots()

    def key_page_up(self):
        self._list_page(-1)
        self._update_hint_page()
        self._update_dots()

    def key_page_down(self):
        self._list_page(1)
        self._update_hint_page()
        self._update_dots()

    def key_ok(self):
        idx = self._get_list_index()
        if idx is None or idx >= len(self._shows):
            return
        show  = self._shows[idx]
        title = show.get("title", "")
        # Statische Liste bevorzugen (verifizierte UHD-Folgen); MVW nur wenn keine statischen Einträge
        _, _, static_count = get_zdf_uhd_static_episodes(title)
        is_static = static_count > 0 or show.get("static")
        if is_static:
            def _loader(offset=0, size=100, search_term=None, min_duration=0, sort_by="timestamp", _t=title):
                return get_zdf_uhd_static_episodes(_t, search_term)
        else:
            def _loader(offset=0, size=100, search_term=None, min_duration=0, sort_by="timestamp", _t=title):
                return get_zdf_uhd_topic_episodes(_t, offset, size, search_term, min_duration, sort_by)
        self.session.open(OeMediathekScreen, b"ZDF UHD", _loader, force_uhd=True, zdf_uhd_static=bool(is_static))

    def key_refresh(self):
        if self._updating:
            return
        self._updating = True
        self._pre_refresh_count = get_zdf_uhd_static_count()
        self._refresh_note = None
        self["actions"].setEnabled(False)
        self["hint_red"].setText(_b("Aktualisiere..."))
        self["status_label"].setText(_b("Aktualisiere UHD-Liste..."))
        t = threading.Thread(target=self._do_refresh)
        t.daemon = True
        t.start()

    def _do_refresh(self):
        count, err = refresh_uhd_static()
        from twisted.internet import reactor
        reactor.callFromThread(self._on_refresh_done, count, err)

    def _on_refresh_done(self, count, err):
        self._updating = False
        try:
            self["actions"].setEnabled(True)
            self["hint_red"].setText(_b("Aktualisieren"))
            if err:
                self._refresh_note = None
                self["status_label"].setText(_b("Fehler: " + str(err)[:40]))
            else:
                if self._pre_refresh_count is not None:
                    delta = count - self._pre_refresh_count
                    if delta > 0:
                        self._refresh_note = "(+%d)" % delta
                    elif delta < 0:
                        self._refresh_note = "(%d)" % delta
                    else:
                        self._refresh_note = "(aktuell)"
                self["status_label"].setText(_b("%d Eintr\xc3\xa4ge aktualisiert" % count))
                t = threading.Thread(target=self._fetch)
                t.daemon = True
                t.start()
        except Exception:
            pass

    def key_sort_az(self):
        if not self._shows_orig:
            return
        self._sort_az = not self._sort_az
        if self._sort_az:
            self._shows = sorted(self._shows_orig, key=lambda s: s.get("title", "").lower())
            self["hint_green"].setText(_b("A-Z > Datum"))
        else:
            self._shows = list(self._shows_orig)
            self["hint_green"].setText(_b("Datum > A-Z"))
        self._set_list([self._show_label(s) for s in self._shows])
        self._update_hint_page()
        self._update_dots()

    def key_blue(self):
        idx = self._get_list_index()
        if idx is None or not self._shows or idx >= len(self._shows):
            return
        title = self._shows[idx].get("title", "")
        fav_key = _fav_group_key(_b(title), b"ZDF UHD")
        if is_favorite(fav_key):
            remove_favorite(fav_key)
        else:
            add_favorite(fav_key, b"ZDF UHD")
        self._update_dots()

    def key_menu(self):
        idx = self._get_list_index()
        opener = _tmdb_opener()
        if self._updating or not opener or idx is None or idx >= len(self._shows):
            return
        try:
            opener(self.session, _tmdb_query(self._shows[idx].get("title", "")))
        except Exception:
            _log("ZDF UHD key_menu: " + _fmt_exc())
            self["status_label"].setText(_b("TMDb-Suche nicht m\xc3\xb6glich"))

    def key_cancel(self):
        self.close()


# --------------------------------------------------------------------------
# Settings-Screen
# --------------------------------------------------------------------------

class OeMediathekSettingsScreen(_LcdIconSummaryMixin, Screen):

    # Einträge: (label_text, action_id, status_fn_or_None, description_text)
    # action_id: 0=Browse, 1=ToggleConvert, 2=ResetOrder, 3=ToggleWrapLR
    _ENTRIES = [
        ("Download-Ordner",               0, None,
         "Speicherort f\xc3\xbcr heruntergeladene Sendungen auf der Box ausw\xc3\xa4hlen."),
        ("Unterordner pro Sendung:",       11, get_download_subfolder,
         "Einzel-Downloads in einem Unterordner mit dem Sendungsnamen speichern (Sammel-Downloads immer)."),
        ("Download-Qualit\xc3\xa4t:",      6, get_download_quality_label,
         "Feste Aufl\xc3\xb6sung f\xc3\xbcr Downloads, mit Fallback falls nicht verf\xc3\xbcgbar."),
        ("Gleichzeitige Downloads:",       20, get_parallel_downloads_label,
         "Anzahl der Downloads, die zur gleichen Zeit laufen. Weitere warten in der Warteschlange."),
        ("MP4 -> TS Konvertierung:",       1, get_auto_convert,
         "Heruntergeladene MP4-Dateien nach dem Download automatisch in TS umwandeln."),
        ("Untertitel bei Downloads:",       13, get_subtitle_mode_label,
         "Eingebettet (nur MP4) oder als separate .srt-Datei speichern, falls die Mediathek Untertitel mitliefert."),
        ("Zusatzinfos bei Downloads:",     9, get_download_extra_info_label,
         ".meta f\xc3\xbcllt die Enigma2-Filmliste, .txt lesen auch andere Mediaplayer."),
        ("Bild bei Downloads:",            17, lambda: get_option("download_picture"),
         "Bild der Sendung als .jpg neben dem Video speichern."),
        ("Abspielqualit\xc3\xa4t:",        7, get_stream_quality_label,
         "Aufl\xc3\xb6sung beim Starten eines Videos, oder ob vorher jedes Mal gefragt wird."),
        ("Abspielposition merken:",        18, lambda: get_option("resume"),
         "Beim n\xc3\xa4chsten Start einer Sendung dort weitermachen, wo sie beendet wurde."),
        ("exteplayer3 f\xc3\xbcr VOD-Streams:", 8, get_force_exteplayer,
         "Mediathek-Episoden \xc3\xbcber exteplayer3 statt den internen Player abspielen."),
        ("ServiceApp f\xc3\xbcr Live-Streams konfigurieren:", 4, get_serviceapp_autoconfigure,
         "ServiceApp automatisch f\xc3\xbcr synchrone Live-Stream-Wiedergabe einrichten."),
        ("Filter f\xc3\xbcr Fassungen, Trailer, Sprache:", 19, is_filter_active,
         "H\xc3\xb6rfassungen, Geb\xc3\xa4rdensprache, Trailer, Sprache. In den Listen auch mit MENU, gilt nicht f\xc3\xbcr Favoriten und ZDF UHD."),
        ("Live TV im Hintergrund:",        10, get_live_tv_background,
         "Bei AUS wird der laufende Sender beim \xc3\x96ffnen angehalten und beim Verlassen wiederhergestellt."),
        ("Seite wechseln mit Links/Rechts:", 3, get_tile_wrap_lr,
         "Mit Links/Rechts im Hauptmen\xc3\xbc zwischen den Seiten bl\xc3\xa4ttern."),
        ("Icon auf Frontdisplay:",         12, get_lcd_icon_mode_label,
         "Aus, Immer (auch bei Wiedergabe) oder Nur im Plugin-Men\xc3\xbc (nicht bei Wiedergabe)."),
        ("MiniTV in den Listen:",          15, lambda: get_option("mini_tv"),
         "Laufender Sender klein neben den Listen. Braucht 'Live TV im Hintergrund'."),
        ("Bilder in den Listen:",          16, lambda: get_option("list_pictures"),
         "Bild der ausgew\xc3\xa4hlten Sendung neben der Liste anzeigen."),
        ("Bild f\xc3\xbcr LCD4linux:",   14, get_cover_enabled,
         "Bild der ausgew\xc3\xa4hlten oder laufenden Sendung als /tmp/cover/bild.jpg speichern, bei Live-Streams das Senderlogo."),
        ("Reihenfolge zur\xc3\xbccksetzen", 2, None,
         "Sortierreihenfolge der Kacheln im Hauptmen\xc3\xbc auf Standard zur\xc3\xbccksetzen."),
        ("Debug-Logging:",                5, get_debug_logging,
         "Ausf\xc3\xbchrliches Log unter /tmp/OeMediathek/oemediathek.log f\xc3\xbcr die Fehlersuche schreiben."),
    ]

    # Einfache An/Aus-Einstellungen: action_id -> Name fuer toggle_option()
    _OPTIONS = {15: "mini_tv", 16: "list_pictures", 17: "download_picture", 18: "resume"}

    # Layout-Konstanten je Auflösung: (x, y_first_row, row_h, font_title, font_row, font_hint, w, h, status_w)
    if IS_FHD:
        _L = (40, 90, 39, 42, 30, 26, 840, 516, 140)
    else:
        _L = (27,  60, 26, 28, 20, 17, 560, 344,  93)

    @classmethod
    def _make_skin(cls):
        x, y0, rh, ft, fr, fh, w, h, sw = cls._L
        iw = w - 2 * x        # innere Breite
        lw = iw - sw - 10     # Label-Breite (links)
        n  = len(cls._ENTRIES)
        list_h = n * rh
        desc_h = 2 * (fh + 6)  # zweizeilig, fuer laengere Beschreibungen
        y_line1 = y0 - 5
        y_line2 = y0 + list_h + 5
        y_desc  = y_line2 + 10
        y_hint  = y_desc + desc_h + 8
        total_h = y_hint + fh + 15

        rows = ""
        for i in range(n):
            ry = y0 + i * rh
            rows += """
            <widget name="sel_{i}"   position="{x},{ry}"  size="{iw},{rh}" backgroundColor="#00253850" zPosition="1" transparent="0" />
            <widget name="lbl_{i}"   position="{x},{ry}"  size="{lw},{rh}" font="Regular;{fr}" valign="center" foregroundColor="#FFFFFF" backgroundColor="#33000000" transparent="1" zPosition="2" noWrap="1" />
            <widget name="stat_{i}"  position="{sx},{ry}" size="{sw},{rh}" font="Regular;{fr}" valign="center" halign="right" foregroundColor="#FFDD00" backgroundColor="#33000000" transparent="1" zPosition="2" />
            """.format(i=i, x=x, ry=ry, iw=iw, rh=rh, lw=lw, sx=x+lw+10, sw=sw, fr=fr)

        return """
        <screen name="OeMediathekSettingsScreen" position="{px},{py}" size="{w},{total_h}" flags="wfNoBorder">
            <eLabel position="0,0" size="{w},{total_h}" backgroundColor="#33000000" zPosition="-6" />
            <widget name="title_label" position="{x},10" size="{iw},{ft_h}" font="Regular;{ft}" halign="center" foregroundColor="#FFFFFF" transparent="1" />
            <eLabel position="{x},{y_line1}" size="{iw},2" backgroundColor="#44FFFFFF" zPosition="-4" />
            {rows}
            <eLabel position="{x},{y_line2}" size="{iw},2" backgroundColor="#44FFFFFF" zPosition="-4" />
            <widget name="desc_label" position="{x},{y_desc}" size="{iw},{desc_h}" font="Regular;{fh_size}" halign="center" valign="top" foregroundColor="#BBBBBB" backgroundColor="#1A000000" transparent="1" />
            <widget name="hint_label" position="{x},{y_hint}" size="{iw},{fh}" font="Regular;{fh_size}" halign="center" valign="center" foregroundColor="#AAAAAA" backgroundColor="#1A000000" transparent="1" />
        </screen>""".format(
            px=(1920 - w) // 2 if IS_FHD else (1280 - w) // 2,
            py=(1080 - total_h) // 2 if IS_FHD else (720 - total_h) // 2,
            w=w, total_h=total_h, x=x, iw=iw,
            ft=ft, ft_h=ft + 10,
            y_line1=y_line1, y_line2=y_line2, y_desc=y_desc, desc_h=desc_h,
            rows=rows,
            y_hint=y_hint, fh=fh + 4, fh_size=fh,
        )

    def __init__(self, session):
        self.skin = scale_skin(self._make_skin())
        Screen.__init__(self, session)
        self._sel = 0

        self["title_label"] = Label(_b("Einstellungen"))
        self["desc_label"]  = Label(_b(""))
        self["hint_label"]  = Label(_b("OK = Ausw\xc3\xa4hlen   |   EXIT = Schlie\xc3\x9fen"))

        for i, (label, _, _fn, _desc) in enumerate(self._ENTRIES):
            self["lbl_%d"  % i] = Label(_b(label))
            self["stat_%d" % i] = Label(_b(""))
            self["sel_%d"  % i] = Label(_b(""))
            self["sel_%d"  % i].hide()

        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions"],
            {
                "ok":          self._on_ok,
                "cancel":      self.close,
                "up":          self._move_up,
                "upRepeated":  self._move_up,
                "down":        self._move_down,
                "downRepeated": self._move_down,
            },
            -1,
        )
        self.onShow.append(self._refresh)

    def _refresh(self):
        for i, (_label, _aid, fn, _desc) in enumerate(self._ENTRIES):
            if fn is not None:
                val = fn()
                if isinstance(val, str):
                    self["stat_%d" % i].setText(_b(val))
                else:
                    self["stat_%d" % i].setText(_b("[EIN]" if val else "[AUS]"))
            else:
                self["stat_%d" % i].setText(_b(""))
        self._update_highlight()

    def _update_highlight(self):
        self["desc_label"].setText(_b(self._ENTRIES[self._sel][3]))
        for i in range(len(self._ENTRIES)):
            try:
                if i == self._sel:
                    self["sel_%d" % i].show()
                else:
                    self["sel_%d" % i].hide()
            except Exception:
                pass

    def _move_up(self):
        self._sel = (self._sel - 1) % len(self._ENTRIES)
        self._update_highlight()

    def _move_down(self):
        self._sel = (self._sel + 1) % len(self._ENTRIES)
        self._update_highlight()

    def _on_ok(self):
        _, action_id, _, _ = self._ENTRIES[self._sel]
        if action_id == 0:
            self._browse()
        elif action_id == 1:
            self._toggle_convert()
        elif action_id == 6:
            self._select_download_quality()
        elif action_id == 7:
            self._select_stream_quality()
        elif action_id == 9:
            self._select_download_extra_info()
        elif action_id == 3:
            self._toggle_tile_wrap_lr()
        elif action_id == 4:
            self._toggle_serviceapp_autoconfigure()
        elif action_id == 5:
            self._toggle_debug_logging()
        elif action_id == 8:
            self._toggle_force_exteplayer()
        elif action_id == 10:
            self._toggle_live_tv_background()
        elif action_id == 11:
            self._toggle_download_subfolder()
        elif action_id == 12:
            self._select_lcd_icon_mode()
        elif action_id == 13:
            self._select_subtitle_mode()
        elif action_id == 14:
            set_cover_enabled(not get_cover_enabled())
            self._refresh()
        elif action_id == 19:
            _open_filter(self.session, self._refresh)
        elif action_id == 20:
            self._select_parallel_downloads()
        elif action_id in self._OPTIONS:
            toggle_option(self._OPTIONS[action_id])
            self._refresh()
        elif action_id == 2:
            self._reset_order()

    def _browse(self):
        try:
            cur = get_save_dir()
            start = cur if isinstance(cur, bytes) else cur.encode("utf-8")
            while start and start != b"/" and not os.path.isdir(start):
                start = os.path.dirname(start)
            if not start or not os.path.isdir(start):
                start = b"/media"
            self._browser = self.session.open(OeMediathekDirBrowser, start)
            self._browser.onClose.append(self._dir_browser_closed)
        except Exception:
            _log("Settings _browse: " + _fmt_exc())

    def _dir_browser_closed(self):
        try:
            result = self._browser._result
            if result:
                if isinstance(result, bytes):
                    result = result.decode("utf-8", "replace")
                set_save_dir(result)
        except Exception:
            _log("Settings _dir_browser_closed: " + _fmt_exc())

    def _toggle_convert(self):
        set_auto_convert(not get_auto_convert())
        self._refresh()

    def _select_parallel_downloads(self):
        choices = [
            (_b("1 (nacheinander)"), 1),
            (_b("2"), 2),
            (_b("3"), 3),
        ]
        self.session.openWithCallback(
            self._parallel_downloads_chosen,
            OeMediathekPickerScreen,
            title="Gleichzeitige Downloads:",
            choices=choices,
        )

    def _parallel_downloads_chosen(self, value):
        if value is not None:
            set_parallel_downloads(value)
            if _download_queue:
                _queue_next()
        self._refresh()

    def _select_download_quality(self):
        choices = [
            (_b("H\xc3\xb6chste Qualit\xc3\xa4t (1080p)"), "hd"),
            (_b("720p"), "720p"),
        ]
        self.session.openWithCallback(
            self._download_quality_chosen,
            OeMediathekPickerScreen,
            title="Download-Qualit\xc3\xa4t:",
            choices=choices,
        )

    def _download_quality_chosen(self, value):
        if value is not None:
            set_download_quality(value)
            self._refresh()

    def _select_stream_quality(self):
        choices = [
            (_b("Immer fragen"), "ask"),
            (_b("H\xc3\xb6chste Qualit\xc3\xa4t (1080p)"), "hd"),
            (_b("720p"), "720p"),
        ]
        self.session.openWithCallback(
            self._stream_quality_chosen,
            OeMediathekPickerScreen,
            title="Abspielqualit\xc3\xa4t:",
            choices=choices,
        )

    def _stream_quality_chosen(self, value):
        if value is not None:
            set_stream_quality(value)
            self._refresh()

    def _select_download_extra_info(self):
        choices = [
            (_b(".meta + .txt"), "both"),
            (_b("nur .meta"), "meta"),
            (_b("nur .txt"), "txt"),
        ]
        self.session.openWithCallback(
            self._download_extra_info_chosen,
            OeMediathekPickerScreen,
            title="Zusatzinfos bei Downloads:",
            choices=choices,
        )

    def _download_extra_info_chosen(self, value):
        if value is not None:
            set_download_extra_info(value)
            self._refresh()

    def _toggle_tile_wrap_lr(self):
        set_tile_wrap_lr(not get_tile_wrap_lr())
        self._refresh()

    def _toggle_serviceapp_autoconfigure(self):
        set_serviceapp_autoconfigure(not get_serviceapp_autoconfigure())
        self._refresh()

    def _toggle_debug_logging(self):
        set_debug_logging(not get_debug_logging())
        self._refresh()

    def _toggle_force_exteplayer(self):
        set_force_exteplayer(not get_force_exteplayer())
        self._refresh()

    def _toggle_live_tv_background(self):
        set_live_tv_background(not get_live_tv_background())
        self._refresh()

    def _toggle_download_subfolder(self):
        set_download_subfolder(not get_download_subfolder())
        self._refresh()

    def _select_lcd_icon_mode(self):
        choices = [
            (_b("Aus"), "off"),
            (_b("Immer"), "always"),
            (_b("Nur im Plugin"), "menu"),
        ]
        self.session.openWithCallback(
            self._lcd_icon_mode_chosen,
            OeMediathekPickerScreen,
            title="Icon auf Frontdisplay:",
            choices=choices,
        )

    def _lcd_icon_mode_chosen(self, value):
        if value is not None:
            set_lcd_icon_mode(value)
        self._refresh()

    def _select_subtitle_mode(self):
        choices = [
            (_b("Aus"), "off"),
            (_b("Eingebettet (nur MP4)"), "embed"),
            (_b("Separate Datei (.srt)"), "sidecar"),
        ]
        self.session.openWithCallback(
            self._subtitle_mode_chosen,
            OeMediathekPickerScreen,
            title="Untertitel bei Downloads:",
            choices=choices,
        )

    def _subtitle_mode_chosen(self, value):
        if value is not None:
            set_subtitle_mode(value)
        self._refresh()

    def _reset_order(self):
        try:
            if os.path.exists(OeMediathekMainScreen._ORDER_FILE):
                os.remove(OeMediathekMainScreen._ORDER_FILE)
            # SOURCES auf Original-Reihenfolge zurücksetzen
            SOURCES[:] = _SOURCES_DEFAULT[:]
            _log("Reihenfolge auf Standard zurückgesetzt")
        except Exception as e:
            _log("Settings reset_order: " + str(e))
        self.close()


    def doClose(self):
        try:
            Screen.doClose(self)
        except TypeError:
            pass


def main(session, **kwargs):
    _self_heal_all_serviceapp_backups(session)
    _log("Plugin gestartet")
    OeMediathekMainScreen.load_order()
    session.open(OeMediathekMainScreen)


def _resolve_running_show(session):
    """EPG-Titel des aktuell laufenden Events, oder None. Wirft nie eine Exception."""
    try:
        ref = session.nav.getCurrentlyPlayingServiceReference()
        if ref is None:
            return None
        title = None
        try:
            from enigma import eEPGCache
            evt = eEPGCache.getInstance().lookupEventTime(ref, -1, 0)
            if evt is not None:
                title = evt.getEventName()
        except Exception:
            pass
        if not title:
            try:
                cur = session.nav.getCurrentService()
                info = cur.info() if cur else None
                evt = info.getEvent(0) if info else None
                if evt is not None:
                    title = evt.getEventName()
            except Exception:
                pass
        return title
    except Exception:
        _log("_resolve_running_show: " + _fmt_exc())
        return None


def _open_mediathek_search(session, title):
    """Oeffnet OeMediathekScreen mit title als vorausgefuelltem Suchbegriff in
    "Alle Mediatheken" - MediathekViewWeb ordnet Sendungen dem produzierenden
    Sender zu, nicht dem Ausstrahlungs-/Regionalkanal, ein Mapping vom
    Enigma2-Kanalnamen waere also nur scheinbar praeziser und in der Praxis
    oft falsch (z.B. "In aller Freundschaft" laeuft ueberall in der ARD, ist
    bei MVW aber nur unter "MDR" gelistet). Faellt bei leerem/fehlendem Titel
    auf das normale Hauptmenue zurueck."""
    if isinstance(title, bytes):
        title = title.decode("utf-8", "replace")
    try:
        if isinstance(title, unicode):
            title = title.encode("utf-8")
    except NameError:
        pass
    if title:
        import re
        # Folgennummer am Ende des EPG-Titels abschneiden (z.B. "In aller
        # Freundschaft (349)") - verfaelscht sonst die Suche, da MVW die
        # Folgennummer nicht im Titel fuehrt.
        title = re.sub(r"\s*\(\d+\)\s*$", "", title).strip()

    if not title:
        _log("_open_mediathek_search: kein Titel, Standardmenue")
        main(session)
        return

    _self_heal_all_serviceapp_backups(session)
    OeMediathekMainScreen.load_order()
    _log("_open_mediathek_search: oeffne 'Alle Mediatheken' mit Suchbegriff '%s'" % title)
    session.open(OeMediathekScreen, "Alle Mediatheken", get_all_highlights, initial_search=title)


def main_from_eventinfo(session, **kwargs):
    """Einstieg ueber WHERE_EVENTINFO (INFO lang druecken): sucht direkt nach
    der gerade laufenden Sendung. Faellt bei jedem Fehler (kein EPG,
    Exception) sauber auf das normale Hauptmenue zurueck."""
    try:
        title = _resolve_running_show(session)
        _open_mediathek_search(session, title)
    except Exception:
        _log("main_from_eventinfo: " + _fmt_exc())
        try:
            main(session, **kwargs)
        except Exception:
            _log("main_from_eventinfo: Fallback auf main() ebenfalls fehlgeschlagen: " + _fmt_exc())


def _resolve_upcoming_shows(session, window_minutes=10080):
    """Liste (label, titel) kommender Sendungen auf dem aktuell laufenden
    Sender (ohne das gerade laufende Event), oder leere Liste. Wirft nie eine
    Exception. window_minutes=10080 (7 Tage) analog zur "Demnaechst"-Funktion
    des Plugins."""
    try:
        ref = session.nav.getCurrentlyPlayingServiceReference()
        if ref is None:
            return []
        from enigma import eEPGCache
        import time as _time
        now = int(_time.time())
        events = eEPGCache.getInstance().lookupEvent(
            ['ITBD', (ref.toString(), 0, -1, window_minutes)]
        ) or []
        choices = []
        for ev in events:
            try:
                title, begin = ev[1], ev[2]
            except Exception:
                continue
            if not title or begin is None or begin <= now:
                continue
            try:
                t = _time.localtime(begin)
                label = u"%02d.%02d. %02d:%02d  %s" % (t.tm_mday, t.tm_mon, t.tm_hour, t.tm_min, title)
            except Exception:
                label = title
            choices.append((label, title))
        return choices
    except Exception:
        _log("_resolve_upcoming_shows: " + _fmt_exc())
        return []


def main_from_eventinfo_upcoming(session, **kwargs):
    """Einstieg ueber WHERE_EVENTINFO: zeigt kommende Sendungen des aktuell
    laufenden Senders zur Auswahl, startet danach die Suche wie bei
    main_from_eventinfo. Faellt bei jedem Fehler auf das normale Hauptmenue
    zurueck."""
    try:
        choices = _resolve_upcoming_shows(session)
        if not choices:
            _log("main_from_eventinfo_upcoming: keine kommenden Sendungen gefunden, Standardmenue")
            main(session, **kwargs)
            return

        def _on_chosen(title):
            if title:
                _open_mediathek_search(session, title)

        session.openWithCallback(
            _on_chosen,
            OeMediathekPickerScreen,
            title="Kommende Sendung w\xc3\xa4hlen:",
            choices=choices,
        )
    except Exception:
        _log("main_from_eventinfo_upcoming: " + _fmt_exc())
        try:
            main(session, **kwargs)
        except Exception:
            _log("main_from_eventinfo_upcoming: Fallback auf main() ebenfalls fehlgeschlagen: " + _fmt_exc())


def Plugins(**kwargs):
    return [PluginDescriptor(
        name="ÖR Mediathek",
        description="Alle öffentlich-rechtlichen Mediatheken",
        where=[PluginDescriptor.WHERE_PLUGINMENU, PluginDescriptor.WHERE_EXTENSIONSMENU],
        icon="plugin.png",
        fnc=main,
    ), PluginDescriptor(
        name="ÖR Mediathek: laufende Sendung suchen",
        description="Sucht die aktuell laufende Sendung in der Mediathek",
        where=[PluginDescriptor.WHERE_EVENTINFO],
        icon="plugin.png",
        fnc=main_from_eventinfo,
    ), PluginDescriptor(
        name="ÖR Mediathek: kommende Sendung suchen",
        description="Zeigt kommende Sendungen des aktuellen Senders zur Mediathek-Suche",
        where=[PluginDescriptor.WHERE_EVENTINFO],
        icon="plugin.png",
        fnc=main_from_eventinfo_upcoming,
    )]