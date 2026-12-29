![NetMonitor](docs/images/banner.png)

# NetMonitor

[![Neueste Version](https://img.shields.io/github/v/release/dwohlgemuth-link/NetMonitor?label=release)](https://github.com/dwohlgemuth-link/NetMonitor/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/dwohlgemuth-link/NetMonitor/total?label=downloads)](https://github.com/dwohlgemuth-link/NetMonitor/releases)
![Plattform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078d4)
[![Lizenz: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.14-3776ab)
![Nur lokal](https://img.shields.io/badge/telemetry-none-lightgrey)

**[Neueste Version herunterladen](https://github.com/dwohlgemuth-link/NetMonitor/releases/latest)** (Installer oder portables ZIP) · **[Webseite](https://dwohlgemuth-link.github.io/NetMonitor/)**

Finde heraus, wann deine Internetverbindung wirklich wegbricht. NetMonitor misst rund um die Uhr von deinem
Windows-PC aus, trennt Probleme im Heimnetz von Problemen beim Anbieter, protokolliert Speedtests gegen deinen Vertrag
und schreibt einen Bericht für den Support. Die Daten bleiben auf deinem PC; kein Konto, keine Telemetrie.

**[English version](README.md)**

## Vorschau

Bildschirmfotos, die [scripts/make_previews.py](scripts/make_previews.py) aus erfundenen Beispieldaten erzeugt.

![Übersicht: Ping je Ziel, gestörte Zeit heute, Ping-Verlauf und zusammengefasste Störungen](docs/images/dashboard.de.png)

<img src="docs/images/export.de.png" width="420" alt="Export-Dialog: Zeitraum, Verbindungsmodus, PDF, Text oder CSV und die Detailtiefe der Diagramme">

PDF-Bericht: erste Seite und eine der Diagrammseiten im Querformat.

<p>
<img src="docs/images/report.de.png" width="270" alt="Erste Seite des PDF-Berichts: Vertrags- und Systemübersicht und Kennzahlen je Ziel">
<img src="docs/images/report-chart.de.png" width="540" alt="Querformat-Seite des PDF-Berichts: Ping- und Paketverlust-Verlauf mit Speedtests">
</p>

<img src="docs/images/settings.de.png" width="620" alt="Einstellungen: Netzwerk und Ziele, Anbieter und Tarif, Verbindungsmodi, App, Datenschutz und Updates">

## Funktionen

### Überwachung

| Funktion | Beschreibung |
| --- | --- |
| Drei unabhängige Ziele | Router und zwei Anycast-Adressen (Vorgabe `1.1.1.1` und `8.8.8.8`), je 3 Pings alle 3 s |
| DNS-Prüfung | Fragt den DNS-Server des Routers direkt, auch mit Zufallsnamen, damit der Cache keinen Ausfall verdeckt |
| Heimnetz oder Anbieter? | Trennt Lokal-Abbruch (LAN/WLAN), WAN-Totalausfall und DNS-Ausfall |
| Ausfall oder Paketverlust | Teilweiser Verlust zählt nie als Ausfall |
| Eigene Last zählt nicht | Messzyklen während eigener Speedtests werden markiert und nicht bewertet |
| Standby | Pausen des PCs gelten nicht als Störung |
| Infobereich | Schließen des Fensters beendet nichts; Hinweis bei Totalausfall, Entwarnung mit Ausfalldauer wenige Sekunden nach der Rückkehr; Tray-, Fenster- und Taskleisten-Symbol zeigen den Live-Status |

### Auswertung und Nachweise

| Funktion | Beschreibung |
| --- | --- |
| Zusammengefasste Störungen | Eine flatternde Leitung wird ein Block mit Dauer, Ausfallzeit, Verlustintervallen und Verlust |
| Live-Ereignisse | Jeder Zustandswechsel mit Sekunde |
| Ping-Verlauf | Letzte 30 Minuten, 60 Minuten oder 24 Stunden, mit Verlust je Ziel; Mausrad zoomt, Ziehen verschiebt, Doppelklick oder *Zoom zurücksetzen* zeigt alles |
| Speedtest-Marken | Jeder eigene Speedtest steht samt Zeit unter Last im Graphen; beim Überfahren mit der Maus Download, Upload und Ping unter Last |
| Speedtests | Offizielle Ookla Speedtest CLI, auf Knopfdruck, in festem oder zufälligem Abstand |
| Vertragsbewertung | Vergleich mit maximaler, normaler und minimaler Rate deines Tarifs |
| Kennzahlen | Verlust, Median, P95, P99 und Jitter je Ziel, DNS-Fehlerrate |
| Export | Zeitraum und Verbindungsmodus frei wählbar, oder *Letzte 24 Stunden*, *Letzte 7 Tage*, *Gesamter Zeitraum* |
| PDF-Bericht | Vertrags- und Systemübersicht, alle Kennzahlen samt DNS-Fehlerrate, Ping- und Verlust-Verlauf auf A4-Querformat-Seiten (*Kompakt*, *Standard* oder *Detailliert* mit Zeitfenstern und Block-Diagrammen), jeder Störungsblock, Speedtests mit Ping im Leerlauf und unter Last samt Vertragskriterien |
| Textbericht | Verfahren, Messumgebung und jede Störung, als Datei oder in die Zwischenablage |
| CSV-Export | Störungen, Ereignisse oder Speedtests; Trennzeichen passend zur Sprache |

### Einrichtung

| Funktion | Beschreibung |
| --- | --- |
| Einstellungsseite | Ziele, Intervall, Latenzschwelle, Anbieter, Tarif, Datenraten, Verbindungsmodi; keine Dateien bearbeiten |
| Gateway-Erkennung | Die Router-Adresse wird beim ersten Start erkannt |
| Sprachen | Deutsch und Englisch, nach Windows gewählt, umschaltbar |
| Installer | Pro Benutzer, ohne Administratorrechte; Desktop-Verknüpfung und Autostart wahlweise |
| Updates | Prüft die GitHub-Releases (abschaltbar); installierte Fassungen aktualisieren sich mit einem Klick |

## Installation

Von der [Release-Seite](https://github.com/dwohlgemuth-link/NetMonitor/releases/latest) herunterladen. Python ist nicht nötig.

- **Installer** (`NetMonitor-v1.1.0-win-x64-Setup.exe`): installiert für den angemeldeten Benutzer. Die Deinstallation
  beendet die App, entfernt Programm und Autostart-Eintrag und fragt, ob auch deine Daten gelöscht werden sollen
  (Vorgabe: nein).
- **Portabel** (`NetMonitor-v1.1.0-win-x64-portable.zip`): den ganzen Ordner entpacken und `NetMonitor.exe` starten.
- `SHA256SUMS.txt` auf der Release-Seite enthält die Prüfsummen beider Dateien.

Voraussetzung: Windows 10 ab Version 1809 oder Windows 11, 64 Bit.

Die Programme sind nicht signiert, deshalb kann Windows SmartScreen beim ersten Start warnen
("Weitere Informationen" > "Trotzdem ausführen").

Einstellungen und Messwerte liegen in `%LocalAppData%\NetMonitor`, auch bei der portablen Fassung.

**WinGet (geplant):** noch nicht verfügbar. Sobald das Paket in
[microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs) gelistet ist, installiert es dieser Befehl:

```powershell
winget install --id dwohlgemuth-link.NetMonitor -e
```

Was sich je Version geändert hat: [CHANGELOG.md](CHANGELOG.md).

## Erste Schritte

1. NetMonitor starten. Der Router wird erkannt, die Messung beginnt sofort.
2. Unter **Einstellungen** Anbieter und die Datenraten aus dem Produktinformationsblatt deines Tarifs eintragen.
3. Oben den **Verbindungsmodus** wählen, der zur Verkabelung des PCs passt.
4. Wenn du Speedtests möchtest: einmal **Speedtest jetzt** drücken und die Bedingungen von Ookla annehmen.
5. Nach einigen Tagen **Bericht & Daten exportieren**, Zeitraum wählen und das PDF speichern.

Tipp: Aussagekräftig für den Anschluss sind Messungen per LAN-Kabel direkt am Router, ohne WLAN und VPN.

## So werden Störungen eingeordnet

| Befund | Bezeichnung | Zählt als Ausfall |
| --- | --- | --- |
| Router und beide externen Ziele ohne Antwort | Lokal-Abbruch (LAN/WLAN) | ja |
| Router antwortet, beide externen Ziele verlieren 100 % | WAN-Totalausfall | ja |
| IP-Adressen erreichbar, Namensauflösung ohne Antwort | DNS-Ausfall | ja |
| Externe Pakete gehen teilweise verloren, Router fehlerfrei | WAN-Paketverlust (Einzelintervall oder anhaltend) | nein |
| Nur eines der beiden Ziele ohne Antwort | WAN-Degradierung | nein |
| Ping über dem Schwellenwert (Vorgabe 100 ms) | Erhöhte Latenz (lokal oder WAN) | nein |

Ein Ping gilt als verloren, wenn nach 800 ms keine Antwort da ist. Ein Ausfall beginnt nach 2 aufeinanderfolgenden
Ausfall-Zyklen (ca. 6 s) und endet mit der ersten Antwort; eine fehlschlagende DNS-Prüfung allein bestätigt nie einen
Leitungsausfall. Die Entwarnung folgt nach 2 Zyklen mit Antworten. Anhaltender Verlust beginnt ab 8 % in der letzten
Minute. Vorfälle mit höchstens 60 s Abstand bilden einen Block.

**Messwerte aus älteren Builds:** Windows bricht einen Ping vorzeitig ab, wenn man ihm nicht mehr Zeit gibt als nötig.
v1.0.0 und der erste v1.1.0-Build haben das nicht berücksichtigt und deshalb Antworten als verloren gezählt, die nur
langsamer waren. Von ihnen aufgezeichneter Paketverlust und Ausfälle sind zu hoch; Berichte kennzeichnen solche
Zeiträume mit einer Warnung.

## Bundesnetzagentur, TKG und RFC

| Grundlage | Verwendet für |
| --- | --- |
| RFC 792 | ICMP-Echo-Anfrage und -Antwort |
| RFC 6673 | Round-Trip-Paketverlustquote |
| RFC 3550, Abschnitt 6.4.1 | Jitter-Schätzer, angewandt auf aufeinanderfolgende Umlaufzeiten |
| Allgemeinverfügung Vfg. 99/2021 der Bundesnetzagentur | Kriterien für eine erhebliche Abweichung der Datenraten im Festnetz |
| § 57 Abs. 4 TKG | Recht auf Minderung oder außerordentliche Kündigung |

Eine erhebliche Abweichung liegt nach Vfg. 99/2021 vor, wenn (1) nicht an mindestens 2 von 3 Messtagen jeweils
einmal 90 % der maximalen Rate erreicht werden, oder (2) die normalerweise verfügbare Rate nicht in 90 % der Messungen
erreicht wird, oder (3) an mindestens 2 von 3 Messtagen jeweils einmal die minimale Rate unterschritten wird.

**NetMonitor liefert keinen rechtlichen Nachweis.** Den Nachweis nach § 57 Abs. 4 TKG erbringt allein die
[Desktop-App der Breitbandmessung](https://breitbandmessung.de). NetMonitor zeigt dir, ob sich diese Messkampagne
lohnt, und dokumentiert, was dazwischen passiert.

## Speedtests und Datenvolumen

Für Speedtests nutzt NetMonitor die Ookla Speedtest CLI. Sie gehört nicht zum Programm: Erst wenn du Lizenz und
Datenschutzbedingungen von Ookla annimmst, wird sie von `install.speedtest.net` geladen und gegen eine feste
SHA-256-Prüfsumme geprüft. Ookla erlaubt die CLI nur für die persönliche, nicht-kommerzielle Nutzung.

Jeder Test lastet die Leitung voll aus. Bei 1 Gbit/s sind das rund 1,5 GB je Test, stündlich also etwa 35 GB am Tag.
Die App zeigt eine Schätzung; bei begrenztem Datenvolumen die Automatik ausschalten.

## Updates

Ist die Prüfung eingeschaltet (Vorgabe, Schalter unter *Einstellungen*), liest die App kurz nach dem Start und alle sechs Stunden
das neueste Release von `api.github.com`. Persönliche Daten werden nicht übertragen. Die *Einstellungen* zeigen den
Abgleich, zum Beispiel „Installiert: 1.1.1 · GitHub: 1.1.1 (aktuell)“; ein Update meldet ein eigenes Fenster. Liegt NetMonitor im Infobereich, erscheint es beim nächsten Öffnen des Hauptfensters.

- **Release-Notes anzeigen** lädt die vollständigen Release-Notes von GitHub.
- **Jetzt installieren** (installierte Fassung) lädt das neue Setup, prüft Größe und die von GitHub genannte
  SHA-256-Prüfsumme und führt es aus; das Setup beendet die App und startet sie wieder. Die portable Fassung öffnet
  stattdessen die Release-Seite.
- **Neu gebaute Releases** unter gleicher Versionsnummer werden erkannt: Die installierte Fassung vergleicht die
  SHA-256 ihres Setups mit der auf GitHub, die portable den Commit ihres Builds mit dem Commit des Release-Tags.
- **Dieses Update überspringen** blendet genau diese Version und diesen Build aus; **Übersprungene Updates
  zurücksetzen** in den Einstellungen holt es zurück.

Die Sprache folgt Windows (Deutsch oder Englisch) und lässt sich jederzeit in den Einstellungen ändern. Bereits
geschriebene Einträge der Live-Ereignisse behalten die Sprache, in der sie aufgezeichnet wurden.

Einzelheiten: [PRIVACY.md](PRIVACY.md).

## Fehlerbehebung

| Problem | Prüfen |
| --- | --- |
| Router "Keine Antwort", obwohl das Internet geht | *Einstellungen > Gateway automatisch erkennen*. Manche Router ignorieren Pings; das zählt nicht als Ausfall |
| DNS-Prüfung schlägt dauerhaft fehl | Unter *Einstellungen* einen DNS-Server eintragen (z. B. `1.1.1.1`), falls der Router keine DNS-Anfragen beantwortet |
| Verlust nur zu einem externen Ziel | Meist liegt es an diesem Dienst; es zählt als Degradierung, nicht als Ausfall |
| Viele Lokal-Abbrüche | Anderes LAN-Kabel oder anderen Anschluss probieren; WLAN ist eine häufige Ursache |
| "Ohne Vertragsbewertung" | Alle drei Datenraten eintragen, bewerteten Modus wählen, per LAN ohne VPN messen |
| Geschwindigkeit weit unter Tarif | LAN-Kabel direkt am Router, Downloads und Cloud-Abgleich beenden, Verbindungsgeschwindigkeit der Netzwerkkarte prüfen |
| Keine Benachrichtigungen | Windows *Einstellungen > System > Benachrichtigungen* und "Nicht stören" |
| Speedtest schlägt fehl | Firewall oder Proxy blockiert `speedtest.exe`; Bedingungen über *Speedtest jetzt* annehmen |

Protokoll: `%LocalAppData%\NetMonitor\netmonitor.log`. Bericht, Protokoll und CSV enthalten IP-Adressen und Angaben zum
Netzwerkadapter; vor dem Weitergeben prüfen.

## Grenzen

- Ist der PC aus oder im Standby, wird nicht gemessen.
- Router dürfen ICMP-Antworten nachrangig behandeln; ein einzelner verlorener Ping sagt wenig.
- Speedtest-Ergebnisse hängen vom Testserver, vom PC und von anderen Geräten an der Leitung ab.
- Eine 1-Gbit/s-Netzwerkkarte erreicht höchstens rund 940 Mbit/s.
- Gepingt werden nur IPv4-Ziele; die IPv6-Erreichbarkeit wird alle paar Minuten geprüft.

## Aus dem Quelltext

Benötigt Python 3.14 (64 Bit), für den Installer zusätzlich [Inno Setup 6](https://jrsoftware.org/isinfo.php).

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python netmonitor.pyw
```

Tests und Release-Build (EXE, portables ZIP, Installer in `release\`):

```powershell
.venv\Scripts\python -m unittest discover -s tests
.\build-release.ps1
```

## Code-Signing-Richtlinie

Die Signierung ist nicht aktiv: Die Downloads sind unsigniert. Ein Antrag auf kostenlose
Code-Signierung bei der [SignPath Foundation](https://signpath.org) ist geplant.

| Rolle | Mitglied |
| --- | --- |
| Autoren (Committer) | Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link)) |
| Reviewer | Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link)) |
| Freigebende | Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link)) |

Datenschutz: [PRIVACY.md](PRIVACY.md).

## Datenschutz und Lizenz

© 2026 Damon C. Wohlgemuth-Link ([@dwohlgemuth-link](https://github.com/dwohlgemuth-link))

Deine Daten bleiben lokal; jede Netzwerkverbindung der App ist in [PRIVACY.md](PRIVACY.md) beschrieben. Veröffentlicht
unter der [MIT-Lizenz](LICENSE); Komponenten Dritter stehen in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

Ookla und Speedtest sind Marken von Ookla, LLC. Dieses Projekt ist unabhängige Open-Source-Software und steht in keiner
Verbindung zu Ookla, der Bundesnetzagentur oder einem Internetanbieter.
