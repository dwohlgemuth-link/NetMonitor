"""CSV-Export und Textbericht für den Support des Internetanbieters."""

import csv
import time
from datetime import datetime

from . import config, contract, environment, i18n, stats
from .detector import CATEGORIES, LossTracker, cause, note_is_both, note_text
from .grouping import group_incidents
from .i18n import N_, tr


def iso(ts: float | None) -> str:
    """ISO 8601 mit Zeitzonenversatz, z. B. 2026-12-08T16:42:35+01:00."""
    if ts is None:
        return tr("läuft")
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def fmt_time(ts: float | None, pattern: str | None = None) -> str:
    """Kurzform für die Oberfläche."""
    if ts is None:
        return tr("läuft")
    return datetime.fromtimestamp(ts).strftime(pattern or tr("%d.%m.%Y %H:%M:%S"))


def fmt_duration(seconds: float | None) -> str:
    if seconds is None:
        return tr("läuft")
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes:02d} min"
    if minutes:
        return f"{minutes} min {secs:02d} s"
    return f"{secs} s"


def fmt_number(value, digits: int = 0) -> str:
    if value is None:
        return "–"
    text = f"{value:.{digits}f}"
    return text.replace(".", ",") if i18n.language() == "de" else text


def _write_csv(path: str, header: list, rows):
    """Deutsch: Semikolon und Dezimalkomma; Englisch: Komma und Dezimalpunkt."""
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle, delimiter=";" if i18n.language() == "de" else ",")
        writer.writerow(header)
        writer.writerows(rows)


def target_short(target: str) -> str:
    if target == "router":
        return f"Router {config.ROUTER_IP}"
    return f"WAN {config.WAN_IP if target == 'wan' else config.WAN2_IP}"


CSV_METRICS = (
    ("lost", N_("verloren"), 0), ("sent", N_("gesendet"), 0), ("loss_pct", N_("Verlust %"), 2),
    ("median", N_("Median ms"), 1), ("p95", N_("P95 ms"), 1), ("p99", N_("P99 ms"), 1),
    ("jitter", N_("Jitter RFC 3550 ms"), 2),
)


def _metric_cells(metrics: dict) -> list:
    return [fmt_number(metrics[t][key], digits) for t in stats.PING_TARGETS for key, _, digits in CSV_METRICS]


def period_incidents(db, since: float, until: float, mode: str | None, now: float) -> list[dict]:
    """Vorfälle im Zeitraum, aufsteigend und auf dessen Grenzen zugeschnitten.

    end_ts bleibt nur dann leer (läuft), wenn der Zeitraum bis in die Gegenwart reicht.
    """
    result = []
    for incident in reversed(db.incidents(since, until=until, mode=mode)):
        if incident["end_ts"] is not None and incident["start_ts"] < since >= incident["end_ts"]:
            continue
        item = dict(incident, start_ts=max(incident["start_ts"], since))
        if item["end_ts"] is None:
            if until < now - 60:
                item["end_ts"] = until
        else:
            item["end_ts"] = min(item["end_ts"], until)
        result.append(item)
    return result


def mode_name(mode: str | None) -> str:
    return tr("Alle Modi") if mode is None else config.MODES[mode]


def metrics_of(db, start: float, end: float, mode: str | None = None) -> dict:
    return stats.summarize(db.iter_ping_rows(start, end, mode))


def has_samples(metrics: dict) -> bool:
    return any(metrics[target]["sent"] for target in stats.PING_TARGETS)


