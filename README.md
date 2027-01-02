# ÖR Mediathek – Enigma2-Plugin

Enigma2-Plugin zum Streamen der öffentlich-rechtlichen Mediatheken auf VU+/Enigma2-Receivern. Primär für Python 2 (VTi) entwickelt und getestet, seit v1.9.3 gibt es zusätzlich eine Python-3-Variante für Images wie OpenATV (siehe [Installation](#installation)).

Jeder Sender hat eine eigene Mediathek-Ansicht. Über „Alle Mediatheken" sind alle deutschen öffentlich-rechtlichen Sender gemeinsam durchsuchbar. ORF (Österreich) und SRF (Schweiz) sind als eigene Kacheln verfügbar, aber nicht in „Alle Mediatheken" enthalten.

Verfügbare Sender: ARD, ZDF, Arte, 3sat, NDR, WDR, BR, MDR, HR, SWR, RBB, SR, ZDFinfo, ZDFneo, KiKA, Phoenix, Radio Bremen, funk, ARD alpha, ONE, tagesschau24, DW, ORF, SRF

Zusätzlich gibt es weitere Kacheln:
- **Filme, Serien, Dokus:** Inhalte aus allen deutschen öffentlich-rechtlichen Mediatheken, nach Art sortiert
- **Zuletzt abgespielt:** Die zuletzt gestarteten Sendungen; einzelne Einträge lassen sich per Grün entfernen, die ganze Liste per Gelb leeren
- **Live-Streams:** Direktlinks zu den Sender-Livestreams (20 Sender, gruppiert mit regionalen und internationalen Varianten)
- **Live-Events:** Event-Streams der öffentlich-rechtlichen Sender für Sport und Konzerte (ARD, ZDF, NDR, WDR, HR, MDR, BR, SWR, RBB, Radio Bremen, ORF, Arte Concert) mit Live-Status-Anzeige
- **ZDF UHD:** 4K- und 1080p-HDR-Inhalte des ZDF, gefiltert und direkt aufgelistet, immer in höchster verfügbarer Qualität (erfordert eine ARM-Box mit HEVC-Unterstützung, z.B. VU+ Uno 4K)

---

## Screenshots

<table>
  <tr>
    <td><img src="screenshots/Hauptseite_1.jpg" width="400"/><br/>Hauptmenü</td>
    <td><img src="screenshots/Hauptseite_2.jpg" width="400"/><br/>Hauptmenü (weitere Sender)</td>
  </tr>
  <tr>
    <td><img src="screenshots/Hauptseite_3.jpg" width="400"/><br/>Hauptmenü (Seite 3)</td>
    <td><img src="screenshots/Alle%20Mediatheken.jpg" width="400"/><br/>Alle Mediatheken</td>
  </tr>
  <tr>
    <td><img src="screenshots/Mediathek.jpg" width="400"/><br/>Sender-Mediathek</td>
    <td><img src="screenshots/Serie%20%C3%9Cbersicht.jpg" width="400"/><br/>Serien-Folgenübersicht</td>
  </tr>
  <tr>
    <td><img src="screenshots/Favoriten.jpg" width="400"/><br/>Favoriten</td>
    <td><img src="screenshots/Einstellungen.jpg" width="400"/><br/>Einstellungen</td>
  </tr>
</table>

---

## Funktionen

### Live-Streams / Live-Events

| Taste | Funktion |
|-------|----------|
| OK | Gruppe öffnen / Stream abspielen |
| Rot | Sortiermodus (Gruppenliste) / Zurück (Stream-Liste) |
| Grün | Sortierung wechseln: A-Z / Eigene (nur Gruppenliste) |
| EXIT | Zurück |
| CH+ / CH- | Im laufenden Player zum nächsten / vorherigen Stream wechseln |

- **Live-Streams:** Zeigt alle Sender gruppiert. Gruppen mit mehreren Varianten (z.B. NDR mit vier Länderfenstern, BR mit Nord/Süd/International) öffnen eine zweite Ebene. Die URL des gewählten Streams wird im rechten Panel angezeigt.
- **Live-Events:** Zeigt Event-Stream-Gruppen. Pro Stream wird der Live-Status per HTTP-Check angezeigt: „Stream aktiv" (echtes Live-Signal), „Tafel / Bereitschaft" (Stream läuft, aber kein aktives Event), „kein Event" (HTTP 403), „nicht erreichbar". Arte Concert sendet dauerhaft. (ARD, ZDF, NDR, WDR, HR, MDR, BR, SWR, RBB, Radio Bremen, ORF, Arte Concert)
- **Stream-Offline-Video:** Wenn ein Kanal offline ist (EOF), zeigt der Player ein Offline-Standbild statt sich zu schließen – CH+/- zum Weiterwechseln bleibt nutzbar.
- **Sortierung (Gruppenliste):** Per Grün zwischen A-Z und eigener Reihenfolge umschaltbar; eigene Reihenfolge per Rot einstellbar (Einträge per OK greifen und mit Pfeiltasten verschieben, wie bei den Favoriten).

---

### ZDF UHD

| Taste | Funktion |
|-------|----------|
| OK | Sendung öffnen |
| Rot | Liste aktualisieren |
| Grün | Sortierung wechseln: Datum (neueste Folge zuerst) / A-Z |
| Blau | Favorit |
| MENU | TMDb-Infos zur Sendung (nur mit installiertem TMDb-Plugin) |
| EXIT | Zurück |

- Zeigt alle Sendungen mit verifiziertem 4K- oder 1080p-HDR-Stream. Die jeweilige Auflösung steht schon in der Sendungsliste dabei (z.B. „PUSH [1080p HDR]"), ohne die Sendung dafür extra öffnen zu müssen.
- Episoden werden ohne Qualitätsdialog automatisch in der höchstmöglichen verfügbaren Auflösung abgespielt.
- Erfordert eine ARM-Box mit HEVC-Unterstützung (z.B. VU+ Uno 4K).

---

### Inhalts-Screen

| Taste | Funktion |
|-------|----------|
| OK | Gruppe öffnen / Folge abspielen |
| Rot | ABC-Auswahl (Gruppenansicht), bei Filme/Serien/Dokus der Filter / Download (Episodenansicht) |
| Grün | Sortierung wechseln (Neueste zuerst / A-Z / Z-A) |
| Gelb | Suche (Suchverlauf / Bildschirmtastatur) |
| Blau | Favoriten (Gruppenansicht) / Folge als Favorit speichern (Episodenansicht) |
| MENU | Filter für Fassungen, Trailer und Sprache sowie TMDb-Infos zur Sendung (Gruppenansicht) / Optionen: Sammel-Download der aktuellen Seite, einer erkannten Staffel oder markierter Folgen sowie TMDb-Infos (Episodenansicht); TMDb-Infos nur mit installiertem TMDb-Plugin |
| EXIT | Zurück / Filter aufheben (Sendung verpasst? / Demnächst) |
| CH+ / CH- | Nächste/vorherige 100 Einträge von der API nachladen |
| Links / Rechts | Innerhalb der aktuell geladenen Liste bildschirmweise weiterspringen |
| INFO / EPG | Episodendetails anzeigen / Folge markieren (Bookmark-Icon) |

### Hauptmenü

| Taste | Funktion |
|-------|----------|
| Rot | Sortiermodus (Kacheln umsortieren) |
| Grün | Einstellungen |
| Gelb | Download-Manager (nur sichtbar wenn Downloads aktiv) |
| CH+ / CH- | Zwischen Seiten wechseln |
| Links / Rechts | Navigation innerhalb einer Zeile (per Einstellung: Seitenwechsel) |

- **Sendung verpasst?:** Erster Eintrag in jeder Mediathek — zeigt alle Sendungen eines wählbaren Tages (bis zu 8 Tage zurück) direkt als Liste, ohne Zwischenordner; Datumsauswahl zeigt Anzahl verfügbarer Einträge pro Tag; Sortierung per Grün zwischen Uhrzeit und A-Z umschaltbar
- **Demnächst:** Zweiter Eintrag in jeder Mediathek — zeigt geplante Sendungen der nächsten 7 Tage direkt als Liste, ohne Zwischenordner; Datumsauswahl zeigt Anzahl verfügbarer Einträge pro Tag; Sortierung per Grün zwischen Uhrzeit und A-Z umschaltbar
- **Filter:** Per MENU in den Listen oder in den Einstellungen; Fassungen (nur normale / alle / nur Hörfassungen / nur Gebärdensprache), Trailer ein- oder ausblenden, Sprache. Standard: nur normale Fassungen, ohne Trailer. Ein geänderter Filter steht in der Kopfzeile der Liste; er gilt nicht für Favoriten und ZDF UHD
- **Bilder in den Listen:** Zeigt neben der Liste das Bild der ausgewählten Sendung (abschaltbar)
- **MiniTV in den Listen:** Zeigt den laufenden Sender klein neben den Listen (optional, braucht „Live TV im Hintergrund")
- **Bild für LCD4linux:** Speichert das Bild der ausgewählten oder laufenden Sendung als `/tmp/cover/bild.jpg`, bei Live-Streams das Senderlogo; die Datei wird beim Beenden entfernt (abschaltbar)
- **Abspielposition merken:** Macht beim nächsten Start einer Sendung dort weiter, wo sie beendet wurde (optional)
- **Sortiermodus (Hauptmenü):** Kacheln per OK greifen und ablegen; Reihenfolge wird gespeichert und überlebt Neustarts; EXIT bricht ab ohne zu speichern
- **Favoriten sortieren:** In der Favoritenliste per Rot in den Sortiermodus wechseln, Einträge per OK greifen und mit Pfeiltasten verschieben, Grün setzt die Reihenfolge zurück, EXIT bricht ab
- **HD/SD-Auswahl:** Wenn ein Beitrag in HD und SD verfügbar ist, wird vor dem Abspielen gefragt
- **Download:** Episoden direkt auf die Festplatte laden; startet sofort im Hintergrund ohne Zwischendialog; HLS/m3u8-Streams werden unterstützt; Dateiname ohne Unterstriche und mit Staffel/Folge (SxxEyy) vorn, damit die Dateien nach Folge sortiert sind; zusätzlich werden eine Textdatei mit Sendungsinformationen und eine .meta-Datei erstellt (Datum und Uhrzeit im Enigma2 Movie Player); laufende und wartende Downloads werden in der Episodenliste mit einem Icon markiert; ein laufender oder wartender Download lässt sich mit der gleichen roten Taste, mit der er gestartet wurde, auch direkt wieder abbrechen
- **Untertitel bei Downloads:** Bietet die Mediathek zur Sendung Untertitel an, lassen sich diese per Einstellung wahlweise direkt in die MP4-Datei einbetten oder als separate SRT-Datei daneben speichern, die sich auch mit anderen Programmen nutzen lässt; bei TS-Downloads liegt die SRT-Datei ebenfalls bei. Lässt sich das Einbetten auf einer Box nicht durchführen (abhängig vom installierten ffmpeg), wird automatisch stattdessen die separate SRT-Datei erzeugt.
- **Beschreibungstext:** Lange Sendungsbeschreibungen im rechten Infobereich der Episodenliste werden automatisch durchgescrollt, sodass auch längere Texte vollständig lesbar sind
- **Sammel-Download:** Per MENU-Taste lässt sich in der Episodenliste die komplette aktuell geladene Ansicht, eine erkannte Staffel oder nur die zuvor markierten Folgen gesammelt in die Download-Warteschlange stellen; die Folgen landen dabei automatisch in einem eigenen, nach der Sendung benannten Unterordner und werden vor dem Einreihen nach Staffel und Folge sortiert
- **TMDb-Infos:** Ist das separate TMDb-Plugin installiert (VTi: IPK aus dem Forum, OpenATV: `enigma2-plugin-extensions-tmdb` aus dem Feed), lässt sich per MENU-Taste dessen Suche zur ausgewählten Sendung oder zum Film öffnen, mit Cover, Beschreibung und Bewertung. Einzelne Folgentitel kennt die TMDb-Suche nicht, bei Serien wird deshalb nach der Sendung gesucht. Ohne das TMDb-Plugin erscheint der Eintrag nicht.
- **Download-Warteschlange:** Mehrere Downloads können nacheinander gestartet werden und laufen automatisch der Reihe nach ab, per Einstellung auch mehrere gleichzeitig; schlägt ein Download durch einen vorübergehenden Fehler fehl, wird er automatisch mit steigender Wartezeit erneut versucht
- **Download-Manager:** Zeigt die laufenden Downloads mit Fortschritt, Geschwindigkeit und allen wartenden Downloads inkl. Einzel- und Gesamtgröße; Abbrechen einzeln oder gesamt möglich, ein wartender automatischer Neuversuch lässt sich auch vorzeitig starten
- **Einstellungen:** Speicherort für Downloads, Unterordner pro Sendung für Einzel-Downloads (optional, Sammel-Downloads legen immer einen an), Download-Qualität (1080p / 720p), MP4→TS Konvertierung per ffmpeg, Untertitel bei Downloads (Aus / Eingebettet / Separate Datei), Zusatzinfos bei Downloads (.meta / .txt / Beide), Bild der Sendung als .jpg neben dem Download, Anzahl gleichzeitiger Downloads, Abspielqualität (Immer fragen / 1080p / 720p), exteplayer3 für VOD-Streams (Mediathek-Episoden über exteplayer3 statt dem internen Player abspielen), ServiceApp für Live-Streams konfigurieren (A/V-Sync-Optimierung, standardmäßig aktiv), Live TV im Hintergrund (ein/aus), Navigation Links/Rechts im Hauptmenü (Seitenwechsel oder Zeilenende), Icon auf Frontdisplay (Aus / Immer / Nur im Plugin), Kachel-Reihenfolge zurücksetzen und Debug-Logging aktivieren
- **Favoriten:** Sendungsgruppen und einzelne Folgen können als Favoriten gespeichert werden; in der Favoritenansicht kann zwischen Gruppen- und Folgenansicht gewechselt werden; einzelne favorisierte Folgen lassen sich direkt per Rot herunterladen, die Sortierfunktion liegt dort auf Grün
- **Scrollbalken und Seitenanzeige:** Alle Listen zeigen einen Scrollbalken am rechten Rand, der die aktuelle Position anzeigt; im Hauptmenü zeigen kleine Punkte unter den Kacheln zusätzlich die aktuelle Seite an
- **Markierung:** Einzelne Folgen können markiert werden (INFO/EPG-Taste); markierte Folgen werden in der Liste mit einem Bookmark-Icon hervorgehoben
- **Suchverlauf:** Die letzten 10 Suchbegriffe werden gespeichert und beim nächsten Aufruf der Suche zur Auswahl angeboten
- **Direkte Treffer:** Bei der Suche werden Episoden, deren Titel den Suchbegriff enthält (aber deren Rubrik nicht), als „>> Direkte Treffer" ganz oben angezeigt
- **A-Z / Z-A Sortierung:** Ruft die vollständige Topic-Liste direkt vom Server ab (via /api/topics), seitenweise angezeigt (100 pro Seite)
- **Aktueller Sortiermodus:** Wird dauerhaft oben rechts im Screen angezeigt
- **Versionsanzeige:** Die aktuelle Plugin-Version wird oben rechts im Hauptmenü angezeigt
- **Hintergrundfetch:** Inhalte werden im Hintergrund geladen, die Oberfläche bleibt bedienbar

---

## Voraussetzungen

- Enigma2-Receiver mit **Python 2** (getestet auf VU+ Uno 4K SE mit VTi 15.0.04) — bleibt die primär getestete Hauptversion. Seit v1.9.3 gibt es zusätzlich eine **Python-3-Variante** (z.B. für OpenATV), siehe [Installation](#installation).
- Internetverbindung
- Skin mit OSD-Auflösung 1920×1080 (FHD) oder 1280×720 (HD) – wird automatisch erkannt; 2560×1440 (WQHD) wird auf Images unterstützt, die Skins selbst skalieren (z.B. OpenATV)

### Für ORF-Streams

ORF-Inhalte erfordern das VTi-Systemplugin **ServiceApp** (im VTi-Feed unter *Systemerweiterungen > serviceapp*). Ohne ServiceApp startet der Stream nicht, das Plugin läuft aber stabil weiter. Zusätzlich ist eine **österreichische IP-Adresse** erforderlich, da ORF geo-blocked ist (z.B. über VPN). SRF-Inhalte sind ohne diese Voraussetzungen verfügbar.

---

## Installation

Im [Releases-Bereich](../../releases) liegen zwei IPK-Dateien: `enigma2-plugin-extensions-oemediathek_<Version>_all.ipk` für Python 2 (VTi u.ä.) und `enigma2-plugin-extensions-oemediathek_py3_<Version>_all.ipk` für Python 3 (z.B. OpenATV). Die passende Datei herunterladen und auf die Box übertragen (z.B. per FTP nach `/tmp/`), dann auf der Box:

```
opkg install enigma2-plugin-extensions-oemediathek_2.0.3_all.ipk
```

bzw. für Python 3:

```
opkg install enigma2-plugin-extensions-oemediathek_py3_2.0.3_all.ipk
```

Anschließend Enigma2 neu starten. Das Plugin ist danach im Hauptmenü sowie zusätzlich über die blaue Taste (lang drücken) im Erweiterungsmenü erreichbar.

---

## Logos

Die im Plugin verwendeten Sender-Logos sind eigenerstellt mit **DejaVu Sans Bold** als Schriftart. Auf die Nutzung offizieller Sender-Logos wurde bewusst verzichtet, um Urheberrechtsprobleme zu vermeiden.

---

## Datenquelle

Die Mediathek-Inhalte werden über die API von [mediathekviewweb.de](https://mediathekviewweb.de) ([GitHub](https://github.com/mediathekview/mediathekviewweb)) abgerufen. Die Nutzung wurde mit den Betreibern abgestimmt. Die Live-Streams und Live-Events verwenden hardcodierte HLS-URLs der Sender-CDNs und sind unabhängig von mediathekviewweb.de.

---

## Lizenz

[GNU General Public License v2.0](LICENSE)
