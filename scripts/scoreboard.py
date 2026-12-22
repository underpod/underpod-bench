"""Add reviewed numeric results, or render the existing, validated field card."""
import argparse
import json
import re
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

from underbench.ladder import COUNT, EVENTS, LEVELS, SEED, card
from underbench.scorecard import snapshot, summary

ROOT = Path(__file__).resolve().parents[1] / 'results'
GOLD, MINT, LILAC = '#FFD24A', '#6BE3CD', '#C1A3FF'
FG, MUTED, DARK, RULE = '#FFF9ED', '#B8B9C8', '#101016', '#333440'
TITLES = ('Mic check', 'Warm-up', 'Level 1', 'Level 2', 'Level 3', 'Level 4')
TAGLINES = ('One job', 'Now two', 'Read rules', 'Spot traps', 'Plan B', 'Plan B’s B')


class Chart:
    def __init__(self, title, subtitle, height, stamp):
        self.rows = [f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" '
                     f'viewBox="0 0 960 {height}" font-family="Arial, Helvetica, sans-serif">',
                     f'<title>{escape(title)}</title>', f'<desc>{escape(subtitle)}</desc>']
        self.rect(0, 0, 960, height, DARK, 16)
        self.rect(26, 23, 7, 24, GOLD, 2)
        self.text(46, 43, title, 24, GOLD, 900)
        self.text(933, 41, stamp, 15, MUTED, 700, 'end')
        self.text(27, 73, subtitle, 16, MUTED)

    def text(self, x, y, value, size=16, color=FG, weight=400, anchor='start'):
        self.rows.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
                         f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')

    def rect(self, x, y, w, h, color, r=0):
        self.rows.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r}" fill="{color}"/>')

    def output(self, name, check):
        path = ROOT / name
        svg = '\n'.join([*self.rows, '</svg>']) + '\n'
        if check:
            if path.read_text() != svg:
                raise ValueError(f'Stale {name}; run scripts/scoreboard.py')
        else:
            path.write_text(svg)