def export_blocks_csv(db, path: str, since: float = 0, until: float | None = None, mode: str | None = None):
    """Gesamtwerte, Störungsblöcke und Einzelvorfälle in einer Tabelle (Spalte "Ebene")."""
    now = time.time()
    until = now if until is None else until
    incidents = period_incidents(db, since, until, mode, now)

    def row(level, start, end, running, outage, outages, intervals, what, note, row_mode, metrics=None):
        stop = now if running else end
        lost, sent = db.dns_counts(start, stop, row_mode if metrics else None)
        return [
            level, iso(start), iso(None if running else end), fmt_number(stop - start, 1),
            fmt_number(outage, 1), outages, intervals, what, note, config.MODES[row_mode],
            *_metric_cells(metrics or metrics_of(db, start, stop)),
            lost, sent, fmt_number(100 * lost / sent if sent else None, 2),
        ]

    def rows():
        overview = db.sample_overview(since, until, mode)
        blocks = group_incidents(incidents, now)
        if overview["first"] is not None:
            end = overview["last"] + config.CYCLE_SECONDS
            wanted = [mode] if mode else dict.fromkeys([*config.MODES, *(b["mode"] for b in blocks)])
            for current in wanted:
                metrics = metrics_of(db, overview["first"], end, current)
                if has_samples(metrics):
                    group = [b for b in blocks if b["mode"] == current]
                    yield row(tr("Gesamt"), overview["first"], end, False,
                              sum(b["outage_s"] for b in group), sum(b["interruptions"] for b in group),
                              sum(b["loss_intervals"] for b in group), tr("Alle Messungen"), "", current,
                              metrics)
        for b in blocks:
            yield row(tr("Störungsblock"), b["start_ts"], b["end_ts"], b["running"], b["outage_s"],
                      b["interruptions"], b["loss_intervals"], b["cause"], "", b["mode"])
        for i in reversed(incidents):
            running = i["end_ts"] is None
            length = (now if running else i["end_ts"]) - i["start_ts"]
            total = CATEGORIES[i["category"]][1]
            yield row(tr("Vorfall"), i["start_ts"], i["end_ts"], running, length if total else 0.0,
                      int(total), int(i["category"] == "micro"), cause(i["category"]),
                      note_text(i["note"]), i["mode"])

    _write_csv(path, [
        tr("Ebene"), tr("Beginn (ISO 8601)"), tr("Ende (ISO 8601)"), tr("Dauer (s)"),
        tr("davon Totalausfall (s)"), tr("Totalausfälle"), tr("Verlustintervalle"), tr("Ursache"),
        tr("Hinweis"), tr("Verbindungsmodus"),
        *(f"{target_short(t)} {tr(label)}" for t in stats.PING_TARGETS for _, label, _ in CSV_METRICS),
        tr("DNS fehlgeschlagen"), tr("DNS Prüfungen"), tr("DNS Fehlerrate %"),
    ], rows())


def export_events_csv(db, path: str, since: float = 0, until: float = 1e12, mode: str | None = None):
    _write_csv(path, [tr("Zeit (ISO 8601)"), tr("Ereignis"), tr("Verbindungsmodus")],
               ([iso(e["ts"]), e["text"], config.MODES[e["mode"]]]
                for e in db.events(since=since, until=until, mode=mode)))


def export_speedtests_csv(db, path: str, since: float = 0, until: float = 1e12, mode: str | None = None,
                          terms: dict | None = None):
    terms = terms or config.CONTRACT

    def rows():
        for s in db.speedtests(since, until=until, mode=mode):
            rated = (s["ok"] and contract.has_terms(terms)
                     and contract.comparable(s["mode"], s["medium"], s["vpn"]))
            yield [
                iso(s["ts"]), config.MODES[s["mode"]], contract.status_text(s["status"]),
                *(fmt_number(s[k], 1) for k in (
                    "down_mbps", "up_mbps", "ping_ms", "jitter_ms",
                    "down_loaded_ms", "up_loaded_ms", "packet_loss")),
                tr(contract.rate(s["down_mbps"], terms["down"])) if rated else "–",
                tr(contract.rate(s["up_mbps"], terms["up"])) if rated else "–",
                s["medium"] or "–", s["link_speed"] or "–", s["ip_version"] or "–",
                tr("ja") if s["vpn"] else tr("nein") if s["vpn"] is not None else "–",
                s["server"] or "", s["url"] or "", tr(s["trigger"]),
            ]

    _write_csv(path, [tr(h) for h in (
        N_("Zeit (ISO 8601)"), N_("Verbindungsmodus"), N_("Ergebnis"), N_("Download Mbit/s"),
        N_("Upload Mbit/s"), N_("Idle-Ping ms"), N_("Jitter ms"), N_("Ping Download-Last ms"),
        N_("Ping Upload-Last ms"), N_("Paketverlust % (Ookla)"), N_("Bewertung Download"),
        N_("Bewertung Upload"), N_("Medium"), N_("Link-Geschwindigkeit"), N_("IP-Version"), N_("VPN"),
        N_("Server"), N_("Ergebnis-Link"), N_("Auslöser"))], rows())


