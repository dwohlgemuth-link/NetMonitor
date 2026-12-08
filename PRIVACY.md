Privacy / Datenschutz - NetMonitor
© 2026 Damon C. Wohlgemuth-Link - https://github.com/dwohlgemuth-link

ENGLISH

NetMonitor runs on your PC. It has no cloud service, no account, no telemetry and no advertising. Nothing it
measures is sent to the author.

Because it monitors a connection, it does use the network:
- ICMP pings to your router and to two internet addresses (default 1.1.1.1, Cloudflare, and 8.8.8.8, Google),
  every few seconds
- DNS queries to your router (or the DNS server you enter) for the test names (default one.one.one.one and
  dns.quad9.net) and for random subdomains of them
- every few minutes a TCP connection to port 443 of 1.1.1.1 / 8.8.8.8 and their IPv6 addresses, to see whether
  IPv4 and IPv6 work; no data is sent over it
These services see your public IP address, as with any request. All targets except the fixed IPv4/IPv6 check can be
changed in the settings.

Speed tests (only after you accept Ookla's terms): the app downloads the official Ookla Speedtest CLI from
install.speedtest.net and runs it. Ookla receives your IP address and test data and applies its own license, terms
and privacy policy (https://www.speedtest.net/about/privacy). Without your acceptance nothing is downloaded or sent.

Update check (on by default, can be switched off in the settings): shortly after start and every six hours the app reads the latest
release from api.github.com. No personal data, settings or identifiers are sent. GitHub sees your IP address, and the
request names the app and its version (User-Agent). If the latest release has your version number, the portable
version also reads the commit of the release tag to notice a re-published build. Showing the release notes loads them
from api.github.com. Only if you choose to install does the app download the installer from github.com. With the switch
off, GitHub is contacted only when you press "Check for updates now" or "Show release notes".

Stored on your PC only, under %LocalAppData%\NetMonitor\:
- netmonitor.db: measurements, disruptions, events, speed test results and details of the network adapter
  (adapter name, driver version, link speed, local IP address, gateway)
- settings.json: your settings, including provider and plan as you entered them
- netmonitor.log: program log
- tools\speedtest.exe: the Ookla CLI, once downloaded
Raw measurements are removed after 30 days and events after 90 days (both adjustable). "Reset data" deletes all
measurements and the log.

A downloaded update installer is kept under %TEMP%\NetMonitor-Update\. The installer saves its own checksum in the
program folder (setup.sha256). Optionally there is a "Run" entry in the registry for starting with Windows.
So that Windows notifications carry the name and logo, the app also writes both to the registry
(HKCU\Software\Classes\AppUserModelId\DWohlgemuthLink.NetMonitor); the uninstaller removes this key.

Exported reports (PDF, text) and CSV files contain IP addresses and adapter details. They leave your PC only if you send
them yourself.

Uninstalling with the installer's uninstaller removes the program and the autostart entry and asks whether to also
delete %LocalAppData%\NetMonitor\. The default is "No"; a silent uninstall never deletes it. The portable version has
no uninstaller; delete that folder yourself.


DEUTSCH

NetMonitor läuft auf deinem PC. Es gibt keinen Cloud-Dienst, kein Konto, keine Telemetrie und keine Werbung. Nichts
von dem, was gemessen wird, geht an den Autor.

Weil das Programm eine Verbindung überwacht, nutzt es das Netz:
- ICMP-Pings an deinen Router und an zwei Internetadressen (Vorgabe 1.1.1.1, Cloudflare, und 8.8.8.8, Google),
  alle paar Sekunden
- DNS-Anfragen an deinen Router (oder den eingetragenen DNS-Server) nach den Prüfnamen (Vorgabe one.one.one.one und
  dns.quad9.net) und nach zufälligen Unterdomains davon
- alle paar Minuten eine TCP-Verbindung auf Port 443 zu 1.1.1.1 / 8.8.8.8 und deren IPv6-Adressen, um zu sehen, ob
  IPv4 und IPv6 funktionieren; Daten werden darüber nicht gesendet
Diese Dienste sehen deine öffentliche IP-Adresse, wie bei jeder Anfrage. Alle Ziele außer der festen IPv4/IPv6-Prüfung
lassen sich in den Einstellungen ändern.

Speedtests (erst nachdem du die Bedingungen von Ookla angenommen hast): Die App lädt die offizielle Ookla Speedtest
CLI von install.speedtest.net und führt sie aus. Ookla erhält deine IP-Adresse und die Messdaten; es gelten Lizenz,
Nutzungsbedingungen und Datenschutzerklärung von Ookla (https://www.speedtest.net/about/privacy). Ohne Zustimmung
wird nichts geladen oder gesendet.

Update-Prüfung (standardmäßig an, in den Einstellungen abschaltbar): kurz nach dem Start und alle sechs Stunden liest die App das
neueste Release von api.github.com. Persönliche Daten, Einstellungen oder Kennungen werden nicht übermittelt. GitHub
sieht deine IP-Adresse, und die Anfrage nennt App und Version (User-Agent). Trägt das neueste Release deine
Versionsnummer, liest die portable Fassung zusätzlich den Commit des Release-Tags, um einen neu veröffentlichten Build
zu erkennen. Das Anzeigen der Release-Notes lädt sie von api.github.com. Nur wenn du installieren wählst, lädt die App
das Setup von github.com. Bei ausgeschaltetem Schalter wird GitHub nur kontaktiert, wenn du "Jetzt nach Updates
suchen" oder "Release-Notes anzeigen" drückst.

Ausschließlich auf deinem PC, unter %LocalAppData%\NetMonitor\:
- netmonitor.db: Messwerte, Störungen, Ereignisse, Speedtest-Ergebnisse und Angaben zum Netzwerkadapter
  (Adaptername, Treiberversion, Verbindungsgeschwindigkeit, lokale IP-Adresse, Gateway)
- settings.json: deine Einstellungen, einschließlich Anbieter und Tarif, wie du sie eingetragen hast
- netmonitor.log: Programmprotokoll
- tools\speedtest.exe: die Ookla CLI, sobald sie geladen wurde
Rohmessungen werden nach 30 Tagen, Ereignisse nach 90 Tagen entfernt (beides einstellbar). "Daten zurücksetzen" löscht
alle Messwerte und das Protokoll.

Ein heruntergeladenes Update-Setup liegt unter %TEMP%\NetMonitor-Update\. Der Installer speichert seine eigene
Prüfsumme im Programmordner (setup.sha256). Wahlweise gibt es einen "Run"-Eintrag in der Registry für den Autostart.
Damit Windows-Benachrichtigungen Namen und Logo tragen, legt die App beides zusätzlich in der Registry ab
(HKCU\Software\Classes\AppUserModelId\DWohlgemuthLink.NetMonitor); die Deinstallation entfernt den Schlüssel.

Exportierte Berichte (PDF, Text) und CSV-Dateien enthalten IP-Adressen und Angaben zum Adapter. Sie verlassen deinen PC nur, wenn du
sie selbst weitergibst.

Die Deinstallation über den Installer entfernt Programm und Autostart-Eintrag und fragt, ob auch
%LocalAppData%\NetMonitor\ gelöscht werden soll. Vorgabe ist "Nein"; eine stille Deinstallation löscht den Ordner nie.
Die portable Fassung hat keinen Uninstaller; den Ordner selbst löschen.
