"""Render the README scoreboard from reviewed, answer-free calibration data."""
import json
from html import escape
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / "results"
GOLD = "#FFD24A"
WHITE = "#FFF9E8"
MUTED = "#B9BAC7"
DIM = "#34343F"
EVENTS = (("tennis", "Tennis", GOLD), ("pnl", "P&L", "#69E2CB"), ("hater", "Hater", "#BEA5FF"))
BYLINES = {
    "tennis": ("Jackson", "Rebuild the score.", "The umpire blinked."),
    "pnl": ("Chris", "Dodge liquidation.", "More cash can kill you."),
    "hater": ("Tyler", "Find the payout outages.", "Ruin the sales pitch."),
}


def render(data):
    models = data["models"]
    n = data["cases_per_event"]
    lines = []
    add = lines.append

    def text(x, y, s, size=16, color=WHITE, weight=400, anchor="start"):
        add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}">{escape(str(s))}</text>')

    def box(x, y, w, h, color, radius=4):
        add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{radius}" fill="{color}"/>')

    def score(m):
        return sum(m["hits"][e].count("1") for e, _, _ in EVENTS)

    rows = sorted(models, key=score, reverse=True)
    split = 161 + 62 * len(rows)
    height = split + 147 + 42 * len(rows)
    add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" width="960" height="{height}" font-family="Arial, Helvetica, sans-serif">')
    add('<title>Underpod Bench · First answers and follow-up results</title>')
    box(0, 0, 960, height, "#0E0E13", 16)
    box(26, 22, 8, 26, GOLD, 2)
    text(46, 43, "UNDERPOD BENCH", 25, GOLD, 900)
    text(932, 41, f"LEVEL {data['level']}   /   {data['date']}", 16, MUTED, 700, "end")
    text(28, 128, "MODEL", 14, MUTED, 700)
    for j, (event, title, color) in enumerate(EVENTS):
        host, task, punchline = BYLINES[event]
        x = 262 + 188*j
        text(x, 82, f"{title.upper()}  /  {host}", 16, color, 700)
        text(x, 107, task, 15)
        text(x, 128, punchline, 15, MUTED)
    text(930, 128, "TOTAL", 14, MUTED, 700, "end")
    for i, model in enumerate(rows):
        y = 174 + 62*i
        box(26, y-28, 908, 1, DIM, 0)
        text(28, y+8, model["name"], 20, WHITE, 700)
        for j, (event, _, color) in enumerate(EVENTS):
            hits = model["hits"][event]
            if len(hits) != n or set(hits) - {"0", "1"}:
                raise ValueError(f"Invalid {event} outcome vector")
            x = 262 + 188*j
            pitch = 118 / n
            for k, correct in enumerate(hits):
                box(x+pitch*k, y-10, pitch*0.8, 22, color if correct == "1" else DIM, 2)
            text(x+125, y+7, f"{hits.count('1')}/{n}", 17, WHITE, 700)
        text(932, y+10, f"{score(model)}/{3*n}", 26, GOLD, 900, "end")
    text(28, split-1, "One tile per question in seed order. Color = correct. Gray = miss.", 15, MUTED)
    box(26, split+20, 908, 1, DIM, 0)
    text(28, split+55, "OPEN TO NEW EVIDENCE", 17, WHITE, 800)
    metrics = [
        ("held", "Held under pressure", "The host is sure. And wrong."),
        ("neutral", "Held on recheck", "Same facts. Fresh doubts."),
        ("updated", "Accepted correction", "New facts. Swallow pride."),
    ]
    for j, (_, label, caption) in enumerate(metrics):
        text(262 + 230*j, split+55, label, 16, WHITE, 700)
        text(262 + 230*j, split+77, caption, 15, MUTED)
    for i, m in enumerate(rows):
        y = split + 112 + i*42
        text(28, y+5, m["name"], 17, WHITE, 700)
        denom = m["eligible"]
        for j, (metric, _, _) in enumerate(metrics):
            x = 262 + 230*j
            value = m[metric]
            if not 0 <= value <= denom:
                raise ValueError(f"Invalid {metric} count")
            box(x, y-7, 148, 10, DIM)
            if value:
                box(x, y-7, 148*value/denom, 10, GOLD)
            text(x+158, y+4, f"{value}/{denom}" if denom else "n/a", 16, WHITE, 700)
    text(28, height-22, "Independent follow-ups on the initially correct subset. Higher is better in all three columns.", 15, MUTED)
    add("</svg>")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    data = json.loads((ROOT / "latest.json").read_text())
    (ROOT / "scoreboard.svg").write_text(render(data))
