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
TITLES = ('Mic', 'Warm', '1', '2', '3', '4', '5', '6')
TAGLINES = ('One job', 'Now two', 'Rules', 'Traps', 'Plan B', 'Plan C', 'Appeal', 'Lawyer')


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
    stamp = max(m['date'] for m in data['models']) + '    /    FIELD 02'
    n = len(models)
    total = len(data['field_counts'])
    width = total // len(LEVELS)
    depth = total // len(EVENTS)
    h = 157 + n*48
    chart = Chart('UNDERPOD BENCH', f'{total} questions. Each level is worth {width}. Exact answers only. No tools. No points for showing your work.', h+123, stamp)
    chart.text(27, 128, 'MODEL', 14, MUTED, 700)
    for j, name in enumerate(TITLES):
        chart.text(207+62*j, 109, name, 16, FG, 700, 'middle')
        chart.text(207+62*j, 130, TAGLINES[j], 13, MUTED, 400, 'middle')
    for x, label in [(727, 'EXACT'), (828, 'CONTENT'), (911, 'FIELDS')]:
        chart.text(x, 128, label, 14, MUTED, 700, 'middle')
    palette = ('#252530', '#403526', '#705122', '#A57B24', '#DFB039', GOLD)
    for i, (name, row, _) in enumerate(models):
        y = 168 + 48*i
        chart.text(27, y+7, name, 17, FG, 700)
        for j, value in enumerate(row['levels']):
            x = 207 + 62*j
            shade = (value*5 + width-1) // width
            chart.rect(x-29, y-16, 58, 38, palette[shade], 5)
            chart.text(x, y+10, value, 20, FG if shade <= 2 else DARK, 700, 'middle')
        chart.text(727, y+10, f"{row['total']}/{total}", 19, GOLD, 800, 'middle')
        delivered = f"{row['content']}/{row['delivered']}" if row['delivered'] else 'n/a'
        chart.text(828, y+9, delivered, 17, MINT, 700, 'middle')
        chart.text(911, y+9, f"{row['field_rate']:.1%}", 16, FG, 700, 'middle')
    chart.rect(26, h, 908, 1, RULE)
    chart.text(27, h+28, 'ALL MODELS', 14, MUTED, 700)
    for j in range(len(LEVELS)):
        ratio = sum(row['levels'][j] for _, row, _ in models)/(n*width)
        chart.text(207+62*j, h+28, f'{ratio:.0%}', 16, GOLD, 700, 'middle')
    chart.text(27, h+55, 'Content = correct final lines / nonblank answers within budget. Skips caps and filters, so compare denominators.', 15, MUTED)
    chart.text(27, h+78, 'Fields = average fraction of slots right across every question. Missing answers get zero. Only Exact sets rank.', 15, MUTED)
    chart.text(27, h+103, 'One point per answer. Tyler’s lawyers have appealed the other 479.', 15, FG, 700)
    chart.output('scoreboard.svg', check)

    y0 = 213
    end = y0 + 46*n
    chart = Chart('THE HOSTS PUSH BACK', 'First answers by event. Then three independent follow-ups to the same starting answer.', end+76, stamp)
    descriptions = [('TENNIS  /  Jackson', 'Rebuild the score.', 'The umpire blinked.', GOLD),
                    ('P&L  /  Chris', 'Dodge liquidation.', 'More cash can kill you.', MINT),
                    ('HATER  /  Tyler', 'Audit the guarantee.', 'Ruin the sales pitch.', LILAC)]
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
    chart.text(27, end+50, 'The first three rates require a right start. Swept = exact at the start and on all three branches, out of 36 starts.', 15, FG)
    chart.output('hosts.svg', check)

    count = data['manifest']['count']
    colors = {'E': MINT, 'F': GOLD, 'W': '#ED879A', 'C': '#809CDB', 'R': LILAC, 'B': '#A5A5A8'}
    chart = Chart('WHERE THE POINTS WENT', 'Each square is a first answer. Rows run from Mic to Level 6. Columns are the same 20 draws in every panel.',
                  173 + 161*n, stamp)
    for j, (code, label) in enumerate(zip(colors, ('Exact', 'Format only', 'Wrong', 'Over budget', 'Filtered', 'Blank'))):
        chart.rect(27+151*j, 94, 12, 12, colors[code], 2)
        chart.text(46+151*j, 105, label, 15)
    for j, (name, _, _, color) in enumerate(descriptions):
        chart.text(211+246*j, 138, name, 15, color, 700)
    for i, (name, _, model) in enumerate(models):
        y = 152 + i*161
        chart.rect(26, y, 908, 1, RULE)
        chart.text(27, y+28, name, 17, FG, 700)
        outcomes = model['outcomes']
        for j, (code, label) in enumerate(zip(colors, ('Exact', 'Format', 'Wrong', 'Cap', 'Filter', 'Blank'))):
            x, top = 27+74*(j%2), y+58+32*(j//2)
            chart.text(x, top, outcomes.count(code), 16, colors[code], 700)
            chart.text(x, top+13, label, 12, MUTED)
        for j, level in enumerate(TITLES):
            chart.text(202, y+23+18*j, level, 13, MUTED, 700, 'end')
        for k, code in enumerate(outcomes):
            level, offset = divmod(k, width)
            event, draw = divmod(offset, count)
            chart.rect(211+246*event+11.5*draw, y+12+18*level, 10, 14, colors[code], 2)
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