def _environment_lines(db, since: float, until: float, only: str | None, tests: list) -> list[str]:
    checks = db.environments(since, until, only)
    lines = [tr("Betriebssystem: {os}").format(os=environment.windows_version())]
    if not checks:
        lines.append(tr("Noch keine Erfassung der Netzwerkumgebung im Zeitraum."))
    unknown = tr("unbekannt")
    for mode, label in config.MODES.items():
        group = [c for c in checks if c["mode"] == mode]
        if not group:
            continue
        last = group[-1]
        total = len(group)
        v4, v6 = sum(c["ipv4"] for c in group), sum(c["ipv6"] for c in group)
        wlan = sum(c["medium"] == "WLAN" for c in group)
        stack = (tr("Dual-Stack nutzbar") if last["ipv4"] and last["ipv6"]
                 else tr("nur IPv4") if last["ipv4"] else tr("nur IPv6") if last["ipv6"]
                 else tr("keine Verbindung"))
        lines += [
            tr("[{mode}] (Modus laut Nutzerangabe, Werte von Windows gemeldet)").format(mode=label),
            tr("  Netzwerkadapter: {adapter} ({medium})").format(adapter=tr(last["adapter"]), medium=tr(last["medium"])),
            tr("  Treiberversion: {driver}").format(driver=tr(last["driver"]) if last["driver"] else unknown),
            tr("  Ausgehandelte Verbindungsgeschwindigkeit: {speed}").format(speed=tr(last["link_speed"])),
            tr("  Lokale IPv4-Adresse / Gateway: {ip} / {gateway}").format(
                ip=tr(last["local_ipv4"] or "unbekannt"), gateway=tr(last["gateway"] or "unbekannt")),
            tr("  IPv4 erreichbar in {v4} von {total} Prüfungen, IPv6 in {v6} von {total}; zuletzt: {stack}").format(
                v4=v4, v6=v6, total=total, stack=stack),
            tr("  Prüfungen über WLAN: {wlan} von {total}").format(wlan=wlan, total=total),
            tr("  Dieser Modus wird gegen den Vertrag bewertet (direkt per Kabel am Router).")
            if mode in config.RATED_MODES else
            tr("  Dieser Modus wird nicht gegen den Vertrag bewertet (z. B. WLAN- oder Repeater-Strecke)."),
        ]
    vpn = sum(bool(t["vpn"]) for t in tests)
    lines.append(tr("VPN bei Speedtests erkannt: {vpn} von {count} Messungen").format(vpn=vpn, count=len(tests)))
    if config.ACCESS_TYPE:
        lines.append(tr("Anschlussart laut Anschlussinhaber: {type} (vom Messrechner aus nicht nachweisbar).")
                     .format(type=config.ACCESS_TYPE))
    if any((c["link_speed"] or "").startswith("1 Gbit") for c in checks):
        lines.append(tr("Grenze des Messrechners: Eine 1-Gbit/s-Netzwerkkarte erreicht netto höchstens rund"
                        " 940 Mbit/s."))
    lines.append(tr("Nicht erfasst: andere Geräte und Anwendungen, die während einer Messung Daten übertragen."))
    return lines


def _metric_lines(metrics: dict, indent: str) -> list[str]:
    lines = []
    for target in stats.PING_TARGETS:
        m = metrics[target]
        name = f"{target_short(target):<19}"
        if not m["sent"]:
            lines.append(f"{indent}{name} " + tr("keine Rohmessungen vorhanden"))
            continue
        lines.append(f"{indent}{name} " + tr(
            "Verlust {loss} % ({lost}/{sent}), Median {median} ms, P95 {p95} ms, P99 {p99} ms, Jitter {jitter} ms"
        ).format(loss=fmt_number(m["loss_pct"], 2), lost=m["lost"], sent=m["sent"],
                 median=fmt_number(m["median"], 1), p95=fmt_number(m["p95"], 1),
                 p99=fmt_number(m["p99"], 1), jitter=fmt_number(m["jitter"], 2)))
    return lines


