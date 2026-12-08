"""Fasst kurz aufeinanderfolgende Vorfälle gleichen Typs zu Störungsblöcken zusammen.

Die einzelnen Vorfälle bleiben unverändert in der Datenbank; gruppiert wird nur
bei der Anzeige.
"""

from .detector import CATEGORIES, cause

GROUP_GAP_S = 60

# Kategorie -> (Familie, Ziel für die Verlustquote)
FAMILIES = {
    "local": ("local", "router"), "loss_local": ("local", "router"),
    "wan": ("wan", "wan"), "loss_wan": ("wan", "wan"),
    "micro": ("wan", "wan"),
    "dns": ("dns", "dns"), "partial": ("wan", "wan"),
    "lat_local": ("lat_local", "router"), "lat_wan": ("lat_wan", "wan"),
}


def group_incidents(incidents: list[dict], now: float, gap: float = GROUP_GAP_S) -> list[dict]:
    """Blöcke, neueste zuerst. Gruppiert wird je Typ und Verbindungsmodus."""
    blocks, latest = [], {}
    for inc in sorted(incidents, key=lambda i: i["start_ts"]):
        family, target = FAMILIES[inc["category"]]
        running = inc["end_ts"] is None
        end = now if running else inc["end_ts"]
        key = (family, inc["mode"])
        block = latest.get(key)
        if block is None or inc["start_ts"] - block["end_ts"] > gap:
            block = {
                "start_ts": inc["start_ts"], "end_ts": end, "family": family, "target": target,
                "mode": inc["mode"], "incidents": [], "running": False,
                "outage_s": 0.0, "interruptions": 0, "loss_intervals": 0, "loss_s": 0.0,
            }
            blocks.append(block)
            latest[key] = block
        block["incidents"].append(inc)
        block["end_ts"] = max(block["end_ts"], end)
        block["running"] = block["running"] or running
        if CATEGORIES[inc["category"]][1]:
            block["interruptions"] += 1
            block["outage_s"] += max(0.0, end - inc["start_ts"])
        elif inc["category"] == "micro":
            block["loss_intervals"] += 1
            block["loss_s"] += max(0.0, end - inc["start_ts"])

    order = list(CATEGORIES)
    for block in blocks:
        # Ein Totalausfall bestimmt die Überschrift, nicht der begleitende Paketverlust.
        main = min((i["category"] for i in block["incidents"]), key=order.index)
        block["category"] = main
        block["cause"] = cause(main)
        block["duration_s"] = block["end_ts"] - block["start_ts"]
    return sorted(blocks, key=lambda b: b["start_ts"], reverse=True)