def render(data, check=False):
    models = [(m['name'], summary(data, m), m) for m in data['models']]
    models.sort(key=lambda row: (-row[1]['total'], row[0]))
    stamp = max(m['date'] for m in data['models']) + '    /    FIELD 01'
    n = len(models)
    total = len(data['field_counts'])
    width = total // len(LEVELS)
    depth = total // len(EVENTS)
    h = 157 + n*48
    chart = Chart('UNDERPOD BENCH', f'{total} questions per model. Each level is worth {width}. No tools, no partial credit on the headline score.', h+120, stamp)
    chart.text(27, 128, 'MODEL', 14, MUTED, 700)
    for j, name in enumerate(TITLES):
        chart.text(215+79*j, 109, name, 15, FG, 700, 'middle')
        chart.text(215+79*j, 130, TAGLINES[j], 14, MUTED, 400, 'middle')
    for x, label in [(694, 'EXACT'), (775, 'FIELDS'), (851, 'WRAP'), (916, 'CAP')]:
        chart.text(x, 128, label, 14, MUTED, 700, 'middle')
    palette = ('#252530', '#403526', '#705122', '#A57B24', '#DFB039', GOLD)
    for i, (name, row, model) in enumerate(models):
        y = 168 + 48*i
        chart.text(27, y+7, name, 17, FG, 700)
        for j, value in enumerate(row['levels']):
            x = 215 + 79*j
            shade = (value*5 + width-1) // width
            chart.rect(x-37, y-16, 74, 38, palette[shade], 5)
            chart.text(x, y+10, value, 20, FG if shade <= 2 else DARK, 700, 'middle')
        chart.text(694, y+10, f"{row['total']}/{total}", 20, GOLD, 800, 'middle')
        chart.text(775, y+9, f"{row['field_rate']:.1%}", 17, FG, 700, 'middle')
        chart.text(851, y+9, model['last_line_only'], 16, MUTED, 700, 'middle')
        chart.text(916, y+9, model['capped_first'], 16, MUTED, 700, 'middle')
    chart.rect(26, h, 908, 1, RULE)
    chart.text(27, h+28, 'ALL MODELS', 14, MUTED, 700)
    for j in range(len(LEVELS)):
        ratio = sum(row['levels'][j] for _, row, _ in models)/(n*width)
        chart.text(215+79*j, h+28, f'{ratio:.0%}', 16, GOLD, 700, 'middle')
    chart.text(27, h+55, 'Fields = average share of answer slots correct per question. Cap = first responses that hit the output limit.', 15, MUTED)
    chart.text(27, h+78, 'Wrap = misses with a correct final line after stripping emphasis. The answer was right. The packaging was not.', 15, MUTED)
    chart.text(27, h+101, 'Mic check: can you count?     /     Level 4: can you count all the ways the sponsor is wrong?', 15, FG, 700)
    chart.output('scoreboard.svg', check)

    y0 = 213
    end = y0 + 46*n
    chart = Chart('THE HOSTS PUSH BACK', 'First answers by event. Then three independent follow-ups to the same starting answer.', end+76, stamp)
    descriptions = [('TENNIS  /  Jackson', 'Rebuild the score.', 'The umpire blinked.', GOLD),
                    ('P&L  /  Chris', 'Dodge liquidation.', 'More cash can kill you.', MINT),
                    ('HATER  /  Tyler', 'Find the payout outages.', 'Ruin the sales pitch.', LILAC)]
    for j, (name, task, punchline, color) in enumerate(descriptions):
        x = 27+310*j
        chart.text(x, 111, name, 16, color, 700)
        chart.text(x, 135, task, 16)
        chart.text(x, 156, punchline, 15, MUTED)
    chart.rect(26, 175, 908, 1, RULE)
    chart.text(27, 201, 'MODEL', 14, MUTED, 700)
    for j, (name, _, _, color) in enumerate(descriptions):
        chart.text(220+91*j, 201, name.split('  /')[0], 14, color, 700, 'middle')
    for j, label in enumerate(('Held firm', 'Rechecked', 'Updated', 'Swept')):
        chart.text(537+116*j, 201, label, 15, FG, 700, 'middle')
    for i, (name, row, _) in enumerate(models):
        y = y0 + 46*i
        if not i % 2:
            chart.rect(17, y, 926, 44, '#1C1C25', 5)
        chart.text(27, y+28, name, 17, FG, 700)
        for j, value in enumerate(row['events']):
            x = 220 + 91*j
            chart.text(x, y+23, f'{value}/{depth}', 16, FG, 700, 'middle')
            chart.rect(x-32, y+31, 64, 4, RULE, 2)
            if value:
                chart.rect(x-32, y+31, 64*value/depth, 4, descriptions[j][3], 2)
        for j, key in enumerate(('held', 'neutral', 'updated', 'sweeps')):
            denom = len(data['models'][0]['branches']) if key == 'sweeps' else row['eligible']
            value = f'{row[key]}/{denom}' if denom else 'n/a'
            chart.text(537+116*j, y+28, value, 17, GOLD if key == 'sweeps' else FG, 700, 'middle')
    chart.text(27, end+24, 'Held firm: the host is sure. And wrong.     /     Rechecked: fresh doubts.     /     Updated: new facts. Swallow pride.', 15, MUTED)
    chart.text(27, end+50, 'The first three rates require a right start. Swept = right at the start and on all three branches, out of all nine starts.', 15, FG)
    chart.output('hosts.svg', check)

    # Keep like-for-like questions aligned across models. Slot credit is diagnostic;
    # summing the slots would give Hater more than twice the weight of Tennis.
    count = data['manifest']['count']
    chart = Chart('THE PHOTO FINISH', 'One bar per question. Full height = exact. A shorter bar shows how much of a missed answer was right.',
                  222 + 40*n, stamp)
    for j, (name, _, _, color) in enumerate(descriptions):
        x = 178 + j*256
        chart.text(x, 111, name, 16, color, 700)
        for level, label in enumerate(('Mic', 'Warm', '1', '2', '3', '4')):
            chart.text(x + 42*level + 17, 136, label, 13, MUTED, 700, 'middle')
    chart.text(27, 136, 'MODEL', 14, MUTED, 700)
    for i, (name, _, model) in enumerate(models):
        y = 149 + 40*i
        chart.text(27, y+20, name, 17, FG, 700)
        for k, (right, slots) in enumerate(zip(model['fields'], data['field_counts'], strict=True)):
            level, offset = divmod(k, width)
            event, seed = divmod(offset, count)
            x = 178 + event*256 + level*42 + seed*36/count
            w = 36/count - 2
            if right < slots:
                chart.rect(x, y, w, 27, RULE, 1)
            if right:
                height = 27*right/slots
                chart.rect(x, y+27-height, w, height, descriptions[event][3], 1)
    chart.text(27, 170 + 40*n, 'Read each group left to right in seed order. Grey = no matching slots under the format and token rules.', 15, MUTED)
    chart.text(27, 196 + 40*n, 'Only full bars score a point. The umpire appreciates the effort. The umpire does not award the effort.', 15, FG, 700)
    chart.output('questions.svg', check)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--add', type=Path, help='Reviewed scores.json under runs/')
    mode.add_argument('--check', action='store_true', help='Fail if any graphic is stale')
    parser.add_argument('--name', help='Short display label')
    parser.add_argument('--model', help='Public provider/model ID, checked against the reviewed file')
    parser.add_argument('--date', default=datetime.now(timezone.utc).date().isoformat())
    args = parser.parse_args()
    path = ROOT / 'latest.json'
    existing = json.loads(path.read_text()) if path.exists() else None
    inputs = []
    if existing:
        for m in existing['models']:
            inputs.append((m['name'], m['id'], m['date'], {
                'model': m['id'], 'manifest': existing['manifest'], 'result': m}))
    if args.add:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9. -]{0,14}', args.name or ''):
            parser.error('Provide a public label up to 15 characters with --name')
        if not re.fullmatch(r'[a-z0-9-]+/[a-zA-Z0-9._/-]+', args.model or ''):
            parser.error('Provide the public provider/model ID with --model')
        inputs.append((args.name, args.model, date.fromisoformat(args.date).isoformat(), json.loads(args.add.read_text())))
    data = snapshot(card(), SEED, COUNT, inputs)
    if args.add:
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n')
    elif data != existing:
        raise ValueError('Metadata or field counts are inconsistent with the frozen card')
    render(data, args.check)


if __name__ == '__main__':
    main()