def _dns_line(db, start: float, end: float, indent: str) -> list[str]:
    lost, sent = db.dns_counts(start, end)
    if not sent:
        return []
    return [f"{indent}{tr('DNS-Auflösung'):<19} " + tr("{lost} von {sent} Prüfungen fehlgeschlagen = {pct} %")
            .format(lost=lost, sent=sent, pct=fmt_number(100 * lost / sent, 2))]


def criteria_lines(rated: list, direction: str, terms: dict) -> list[str]:
    """Kriterien der Bundesnetzagentur je Richtung; ohne hinterlegten Wert entfällt die Zeile."""
    levels = terms[direction]
    if not any(levels.values()):
        return []
    values = [t[f"{direction}_mbps"] for t in rated]
    result = contract.criteria(rated, direction, terms)
    lines = []
    if levels["min"] and levels["normal"]:
        lines.append(tr("    unter Mindestwert ({min:g}): {below_min} Messungen; unter Normalwert ({normal:g}):"
                        " {below_normal} Messungen").format(
            min=levels["min"], below_min=sum(v < levels["min"] for v in values),
            normal=levels["normal"], below_normal=sum(v < levels["normal"] for v in values)))
    if levels["max"]:
        lines.append(tr("    90 % des Maximums ({value:g}) erreicht an {reached} von {days} Messtagen").format(
            value=0.9 * levels["max"], reached=result["days_reaching_90_max"], days=result["days"]))
    if levels["normal"]:
        lines.append(tr("    Normalwert erreicht in {share:.0f} % der Messungen").format(
            share=result["share_normal"] * 100))
    if levels["min"]:
        lines.append(tr("    Mindestwert unterschritten an {below} von {days} Messtagen").format(
            below=result["days_below_min"], days=result["days"]))
    return lines


def _speed_lines(tests: list, terms: dict) -> list[str]:
    if not tests:
        return [tr("  Keine Speedtests im Zeitraum.")]
    good = [t for t in tests if t["ok"]]
    rated = [t for t in good if contract.comparable(t["mode"], t["medium"], t["vpn"])]
    lines = [tr("  {count} Messungen: {good} erfolgreich, {failed} fehlgeschlagen, {rated} gegen den Vertrag"
                " bewertbar (bewerteter Modus, LAN, ohne VPN)").format(
        count=len(tests), good=len(good), failed=len(tests) - len(good), rated=len(rated))]
    for direction, name in (("down", "Download"), ("up", "Upload")):
        if not rated:
            break
        values = [t[f"{direction}_mbps"] for t in rated]
        lines.append(tr("  {name}: min / Mittel / max = {low:.0f} / {mean:.0f} / {high:.0f} Mbit/s").format(
            name=name, low=min(values), mean=sum(values) / len(values), high=max(values)))
        lines += criteria_lines(rated, direction, terms)
    lines += ["", tr("  Einzelmessungen (Zeit | Download / Upload Mbit/s | Ergebnis | Medium, IP-Version)")]
    for t in tests:
        values = f"{t['down_mbps']:.1f} / {t['up_mbps']:.1f}" if t["ok"] else "– / –"
        lines.append(f"    {iso(t['ts'])} | {values} | {contract.status_text(t['status'])} |"
                     f" {t['medium'] or '–'}, {t['ip_version'] or '–'}")
        if t["ok"]:
            lines.append("      " + tr(
                "Idle-Ping {idle} ms, Jitter {jitter} ms, unter Last {down} / {up} ms, Paketverlust {loss} %,"
                " Server {server}").format(
                idle=fmt_number(t["ping_ms"], 1), jitter=fmt_number(t["jitter_ms"], 1),
                down=fmt_number(t["down_loaded_ms"]), up=fmt_number(t["up_loaded_ms"]),
                loss=fmt_number(t["packet_loss"], 1), server=t["server"] or "–"))
    return lines


