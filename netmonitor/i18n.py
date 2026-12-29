"""Zweisprachigkeit. Der deutsche Text ist der Schlüssel, EN enthält die englische Fassung.

tr() übersetzt sofort, N_() markiert nur: Solche Texte werden erst später übersetzt
(Konstanten) oder stehen deutsch in der Datenbank und werden bei der Anzeige übersetzt.
"""

import ctypes

_language = "de"


def system_language() -> str:
    """"de" bei deutscher Windows-Anzeigesprache, sonst "en"."""
    try:
        identifier = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except (AttributeError, OSError):
        return "en"
    return "de" if identifier & 0x3FF == 0x07 else "en"


def set_language(choice: str | None):
    """choice: "de", "en" oder "auto"."""
    global _language
    _language = choice if choice in ("de", "en") else system_language()


def language() -> str:
    return _language


def tr(text: str) -> str:
    return text if _language == "de" else EN.get(text, text)


def N_(text: str) -> str:
    return text


EN = {
    # Allgemein, Formate
    "%d.%m. %H:%M": "%Y-%m-%d %H:%M",
    "%d.%m. %H:%M:%S": "%m-%d %H:%M:%S",
    "%d.%m.%Y %H:%M:%S": "%Y-%m-%d %H:%M:%S",
    "läuft": "ongoing",
    "unbekannt": "unknown",
    "lokal": "local",
    "WAN": "WAN",
    "keine Antwort": "no reply",
    "erreichbar": "reachable",
    "nicht erreichbar": "unreachable",
    "ja": "yes",
    "nein": "no",
    "Internetanbieter": "Internet provider",
    "Direkt-LAN": "Wired (LAN)",
    "WLAN / Repeater": "Wi-Fi / repeater",
    "DNS-Auflösung": "DNS resolution",
    "manuell": "manual",
    "automatisch": "automatic",
    # Vertragsbewertung
    "Vertragswerte erfüllt": "Meets contract",
    "Unter Normalwert": "Below normal rate",
    "Unter Mindestwert": "Below minimum rate",
    "Ohne Vertragsbewertung": "Not rated",
    "Speedtest fehlgeschlagen": "Speed test failed",
    " (keine Internetverbindung)": " (no internet connection)",
    "Prüfsumme des Speedtest-CLI-Downloads stimmt nicht": "Checksum of the Speedtest CLI download does not match",
    "Keine Antwort der Speedtest CLI": "No reply from the Speedtest CLI",
    "Zeitüberschreitung nach 150 s": "Timed out after 150 s",
    "Speedtest CLI lieferte unmögliche Werte": "Speedtest CLI returned impossible values",
    # Ursachen
    "Lokal-Abbruch (LAN/WLAN): Router {router} und externe Ziele ohne Antwort":
        "Local drop (LAN/Wi-Fi): router {router} and external targets not responding",
    "WAN-Totalausfall: {wan} und {wan2} ohne Antwort, Router erreichbar":
        "WAN outage: {wan} and {wan2} not responding, router reachable",
    "DNS-Ausfall: externe IP-Ziele erreichbar, Namensauflösung ohne Antwort":
        "DNS outage: external IP targets reachable, name resolution not responding",
    "Lokaler Paketverlust (LAN/WLAN): Pings an {router} gehen verloren":
        "Local packet loss (LAN/Wi-Fi): pings to {router} are being lost",
    "WAN-Paketverlust / Degradierung (anhaltend): Router stabil, externe Pakete teilweise verloren":
        "WAN packet loss / degradation (sustained): router stable, some external packets lost",
    "WAN-Paketverlust (Einzelintervall): Router stabil, externe Pakete teilweise verloren":
        "WAN packet loss (single interval): router stable, some external packets lost",
    "WAN-Degradierung: eines von zwei externen Zielen ohne Antwort, Internet erreichbar":
        "WAN degradation: one of two external targets not responding, internet reachable",
    "Erhöhte Latenz lokal (LAN/WLAN): Ping über {high} ms": "High local latency (LAN/Wi-Fi): ping above {high} ms",
    "Erhöhte Latenz WAN: Ping über {high} ms": "High WAN latency: ping above {high} ms",
    "beide Ziele betroffen": "both targets affected",
    "nur {ip} betroffen": "only {ip} affected",
    "Messung unterbrochen": "measurement interrupted",
    "Einstellungen geändert": "settings changed",
    "Verbindungsmodus gewechselt": "connection mode changed",
    "eigener Speedtest gestartet": "own speed test started",
    "in Totalausfall übergegangen": "turned into a total outage",
    "App wurde beendet": "app was closed",
    "App wurde währenddessen beendet": "app was closed in the meantime",
    # Live-Ereignisse und Benachrichtigungen
    "Router {router} und externe Ziele ohne Antwort": "Router {router} and external targets not responding",
    "Beide externen Ziele ohne Antwort": "Both external targets not responding",
    "DNS-Auflösung ohne Antwort": "DNS resolution not responding",
    "Ein externes Ziel ohne Antwort, das andere erreichbar": "One external target not responding, the other reachable",
    "Router wieder erreichbar": "Router reachable again",
    "Externe Ziele wieder erreichbar": "External targets reachable again",
    "DNS-Auflösung wieder erreichbar": "DNS resolution working again",
    "Beide externen Ziele wieder erreichbar": "Both external targets reachable again",
    " (nach {duration})": " (after {duration})",
    "Erhöhte Latenz {where}: {value}": "High {where} latency: {value}",
    "Latenz wieder normal: {value}": "Latency back to normal: {value}",
    "Paketverlust {where} wieder normal": "Packet loss ({where}) back to normal",
    "Anhaltender Paketverlust {where} beginnt": "Sustained packet loss ({where}) begins",
    "Paketverlust WAN: {a} {lost_a} von {sent}, {b} {lost_b} von {sent} Pings verloren":
        "WAN packet loss: {a} {lost_a} of {sent}, {b} {lost_b} of {sent} pings lost",
    "Messdaten zurückgesetzt": "Measurement data reset",
    "Messumgebung: {text}": "Environment: {text}",
    "Verbindungsmodus: {mode}": "Connection mode: {mode}",
    "Messung war seit {time} unterbrochen (z. B. Standby)": "Measurement was paused since {time} (e.g. standby)",
    "Überwachung gestartet": "Monitoring started",
    "Überwachung beendet": "Monitoring stopped",
    "Totalausfall": "Total outage",
    "Totalausfälle": "Total outages",
    "Keine Verbindung zum Router seit {time} Uhr": "No connection to the router since {time}",
    "Keine Verbindung ins Internet seit {time} Uhr": "No internet connection since {time}",
    # Hauptfenster
    "Warte auf Messwerte": "Waiting for data",
    "Keine Auffälligkeiten": "All good",
    "Paketverlust oder erhöhte Latenz": "Packet loss or high latency",
    "Starte Messung …": "Starting measurement …",
    "Verbindungsmodus": "Connection mode",
    "Einstellungen": "Settings",
    "Gestörte Zeit heute": "Disrupted time today",
    "Störungsblöcke heute": "Disruption blocks today",
    "Letzter Speedtest (Down / Up, Mbit/s)": "Last speed test (down / up, Mbit/s)",
    "Totalausfall {outage} · Paketverlust-Intervalle {lossy} ({count})":
        "Total outage {outage} · loss intervals {lossy} ({count})",
    "Latenz": "Latency",
    "Ping-Verlauf": "Ping history",
    "30 Minuten": "30 minutes",
    "Zoom zurücksetzen": "Reset zoom",
    "Mausrad zoomt · Ziehen verschiebt · Doppelklick zeigt alles":
        "Wheel zooms · drag to pan · double-click shows all",
    "60 Minuten": "60 minutes",
    "24 Stunden": "24 hours",
    "Schwelle {ms} ms": "Threshold {ms} ms",
    "Paketverlust": "Packet loss",
    "Beeinträchtigung": "Degradation",
    "{loss:.0f} % Verlust": "{loss:.0f} % loss",
    "Erhöhte Latenz": "High latency",
    "Keine Antwort": "No reply",
    "Auflösung fehlgeschlagen": "Resolution failed",
    "OK · Server: {server}": "OK · server: {server}",
    "Zusammengefasste Störungen": "Grouped disruptions",
    "Live-Ereignisse (24/7)": "Live events (24/7)",
    "Beginn": "Start",
    "Ende": "End",
    "Dauer": "Duration",
    "Ausfälle": "Outages",
    "Verlustintervalle": "Loss intervals",
    "Verlust": "Loss",
    "Störung": "Disruption",
    "Modus": "Mode",
    "Zeit": "Time",
    "Ereignis": "Event",
    "Vertragsbewertung": "Contract rating",
    "Down": "Down",
    "Up": "Up",
    "Idle-Ping": "Idle ping",
    "Jitter": "Jitter",
    "Ping Last Down": "Loaded ping down",
    "Ping Last Up": "Loaded ping up",
    "Speedtest jetzt": "Run speed test",
    "Speedtest läuft …": "Speed test running …",
    "Automatik": "Schedule",
    "Aus / Manuell": "Off / manual",
    "Festes Intervall": "Fixed interval",
    "Unregelmäßig (Zufall)": "Irregular (random)",
    "alle": "every",
    "von": "from",
    "bis": "to",
    "Nächster Test in {clock} ({time} Uhr)": "Next test in {clock} (at {time})",
    "Leitung gestört · Test in {clock}": "Line disturbed · test in {clock}",
    "Test fällig, wartet auf stabile Leitung": "Test due, waiting for a stable line",
    "Speedtests noch nicht eingerichtet": "Speed tests not set up yet",
    "Automatik aus": "Schedule off",
    "Speedtests ca. {gb} GB/Tag": "Speed tests approx. {gb} GB/day",
    "Geschätztes Datenvolumen der Speedtest-Automatik. Während eines Tests ist die Leitung ausgelastet; "
    "Latenz und Paketverlust werden dann nicht bewertet.":
        "Estimated data volume of scheduled speed tests. The line is saturated during a test, so latency and "
        "packet loss are not rated then.",
    "Noch kein Speedtest": "No speed test yet",
    "fehlgeschlagen": "failed",
    "Ping {idle} ms · unter Last {down} / {up} ms": "Ping {idle} ms · loaded {down} / {up} ms",
    "stoerungen": "disruptions",
    "ereignisse": "events",
    "Speichern fehlgeschlagen: {error}": "Saving failed: {error}",
    "Bericht in der Zwischenablage": "Report copied to clipboard",
    "Daten zurücksetzen": "Reset data",
    "Wirklich alle Messdaten löschen?": "Really delete all measurement data?",
    "Störungen, Live-Ereignisse, Ping-Verlauf, Speedtests und das Protokoll werden unwiderruflich gelöscht. "
    "Deine Einstellungen bleiben erhalten.":
        "Disruptions, live events, ping history, speed tests and the log are deleted permanently. Your settings "
        "are kept.",
    "Alles löschen": "Delete everything",
    "Öffnen": "Open",
    "Beenden (Überwachung stoppen)": "Quit (stop monitoring)",
    "NetMonitor läuft weiter": "NetMonitor keeps running",
    "Die Überwachung läuft im Hintergrund. Beenden über Rechtsklick auf das Tray-Symbol.":
        "Monitoring continues in the background. Right-click the tray icon to quit.",
    "Ookla Speedtest einrichten": "Set up Ookla Speedtest",
    "Für Speedtests nutzt NetMonitor die offizielle Ookla Speedtest CLI. Ookla verlangt, dass du Lizenz, "
    "Nutzungsbedingungen und Datenschutzerklärung akzeptierst. Dabei werden Messdaten einschließlich "
    "IP-Adresse an Ookla übertragen.":
        "For speed tests NetMonitor uses the official Ookla Speedtest CLI. Ookla requires you to accept its "
        "license, terms of use and privacy policy. Test data including your IP address is sent to Ookla.",
    "Lizenz (EULA)": "License (EULA)",
    "Nutzungsbedingungen": "Terms of use",
    "Datenschutz": "Privacy",
    "Die Ausfallüberwachung läuft auch ohne Zustimmung.": "Outage monitoring works without your consent.",
    "Später": "Later",
    "Akzeptieren": "Accept",
    "Abbrechen": "Cancel",
    "Konnte nicht gespeichert werden: {error}": "Could not be saved: {error}",
    # Updates
    "Suche nach Updates …": "Checking for updates …",
    "Update verfügbar": "Update available",
    "NetMonitor {version} ist da. Klicken für Details.": "NetMonitor {version} is here. Click for details.",
    "Keine Release-Notes.": "No release notes.",
    "Für dieses Release gibt es kein prüfbares Setup.": "This release has no verifiable installer.",
    "Download wurde auf eine unsichere Adresse umgeleitet.": "The download was redirected to an insecure address.",
    "Release-Notes": "Release notes",
    "Release-Notes werden geladen …": "Loading release notes …",
    "Schließen": "Close",
    "Jetzt installieren": "Install now",
    "Automatisch nach Updates auf GitHub suchen (beim Start und alle 6 Stunden)":
        "Check GitHub for updates automatically (at start and every 6 hours)",
    "NetMonitor-Update": "NetMonitor update",
    "Jetzt nach Updates suchen": "Check for updates now",
    "Release-Notes anzeigen": "Show release notes",
    "Übersprungene Updates zurücksetzen": "Reset skipped updates",
    "Die Prüfung liest nur Release-Angaben von api.github.com. Persönliche Daten werden nicht übermittelt.":
        "The check only reads release information from api.github.com. No personal data is sent.",
    "Version {version} ist verfügbar": "Version {version} is available",
    "Aktualisierter Build von Version {version} ist verfügbar": "An updated build of version {version} is available",
    "Update wird heruntergeladen …": "Downloading the update …",
    "Installer gestartet. Die App wird beendet und danach neu gestartet.":
        "Installer started. The app will quit and restart afterwards.",
    "Auf GitHub ansehen": "View on GitHub",
    "Später erinnern": "Remind me later",
    "Dieses Update überspringen": "Skip this update",
    "Hinweis: Das Überspringen von Updates erfolgt auf eigene Gefahr – wichtige Fehlerbehebungen oder Stabilitätsverbesserungen fehlen dadurch möglicherweise.":
        "Note: you skip updates at your own risk – you may be missing important bug fixes or stability improvements.",
    "Installiert: {current} · GitHub: noch kein Release": "Installed: {current} · GitHub: no release yet",
    "Installiert: {current} · GitHub: {latest} (aktuell)": "Installed: {current} · GitHub: {latest} (up to date)",
    "Installiert: {current} · GitHub: {latest} verfügbar!": "Installed: {current} · GitHub: {latest} available!",
    "Installiert: {current} · GitHub: {latest} (aktualisierter Build verfügbar!)":
        "Installed: {current} · GitHub: {latest} (updated build available!)",
    "Installiert: {current} · GitHub: {latest} (übersprungen)": "Installed: {current} · GitHub: {latest} (skipped)",
    "Installiert: {current} · GitHub: Prüfung fehlgeschlagen, bitte später erneut versuchen":
        "Installed: {current} · GitHub: check failed, please try again later",
    "Installiert: {current} · GitHub: noch nicht geprüft": "Installed: {current} · GitHub: not checked yet",
    "Installation nicht möglich: {error}": "Could not install: {error}",
    "Die Release-Notes konnten nicht geladen werden.": "The release notes could not be loaded.",
    "Release ohne gültige Versionsnummer.": "Release without a valid version number.",
    "Der Download ist unvollständig oder beschädigt.": "The download is incomplete or damaged.",
    # Einstellungen
    "Speichern": "Save",
    "Netzwerk & Ziele": "Network & targets",
    "Router / Gateway (IPv4)": "Router / gateway (IPv4)",
    "Gateway automatisch erkennen": "Detect gateway",
    "Kein Standardgateway gefunden. Besteht eine Netzwerkverbindung?":
        "No default gateway found. Is the computer connected to a network?",
    "Erstes Internetziel (IPv4)": "First internet target (IPv4)",
    "Zweites Internetziel (IPv4)": "Second internet target (IPv4)",
    "leer = Router": "empty = router",
    "DNS-Server für die Prüfung": "DNS server to check",
    "DNS-Prüfnamen": "DNS test names",
    "Ping-Intervall": "Ping interval",
    "Latenz-Schwellenwert": "Latency threshold",
    "Anbieter & Tarif": "Provider & plan",
    "Für die Bewertung nach Bundesnetzagentur-Kriterien und den Support-Bericht. Die Werte stehen im "
    "Produktinformationsblatt deines Tarifs. 0 = nicht angegeben, dann wird nicht bewertet.":
        "Used for the rating against German Federal Network Agency criteria and for the support report. The "
        "figures are on your plan's product information sheet. 0 = not given, then nothing is rated.",
    "Tarifname laut Vertrag": "Plan name as in your contract",
    "optional, erscheint im Bericht": "optional, appears in the report",
    "optional, z. B. Kabel, DSL, Glasfaser": "optional, e.g. cable, DSL, fiber",
    "Anbieter": "Provider",
    "Tarif": "Plan",
    "Router-Modell": "Router model",
    "Anschlussart": "Access type",
    "Maximal": "Maximum",
    "Normalerweise": "Normally",
    "Minimal": "Minimum",
    "Verbindungsmodi": "Connection modes",
    "So ist der Messrechner angeschlossen; den Modus wählst du oben im Hauptfenster. Nur Modi mit Haken werden "
    "gegen den Vertrag bewertet (direkt per LAN-Kabel am Router).":
        "How the measuring computer is connected; pick the mode at the top of the main window. Only checked modes "
        "are rated against the contract (wired directly to the router).",
    "Modus hinzufügen": "Add mode",
    "Name des Modus": "Mode name",
    "gegen Vertrag bewerten": "rate against contract",
    "Entfernen": "Remove",
    "App, Datenschutz & Updates": "App, privacy & updates",
    "Sprache": "Language",
    "Automatisch (Windows)": "Automatic (Windows)",
    "Mit Windows starten (minimiert im Infobereich)": "Start with Windows (minimized to the tray)",
    "Windows-Hinweis bei Totalausfall und wenn die Verbindung wieder da ist":
        "Windows notification on a total outage and when the connection returns",
    "Benachrichtigungen": "Notifications",
    " Tage": " days",
    "Rohmessungen aufbewahren": "Keep raw measurements",
    "Ereignisse aufbewahren": "Keep events",
    "Störungen und Speedtests bleiben erhalten, bis du die Daten zurücksetzt.":
        "Disruptions and speed tests are kept until you reset the data.",
    "Datenordner öffnen": "Open data folder",
    "Deine Daten": "Your data",
    "{field}: keine gültige IPv4-Adresse": "{field}: not a valid IPv4 address",
    "Router und die beiden Internetziele müssen verschiedene Adressen sein.":
        "Router and both internet targets must be different addresses.",
    "DNS-Prüfnamen: bitte Domainnamen durch Komma getrennt angeben":
        "DNS test names: enter domain names separated by commas",
    "{field}: Maximal, Normalerweise und Minimal müssen absteigend und größer als 0 sein (oder alle drei 0)":
        "{field}: maximum, normal and minimum must be descending and above 0 (or all three 0)",
    # CSV
    "Ebene": "Level",
    "Gesamt": "Total",
    "Alle Messungen": "All measurements",
    "Störungsblock": "Disruption block",
    "Vorfall": "Incident",
    "Beginn (ISO 8601)": "Start (ISO 8601)",
    "Ende (ISO 8601)": "End (ISO 8601)",
    "Dauer (s)": "Duration (s)",
    "davon Totalausfall (s)": "of which total outage (s)",
    "Ursache": "Cause",
    "Hinweis": "Note",
    "Zeit (ISO 8601)": "Time (ISO 8601)",
    "verloren": "lost",
    "gesendet": "sent",
    "Verlust %": "loss %",
    "Median ms": "median ms",
    "P95 ms": "P95 ms",
    "P99 ms": "P99 ms",
    "Jitter RFC 3550 ms": "jitter RFC 3550 ms",
    "Ergebnis": "Result",
    "Download Mbit/s": "Download Mbit/s",
    "Upload Mbit/s": "Upload Mbit/s",
    "Idle-Ping ms": "Idle ping ms",
    "Jitter ms": "Jitter ms",
    "Ping Download-Last ms": "Ping under download load ms",
    "Ping Upload-Last ms": "Ping under upload load ms",
    "Paketverlust % (Ookla)": "Packet loss % (Ookla)",
    "Bewertung Download": "Download rating",
    "Bewertung Upload": "Upload rating",
    "Medium": "Medium",
    "Link-Geschwindigkeit": "Link speed",
    "IP-Version": "IP version",
    "VPN": "VPN",
    "Server": "Server",
    "Ergebnis-Link": "Result link",
    "Auslöser": "Trigger",
    # Bericht
    "STÖRUNGSBERICHT INTERNETANSCHLUSS": "INTERNET CONNECTION FAULT REPORT",
    "Erstellt: {time}": "Created: {time}",
    "Messzeitraum (erste bis letzte Messung): {range}": "Measured period (first to last sample): {range}",
    "{a} bis {b}": "{a} to {b}",
    "keine Messungen": "no measurements",
    "Davon tatsächlich überwacht: {time}": "Actually monitored: {time}",
    "Davon eigene Speedtests (von der Störungsbewertung ausgenommen): {time}":
        "Of which own speed tests (excluded from fault rating): {time}",
    "1. ANSCHLUSS UND VERTRAGSWERTE": "1. CONNECTION AND CONTRACT FIGURES",
    "Keine Vertragsdatenraten hinterlegt (Einstellungen > Anbieter & Tarif).":
        "No contract data rates entered (Settings > Provider & plan).",
    "Datenübertragungsraten in Mbit/s (Produktinformationsblatt):":
        "Data rates in Mbit/s (product information sheet):",
    "  {name}: maximal {max:g}, normalerweise {normal:g}, minimal {min:g}":
        "  {name}: maximum {max:g}, normally {normal:g}, minimum {min:g}",
    "2. SYSTEM UND MESSUMGEBUNG": "2. SYSTEM AND MEASUREMENT ENVIRONMENT",
    "Betriebssystem: {os}": "Operating system: {os}",
    "Noch keine Erfassung der Netzwerkumgebung im Zeitraum.": "Network environment not recorded in this period yet.",
    "[{mode}] (Modus laut Nutzerangabe, Werte von Windows gemeldet)":
        "[{mode}] (mode as chosen by the user, values reported by Windows)",
    "  Netzwerkadapter: {adapter} ({medium})": "  Network adapter: {adapter} ({medium})",
    "  Treiberversion: {driver}": "  Driver version: {driver}",
    "  Ausgehandelte Verbindungsgeschwindigkeit: {speed}": "  Negotiated link speed: {speed}",
    "  Lokale IPv4-Adresse / Gateway: {ip} / {gateway}": "  Local IPv4 address / gateway: {ip} / {gateway}",
    "  IPv4 erreichbar in {v4} von {total} Prüfungen, IPv6 in {v6} von {total}; zuletzt: {stack}":
        "  IPv4 reachable in {v4} of {total} checks, IPv6 in {v6} of {total}; most recent: {stack}",
    "  Prüfungen über WLAN: {wlan} von {total}": "  Checks over Wi-Fi: {wlan} of {total}",
    "Dual-Stack nutzbar": "dual stack usable",
    "nur IPv4": "IPv4 only",
    "nur IPv6": "IPv6 only",
    "keine Verbindung": "no connection",
    "  Dieser Modus wird gegen den Vertrag bewertet (direkt per Kabel am Router).":
        "  This mode is rated against the contract (wired directly to the router).",
    "  Dieser Modus wird nicht gegen den Vertrag bewertet (z. B. WLAN- oder Repeater-Strecke).":
        "  This mode is not rated against the contract (e.g. Wi-Fi or repeater link).",
    "VPN bei Speedtests erkannt: {vpn} von {count} Messungen": "VPN detected in speed tests: {vpn} of {count}",
    "Anschlussart laut Anschlussinhaber: {type} (vom Messrechner aus nicht nachweisbar).":
        "Access type as stated by the subscriber: {type} (cannot be verified from the computer).",
    "Grenze des Messrechners: Eine 1-Gbit/s-Netzwerkkarte erreicht netto höchstens rund 940 Mbit/s.":
        "Limit of the computer: a 1 Gbit/s network card reaches at most about 940 Mbit/s net.",
    "Nicht erfasst: andere Geräte und Anwendungen, die während einer Messung Daten übertragen.":
        "Not captured: other devices and applications transferring data during a measurement.",
    "3. MESSVERFAHREN UND BEGRIFFE": "3. METHOD AND TERMS",
    "Alle {cycle:g} s je {pings} ICMP-Echo-Anfragen (RFC 792) an {router}, {wan} und {wan2};":
        "Every {cycle:g} s, {pings} ICMP echo requests (RFC 792) each to {router}, {wan} and {wan2};",
    "DNS-Abfrage beim DNS-Server {server} ({names} und Zufallsnamen).":
        "DNS query to DNS server {server} ({names} and random names).",
    "Paketverlust: Round-Trip-Verlustquote im Sinne von RFC 6673; eine Anfrage gilt nach {ms} ms ohne Antwort "
    "als verloren.":
        "Packet loss: round-trip loss ratio as in RFC 6673; a request counts as lost after {ms} ms without reply.",
    "WAN-Totalausfall: beide externen Ziele gleichzeitig zu 100 % ohne Antwort, Router erreichbar,":
        "WAN outage: both external targets 100 % unanswered at the same time, router reachable,",
    "  in mindestens 2 aufeinanderfolgenden Messzyklen. Ende mit der ersten Antwort.":
        "  in at least 2 consecutive cycles. Ends with the first reply.",
    "Lokal-Abbruch: Router und beide externen Ziele ohne Antwort (ein Router, der nur Pings":
        "Local drop: router and both external targets unanswered (a router that merely ignores pings",
    "  ignoriert, während das Internet erreichbar ist, zählt nicht).":
        "  while the internet is reachable does not count).",
    "Paketverlust / Degradierung (KEIN Ausfall): Pakete gehen teilweise verloren oder nur ein Ziel":
        "Packet loss / degradation (NOT an outage): some packets are lost or only one target",
    "  antwortet nicht. Einzelintervall: Messzyklus mit externem Verlust bei fehlerfreiem Router.":
        "  does not reply. Single interval: a cycle with external loss while the router loses nothing.",
    "  Anhaltend: ab {pct:g} % Verlust in den letzten 60 s bei beiden Zielen.":
        "  Sustained: {pct:g} % loss or more in the last 60 s on both targets.",
    "Kennzahlen: Median, P95 und P99 (Nearest-Rank) der beantworteten Pings, Auflösung 1 ms.":
        "Figures: median, P95 and P99 (nearest rank) of answered pings, 1 ms resolution.",
    "  Jitter: Schätzer aus RFC 3550 (6.4.1), angewandt auf aufeinanderfolgende Umlaufzeiten,":
        "  Jitter: estimator from RFC 3550 (6.4.1) applied to consecutive round-trip times,",
    "  Mittelwert über das Fenster; unter {count} Antworten nicht angegeben.":
        "  averaged over the window; not given below {count} replies.",
    "Messzyklen während eigener Speedtests sind markiert und gehen in keine Bewertung ein.":
        "Cycles during own speed tests are flagged and excluded from every rating.",
    "4. AUSFALL UND PAKETVERLUST IM ZEITRAUM": "4. OUTAGES AND PACKET LOSS IN THE PERIOD",
    "  WAN-Totalausfall:  {total}": "  WAN outage:        {total}",
    "  Lokal-Abbruch:     {total}": "  Local drop:        {total}",
    "  DNS-Ausfall:       {total}": "  DNS outage:        {total}",
    "{time} ({count} Vorfälle)": "{time} ({count} incidents)",
    "  Paketverlust-Einzelintervalle (kein Ausfall): {count}, zusammen {time}, davon {both} mit Verlust zu "
    "beiden Zielen":
        "  Single loss intervals (not an outage): {count}, {time} in total, {both} of them with loss to both "
        "targets",
    "5. VORFÄLLE NACH URSACHE": "5. INCIDENTS BY CAUSE",
    "  Keine Vorfälle im Zeitraum.": "  No incidents in this period.",
    "    [{mode}] {count} mal, gesamt {total}, längster {longest}":
        "    [{mode}] {count} times, {total} in total, longest {longest}",
    "6. KENNZAHLEN GESAMT (ohne eigene Speedtests)": "6. OVERALL FIGURES (excluding own speed tests)",
    "keine Rohmessungen vorhanden": "no raw measurements available",
    "Verlust {loss} % ({lost}/{sent}), Median {median} ms, P95 {p95} ms, P99 {p99} ms, Jitter {jitter} ms":
        "loss {loss} % ({lost}/{sent}), median {median} ms, P95 {p95} ms, P99 {p99} ms, jitter {jitter} ms",
    "{lost} von {sent} Prüfungen fehlgeschlagen = {pct} %": "{lost} of {sent} checks failed = {pct} %",
    "7. STÖRUNGEN IM EINZELNEN": "7. DISRUPTIONS IN DETAIL",
    "Vorfälle mit höchstens 60 s Abstand sind zu Blöcken zusammengefasst. Jeder Vorfall mit":
        "Incidents no more than 60 s apart are grouped into blocks. Every incident with its own",
    "eigenen Kennzahlen steht zusätzlich im CSV-Export (Tabelle der Störungen).":
        "figures is also in the CSV export (disruption table).",
    "Dauer {time}": "duration {time}",
    ", Totalausfall {time} ({count} mal)": ", total outage {time} ({count} times)",
    ", kein Totalausfall": ", no total outage",
    ", {count} Verlustintervalle": ", {count} loss intervals",
    "Totalausfall {start}, {time}: {cause}": "Total outage {start}, {time}: {cause}",
    "8. DATENÜBERTRAGUNGSRATEN (Ookla Speedtest CLI, ORIENTIEREND)":
        "8. DATA RATES (Ookla Speedtest CLI, FOR ORIENTATION)",
    "  Keine Speedtests im Zeitraum.": "  No speed tests in this period.",
    "  {count} Messungen: {good} erfolgreich, {failed} fehlgeschlagen, {rated} gegen den Vertrag bewertbar "
    "(bewerteter Modus, LAN, ohne VPN)":
        "  {count} tests: {good} successful, {failed} failed, {rated} ratable against the contract (rated mode, "
        "wired, no VPN)",
    "  {name}: min / Mittel / max = {low:.0f} / {mean:.0f} / {high:.0f} Mbit/s":
        "  {name}: min / mean / max = {low:.0f} / {mean:.0f} / {high:.0f} Mbit/s",
    "    unter Mindestwert ({min:g}): {below_min} Messungen; unter Normalwert ({normal:g}): {below_normal} "
    "Messungen":
        "    below minimum ({min:g}): {below_min} tests; below normal rate ({normal:g}): {below_normal} tests",
    "    90 % des Maximums ({value:g}) erreicht an {reached} von {days} Messtagen":
        "    90 % of maximum ({value:g}) reached on {reached} of {days} test days",
    "    Normalwert erreicht in {share:.0f} % der Messungen": "    Normal rate reached in {share:.0f} % of tests",
    "    Mindestwert unterschritten an {below} von {days} Messtagen":
        "    Below minimum on {below} of {days} test days",
    "  Einzelmessungen (Zeit | Download / Upload Mbit/s | Ergebnis | Medium, IP-Version)":
        "  Single tests (time | download / upload Mbit/s | result | medium, IP version)",
    "9. EINORDNUNG NACH § 57 ABS. 4 TKG": "9. LEGAL CONTEXT: SECTION 57 (4) OF THE GERMAN TELECOMMUNICATIONS ACT",
    "Dieser Bericht ist eine private Dokumentation und KEIN Nachweis im Sinne von § 57 Abs. 4 TKG.":
        "This report is private documentation and NOT proof within the meaning of section 57 (4) TKG.",
    "Den Nachweis für Minderung oder außerordentliche Kündigung erbringt der Überwachungsmechanismus":
        "Proof for a price reduction or extraordinary termination comes from the monitoring mechanism",
    "der Bundesnetzagentur: die Desktop-App der Breitbandmessung (https://breitbandmessung.de),":
        "of the Federal Network Agency: the Breitbandmessung desktop app (https://breitbandmessung.de),",
    "Messung per LAN-Kabel. Nach Allgemeinverfügung Vfg. 99/2021 (Festnetz):":
        "measuring over a LAN cable. Under general order Vfg. 99/2021 (fixed networks):",
    "  30 Messungen an 3 Kalendertagen (je 10) innerhalb von höchstens 14 Tagen, zwischen den":
        "  30 tests on 3 calendar days (10 each) within no more than 14 days, with at least one",
    "  Messtagen mindestens ein Kalendertag Abstand, zwischen 5. und 6. Messung eines Tages":
        "  calendar day between test days, at least 3 hours between the 5th and 6th test of a day",
    "  mindestens 3 Stunden, sonst mindestens 5 Minuten.": "  and at least 5 minutes otherwise.",
    "Eine erhebliche Abweichung liegt vor, wenn (1) nicht an mindestens 2 der 3 Messtage jeweils":
        "A substantial deviation exists if (1) 90 % of the maximum is not reached at least once on",
    "einmal 90 % des Maximums erreicht werden, oder (2) die normalerweise zur Verfügung stehende":
        "at least 2 of the 3 test days, or (2) the normally available rate is not reached in",
    "Rate nicht in 90 % der Messungen erreicht wird, oder (3) an mindestens 2 der 3 Messtage":
        "90 % of the tests, or (3) the rate falls below the minimum at least once on at least",
    "jeweils einmal der Mindestwert unterschritten wird.": "2 of the 3 test days.",
    "Bei anhaltender Minderleistung sollte diese Messkampagne durchgeführt werden.":
        "If the underperformance persists, run this measurement campaign.",

    # Export-Dialog, PDF-Bericht und Speedtest-Marken (1.1)
    "Speedtests": "Speed tests",
    "ACHTUNG: Messungen bis {time} stammen aus einer früheren NetMonitor-Version, deren Ping-Zeitlimit zu früh ablief. Paketverlust und Ausfälle aus dieser Zeit sind zu hoch und nicht belastbar.":
        "WARNING: Measurements up to {time} come from an earlier NetMonitor version whose ping timeout expired too early. Packet loss and outages from that time are too high and not reliable.",
    "bewertbare Messungen": "ratable tests",
    "alle Messungen": "all tests",
    "Speedtest (Down / Up Mbit/s)": "Speed test (down / up Mbit/s)",
    "{rated} von {count} Messungen bewertbar (bewerteter Modus, LAN, ohne VPN)":
        "{rated} of {count} tests ratable (rated mode, LAN, no VPN)",
    "Eine Querformat-Seite mit der Gesamtübersicht; Tabellen ohne Kennzahlen je Block.":
        "One landscape page with the full overview; tables without figures per block.",
    "Gesamtübersicht und, ab 6 Stunden, Detail-Zeitfenster im Querformat; alle Tabellen.":
        "Overview and, beyond 6 hours, detail windows in landscape; all tables.",
    "Feinere Zeitfenster, ein Diagramm je größerem Störungsblock und Kennzahlen für jeden Block.":
        "Finer time windows, a chart per major disruption block and figures for every block.",
    "Kompakt": "Compact",
    "Standard": "Standard",
    "Detailliert": "Detailed",
    "Diagramme": "Charts",
    "DNS fehlgeschlagen": "DNS failed",
    "DNS Prüfungen": "DNS checks",
    "DNS Fehlerrate %": "DNS failure rate %",
    "Idle-Ping {idle} ms, Jitter {jitter} ms, unter Last {down} / {up} ms, Paketverlust {loss} %, Server {server}":
        "idle ping {idle} ms, jitter {jitter} ms, under load {down} / {up} ms, packet loss {loss} %, server {server}",
    "Gesamtübersicht: ": "Overview: ",
    "Störungsblock {number}: {cause}": "Disruption block {number}: {cause}",
    "Messumgebung": "Measurement environment",
    "Fehlerrate": "Failure rate",
    "fehlgeschlagen / Prüfungen": "failed / checks",
    "Je Punkt der höchste Wert aus {interval}.": "Each point is the highest value within {interval}.",
    "Ping- und Paketverlust-Verlauf": "Ping and packet loss history",
    "Detail-Zeitfenster": "Detail windows",
    "Störungsblöcke im Detail": "Disruption blocks in detail",
    "Vorfälle nach Ursache": "Incidents by cause",
    "Anzahl": "Count",
    "Gesamtdauer": "Total time",
    "Längster": "Longest",
    "Nr.": "No.",
    "Verlust-Intervalle": "Loss intervals",
    "Totalausfälle im Einzelnen": "Total outages one by one",
    "Kennzahlen je Störungsblock": "Figures per disruption block",
    "Kennzahlen für {count} von {total} Blöcken (alle mit Totalausfall und die längsten übrigen). Alle Blöcke"
    " enthält die Detailtiefe „Detailliert“ und der CSV-Export.":
        "Figures for {count} of {total} blocks (all with a total outage and the longest others). The detail "
        "level “Detailed” and the CSV export contain every block.",
    "Keine bewertbare Messung (bewerteter Modus, LAN, ohne VPN).": "No ratable test (rated mode, LAN, no VPN).",
    "Bewertung {name}": "{name} rating",
    "Messserver": "Test servers",
    "{count} ältere Detail-Zeitfenster wurden ausgelassen; die Gesamtübersicht zeigt den vollen Zeitraum.":
        "{count} older detail windows were left out; the overview covers the whole period.",
    "Verbindung wiederhergestellt": "Connection restored",
    "Ausfalldauer: {total} ({start} bis {end} Uhr)": "Outage lasted {total} ({start} to {end})",
    "Ausfalldauer: {total} in {count} Ausfällen seit {start} Uhr":
        "Outage time {total} in {count} outages since {start}",
    "Bericht & Daten exportieren":
        "Export report & data",
    "PDF, Textbericht oder CSV für einen frei wählbaren Zeitraum":
        "PDF, text report or CSV for any period",
    "Zeitraum und Format wählen":
        "Choose period and format",
    "Zeitraum":
        "Period",
    "Letzte 24 Stunden":
        "Last 24 hours",
    "Letzte 7 Tage":
        "Last 7 days",
    "Gesamter Zeitraum":
        "Everything",
    "Von":
        "From",
    "Bis":
        "To",
    "Alle Modi":
        "All modes",
    "Im Zeitraum: {time} überwacht, {incidents} Vorfälle, {tests} Speedtests":
        "In this period: {time} monitored, {incidents} incidents, {tests} speed tests",
    "„Bis“ muss nach „Von“ liegen.":
        "“To” must be later than “From”.",
    "Format":
        "Format",
    "PDF-Bericht":
        "PDF report",
    "Textbericht":
        "Text report",
    "CSV-Daten":
        "CSV data",
    "Layoutetes Dokument mit Vertrags- und Systemübersicht, Kennzahlen, Ping-Verlauf, Störungsblöcken und Speedtests.":
        "Laid-out document with contract and system overview, key figures, ping history, disruption blocks and speed tests.",
    "Ausführlicher Störungsbericht als Text, zum Speichern oder zum Einfügen in eine Support-Anfrage.":
        "Detailed disruption report as text, to save or paste into a support request.",
    "Tabelle für Excel und andere Programme.":
        "Table for Excel and other programs.",
    "Störungen mit Kennzahlen":
        "Disruptions with figures",
    "Live-Ereignisse":
        "Live events",
    "In Zwischenablage kopieren":
        "Copy to clipboard",
    "Datei öffnen":
        "Open file",
    "Speichern unter …":
        "Save as …",
    "Textdatei (*.txt)":
        "Text file (*.txt)",
    "Wird erstellt …":
        "Creating …",
    "Gespeichert: {path}":
        "Saved: {path}",
    "bericht":
        "report",
    "1 Tag":
        "1 day",
    "{days} Tage":
        "{days} days",
    "Berichtszeitraum: {a} bis {b} ({span})":
        "Reporting period: {a} to {b} ({span})",
    "Speedtest um {time}":
        "Speed test at {time}",
    "Download {down} · Upload {up} Mbit/s":
        "Download {down} · upload {up} Mbit/s",
    "Ping unter Last: Download {down} · Upload {up} ms":
        "Ping under load: download {down} · upload {up} ms",
    "Idle-Ping {ping} ms":
        "Idle ping {ping} ms",
    "%d.%m.%Y %H:%M":
        "%Y-%m-%d %H:%M",
    "Technischer Messbericht Internetanschluss":
        "Technical measurement report: internet connection",
    "Erstellt am {time}":
        "Created {time}",
    "Seite {page}":
        "Page {page}",
    "Private Messdokumentation, kein Nachweis nach § 57 Abs. 4 TKG":
        "Private measurement record, not proof under section 57 (4) TKG",
    "Die PDF-Datei kann nicht geschrieben werden (ist sie noch geöffnet?).":
        "The PDF file cannot be written (is it still open?).",
    "Berichtszeitraum":
        "Reporting period",
    "Vertrag und System":
        "Contract and system",
    "Anbieter und Tarif":
        "Provider and plan",
    "nicht angegeben":
        "not specified",
    "Router":
        "Router",
    "{name} laut Vertrag":
        "{name} per contract",
    "maximal {max:g}, normalerweise {normal:g}, minimal {min:g} Mbit/s":
        "maximum {max:g}, normally {normal:g}, minimum {min:g} Mbit/s",
    "Vertragsdatenraten":
        "Contract data rates",
    "Betriebssystem":
        "Operating system",
    "Netzwerkadapter":
        "Network adapter",
    "Verbindungsgeschwindigkeit":
        "Link speed",
    "Lokale IPv4 / Gateway":
        "Local IPv4 / gateway",
    "Treiberversion":
        "Driver version",
    "Messziele":
        "Targets",
    "Erste bis letzte Messung":
        "First to last sample",
    "Tatsächlich überwacht":
        "Actually monitored",
    "Davon unter eigenen Speedtests":
        "Of which during own speed tests",
    "Kennzahlen":
        "Key figures",
    "WAN-Totalausfälle":
        "Total WAN outages",
    "Lokale Abbrüche":
        "Local drops",
    "DNS-Ausfälle":
        "DNS failures",
    "zusammen {time}":
        "{time} in total",
    "Für diesen Zeitraum liegen keine Rohmessungen vor.":
        "There are no raw samples for this period.",
    "Ziel":
        "Target",
    "verloren / gesendet":
        "lost / sent",
    "Ohne Messzyklen während eigener Speedtests. Median, P95 und P99 nach Nearest-Rank, Jitter nach RFC 3550 (6.4.1) auf aufeinanderfolgende Umlaufzeiten.":
        "Excluding cycles during own speed tests. Median, P95 and P99 by nearest rank, jitter after RFC 3550 (6.4.1) applied to consecutive round-trip times.",
    "Je Punkt der höchste Wert aus {interval}; Verlustspur über alle Ziele einschließlich DNS.":
        "Each point is the highest value within {interval}; the loss track covers all targets including DNS.",
    "Störungsblöcke":
        "Disruption blocks",
    "Keine Störungen im Zeitraum.":
        "No disruptions in this period.",
    "Intervalle":
        "Intervals",
    "Vorfälle gleicher Art mit höchstens 60 s Abstand sind zu einem Block zusammengefasst. Intervalle: Messzyklen mit Paketverlust ohne Totalausfall.":
        "Incidents of the same kind at most 60 s apart form one block. Intervals: cycles with packet loss without a total outage.",
    "Keine Speedtests im Zeitraum.":
        "No speed tests in this period.",
    "Messungen":
        "Tests",
    "{count}, davon {failed} fehlgeschlagen":
        "{count}, of which {failed} failed",
    "niedrigster {low}, Mittel {mean}, höchster {high} Mbit/s":
        "lowest {low}, mean {mean}, highest {high} Mbit/s",
    "Last Down":
        "Load down",
    "Last Up":
        "Load up",
    "Datenraten in Mbit/s, Pingzeiten in ms. Messungen mit der Ookla Speedtest CLI, orientierend.":
        "Data rates in Mbit/s, ping times in ms. Measured with the Ookla Speedtest CLI, for orientation.",
    "Messverfahren und Einordnung":
        "Method and legal context",
    "Alle {cycle:g} s je {pings} ICMP-Echo-Anfragen an Router und zwei externe Ziele sowie eine DNS-Abfrage. Eine Anfrage gilt nach {ms} ms ohne Antwort als verloren. Ein WAN-Totalausfall liegt vor, wenn beide externen Ziele in mindestens zwei aufeinanderfolgenden Messzyklen nicht antworten, während der Router erreichbar ist. Paketverlust ohne Totalausfall wird getrennt geführt, anhaltend ab {pct:g} % in 60 s.":
        "Every {cycle:g} s: {pings} ICMP echo requests each to the router and two external targets plus one DNS query. A request counts as lost after {ms} ms without a reply. A total WAN outage means both external targets fail to answer in at least two consecutive cycles while the router is reachable. Packet loss without a total outage is recorded separately, sustained from {pct:g} % within 60 s.",
    "Dieser Bericht ist eine private technische Dokumentation und kein Nachweis im Sinne von § 57 Abs. 4 TKG. Den Nachweis für Minderung oder außerordentliche Kündigung erbringt die Desktop-App der Breitbandmessung der Bundesnetzagentur (https://breitbandmessung.de) mit Messung per LAN-Kabel.":
        "This report is private technical documentation and not proof within the meaning of section 57 (4) TKG. Proof for a price reduction or extraordinary termination comes from the Federal Network Agency's Breitbandmessung desktop app (https://breitbandmessung.de) measuring over a LAN cable.",
}