def _connection_lines(terms: dict) -> list[str]:
    name = " ".join(part for part in (config.PROVIDER or tr("Internetanbieter"), config.TARIFF) if part)
    if config.ACCESS_TYPE:
        name += f" ({config.ACCESS_TYPE})"
    if config.ROUTER_MODEL:
        name += f", Router: {config.ROUTER_MODEL}"
    if not contract.has_terms(terms):
        return [name, tr("Keine Vertragsdatenraten hinterlegt (Einstellungen > Anbieter & Tarif).")]
    return [
        name, tr("Datenübertragungsraten in Mbit/s (Produktinformationsblatt):"),
        *(tr("  {name}: maximal {max:g}, normalerweise {normal:g}, minimal {min:g}").format(name=label, **terms[d])
          for d, label in (("down", "Download"), ("up", "Upload"))),
    ]


def early_timeout_warning(db, since: float, until: float, mode: str | None) -> str | None:
    last = db.early_timeouts_until(since, until, mode)
    if last is None:
        return None
    return tr("ACHTUNG: Messungen bis {time} stammen aus einer früheren NetMonitor-Version, deren Ping-Zeitlimit"
              " zu früh ablief. Paketverlust und Ausfälle aus dieser Zeit sind zu hoch und nicht belastbar.").format(
        time=fmt_time(last))


def span_text(since: float, until: float) -> str:
    days = (until - since) / 86400
    if days >= 1 and abs(days - round(days)) < 0.005:
        return tr("{days} Tage").format(days=round(days)) if round(days) != 1 else tr("1 Tag")
    if days >= 2:
        return tr("{days} Tage").format(days=fmt_number(days, 1))
    return fmt_duration(until - since)


def support_report(db, days: int = 7, now: float | None = None, terms: dict | None = None,
                   since: float | None = None, until: float | None = None, mode: str | None = None) -> str:
    now = now or time.time()
    terms = terms or config.CONTRACT
    until = now if until is None else until
    since = until - days * 86400 if since is None else since
    incidents = period_incidents(db, since, until, mode, now)
    tests = list(reversed(db.speedtests(since, until=until, mode=mode)))
    overview = db.sample_overview(since, until, mode)

    def duration(i):
        end = i["end_ts"] if i["end_ts"] is not None else now
        return max(0.0, end - i["start_ts"])

    def total_of(category):
        group = [i for i in incidents if i["category"] == category]
        return tr("{time} ({count} Vorfälle)").format(
            time=fmt_duration(sum(map(duration, group))), count=len(group))

    short = [i for i in incidents if i["category"] == "micro"]
    both = [i for i in short if note_is_both(i["note"])]
    measured = (tr("keine Messungen") if overview["first"] is None
                else tr("{a} bis {b}").format(a=iso(overview["first"]), b=iso(overview["last"])))

    lines = [
        tr("STÖRUNGSBERICHT INTERNETANSCHLUSS"),
        tr("Erstellt: {time}").format(time=iso(now)),
        tr("Berichtszeitraum: {a} bis {b} ({span})").format(a=iso(since), b=iso(until),
                                                           span=span_text(since, until)),
        tr("Verbindungsmodus: {mode}").format(mode=mode_name(mode)),
        tr("Messzeitraum (erste bis letzte Messung): {range}").format(range=measured),
        tr("Davon tatsächlich überwacht: {time}").format(time=fmt_duration(overview["seconds"])),
        tr("Davon eigene Speedtests (von der Störungsbewertung ausgenommen): {time}").format(
            time=fmt_duration(overview["loaded_seconds"])),
        *filter(None, [early_timeout_warning(db, since, until, mode)]),
        "",
        tr("1. ANSCHLUSS UND VERTRAGSWERTE"),
        *_connection_lines(terms),
        "",
        tr("2. SYSTEM UND MESSUMGEBUNG"),
        *_environment_lines(db, since, until, mode, tests),
        "",
        tr("3. MESSVERFAHREN UND BEGRIFFE"),
        tr("Alle {cycle:g} s je {pings} ICMP-Echo-Anfragen (RFC 792) an {router}, {wan} und {wan2};").format(
            cycle=config.CYCLE_SECONDS, pings=config.PINGS_PER_CYCLE, router=config.ROUTER_IP,
            wan=config.WAN_IP, wan2=config.WAN2_IP),
        tr("DNS-Abfrage beim DNS-Server {server} ({names} und Zufallsnamen).").format(
            server=config.dns_server(), names=", ".join(config.DNS_NAMES)),
        tr("Paketverlust: Round-Trip-Verlustquote im Sinne von RFC 6673; eine Anfrage gilt nach {ms} ms ohne"
           " Antwort als verloren.").format(ms=config.PING_TIMEOUT_MS),
        tr("WAN-Totalausfall: beide externen Ziele gleichzeitig zu 100 % ohne Antwort, Router erreichbar,"),
        tr("  in mindestens 2 aufeinanderfolgenden Messzyklen. Ende mit der ersten Antwort."),
        tr("Lokal-Abbruch: Router und beide externen Ziele ohne Antwort (ein Router, der nur Pings"),
        tr("  ignoriert, während das Internet erreichbar ist, zählt nicht)."),
        tr("Paketverlust / Degradierung (KEIN Ausfall): Pakete gehen teilweise verloren oder nur ein Ziel"),
        tr("  antwortet nicht. Einzelintervall: Messzyklus mit externem Verlust bei fehlerfreiem Router."),
        tr("  Anhaltend: ab {pct:g} % Verlust in den letzten 60 s bei beiden Zielen.").format(
            pct=LossTracker.OPEN_PCT),
        tr("Kennzahlen: Median, P95 und P99 (Nearest-Rank) der beantworteten Pings, Auflösung 1 ms."),
        tr("  Jitter: Schätzer aus RFC 3550 (6.4.1), angewandt auf aufeinanderfolgende Umlaufzeiten,"),
        tr("  Mittelwert über das Fenster; unter {count} Antworten nicht angegeben.").format(
            count=stats.JITTER_MIN_DIFFERENCES + 1),
        tr("Messzyklen während eigener Speedtests sind markiert und gehen in keine Bewertung ein."),
        "",
        tr("4. AUSFALL UND PAKETVERLUST IM ZEITRAUM"),
        tr("  WAN-Totalausfall:  {total}").format(total=total_of("wan")),
        tr("  Lokal-Abbruch:     {total}").format(total=total_of("local")),
        tr("  DNS-Ausfall:       {total}").format(total=total_of("dns")),
        tr("  Paketverlust-Einzelintervalle (kein Ausfall): {count}, zusammen {time}, davon {both} mit Verlust"
           " zu beiden Zielen").format(count=len(short), time=fmt_duration(sum(map(duration, short))),
                                       both=len(both)),
        "",
        tr("5. VORFÄLLE NACH URSACHE"),
    ]
    if not incidents:
        lines.append(tr("  Keine Vorfälle im Zeitraum."))
    modes = dict.fromkeys([*config.MODES, *(i["mode"] for i in incidents)])
    for category in CATEGORIES:
        for current in modes:
            group = [i for i in incidents if i["category"] == category and i["mode"] == current]
            if group:
                lines.append(f"  {cause(category)}")
                lines.append(tr("    [{mode}] {count} mal, gesamt {total}, längster {longest}").format(
                    mode=config.MODES[current], count=len(group), total=fmt_duration(sum(map(duration, group))),
                    longest=fmt_duration(max(map(duration, group)))))

    loss = db.loss_stats(since, until, mode)
    lines += ["", tr("6. KENNZAHLEN GESAMT (ohne eigene Speedtests)")]
    for current, label in config.MODES.items():
        if mode not in (None, current):
            continue
        metrics = metrics_of(db, since, until, current)
        if not has_samples(metrics):
            continue
        lines.append(f"  [{label}]")
        lines += _metric_lines(metrics, "    ")
        if (current, "dns") in loss:
            lost, sent = loss[current, "dns"]
            lines.append(f"    {tr('DNS-Auflösung'):<19} " + tr("{lost} von {sent} Prüfungen fehlgeschlagen = {pct} %")
                         .format(lost=lost, sent=sent, pct=fmt_number(100 * lost / sent, 2)))

    lines += ["", tr("7. STÖRUNGEN IM EINZELNEN"),
              tr("Vorfälle mit höchstens 60 s Abstand sind zu Blöcken zusammengefasst. Jeder Vorfall mit"),
              tr("eigenen Kennzahlen steht zusätzlich im CSV-Export (Tabelle der Störungen).")]
    for b in reversed(group_incidents(incidents, now)):
        detail = tr("Dauer {time}").format(time=fmt_duration(b["duration_s"]))
        if b["interruptions"]:
            detail += tr(", Totalausfall {time} ({count} mal)").format(
                time=fmt_duration(b["outage_s"]), count=b["interruptions"])
        else:
            detail += tr(", kein Totalausfall")
        if b["loss_intervals"]:
            detail += tr(", {count} Verlustintervalle").format(count=b["loss_intervals"])
        end = now if b["running"] else b["end_ts"]
        lines.append("")
        lines.append("  " + tr("{a} bis {b}").format(a=iso(b["start_ts"]), b=iso(None if b["running"] else end)))
        lines.append(f"  {b['cause']}")
        lines.append(f"    {detail} | {config.MODES[b['mode']]}")
        lines += _metric_lines(metrics_of(db, b["start_ts"], end), "    ")
        lines += _dns_line(db, b["start_ts"], end, "    ")
        # Einzelne Totalausfälle innerhalb eines Blocks zusätzlich mit eigenen Werten
        if len(b["incidents"]) > 1:
            for i in b["incidents"]:
                if CATEGORIES[i["category"]][1]:
                    stop = now if i["end_ts"] is None else i["end_ts"]
                    lines.append("    " + tr("Totalausfall {start}, {time}: {cause}").format(
                        start=iso(i["start_ts"]), time=fmt_duration(duration(i)), cause=cause(i["category"])))
                    lines += _metric_lines(metrics_of(db, i["start_ts"], stop), "      ")
    if not incidents:
        lines.append("  –")

    lines += [
        "", tr("8. DATENÜBERTRAGUNGSRATEN (Ookla Speedtest CLI, ORIENTIEREND)"),
        *_speed_lines(tests, terms),
        "",
        tr("9. EINORDNUNG NACH § 57 ABS. 4 TKG"),
        tr("Dieser Bericht ist eine private Dokumentation und KEIN Nachweis im Sinne von § 57 Abs. 4 TKG."),
        tr("Den Nachweis für Minderung oder außerordentliche Kündigung erbringt der Überwachungsmechanismus"),
        tr("der Bundesnetzagentur: die Desktop-App der Breitbandmessung (https://breitbandmessung.de),"),
        tr("Messung per LAN-Kabel. Nach Allgemeinverfügung Vfg. 99/2021 (Festnetz):"),
        tr("  30 Messungen an 3 Kalendertagen (je 10) innerhalb von höchstens 14 Tagen, zwischen den"),
        tr("  Messtagen mindestens ein Kalendertag Abstand, zwischen 5. und 6. Messung eines Tages"),
        tr("  mindestens 3 Stunden, sonst mindestens 5 Minuten."),
        tr("Eine erhebliche Abweichung liegt vor, wenn (1) nicht an mindestens 2 der 3 Messtage jeweils"),
        tr("einmal 90 % des Maximums erreicht werden, oder (2) die normalerweise zur Verfügung stehende"),
        tr("Rate nicht in 90 % der Messungen erreicht wird, oder (3) an mindestens 2 der 3 Messtage"),
        tr("jeweils einmal der Mindestwert unterschritten wird."),
        tr("Bei anhaltender Minderleistung sollte diese Messkampagne durchgeführt werden."),
    ]
    return "\n".join(lines) + "\n"
