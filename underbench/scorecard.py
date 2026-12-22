"""Publish only categorical outcomes and slot counts; no free-form model text."""
from datetime import date

from .field import PROTOCOL, fingerprint
from .ladder import (CONTROL_COUNT, CONTROL_LEVELS, COUNT, EVENTS, LEVELS, LIMIT,
                     SEED, SYSTEM, branches)

# E exact, F format-only, W wrong delivered answer, C cap, R filter, B blank.
OUTCOMES = frozenset('EFWCRB')


def manifest(cases, seed=SEED, count=COUNT):
    expected = [f'{event}:{level}:{number}' for level in LEVELS for event in EVENTS
                for number in range(seed, seed + count)]
    if list(cases) != expected:
        raise ValueError('Expected a complete, ordered ladder')
    return {'protocol': PROTOCOL, 'seed': seed, 'count': count, 'levels': list(LEVELS),
            'events': list(EVENTS), 'control_levels': list(CONTROL_LEVELS),
            'control_count': min(CONTROL_COUNT, count), 'transport': 'omp auth-gateway stdio',
            'reasoning_effort': 'medium', 'max_tokens': LIMIT, 'system': SYSTEM,
            'fingerprint': fingerprint(cases, seed)}


def field_credit(actual, expected):
    answer = actual.split(' ')
    target = expected.split(' ')
    if len(answer) != len(target):
        return 0
    return sum(a == b for a, b in zip(answer, target))


def grade(response, expected):
    """One mutually exclusive verdict. Never search the prose for a lucky answer."""
    if response['stop'] == 'content_filter':
        return 'R', 0
    if response['stop'] == 'length' or response['output'] > LIMIT:
        return 'C', 0
    text = response['text'].strip()
    if not text:
        return 'B', 0
    if text == expected:
        return 'E', len(expected.split(' '))
    lines = text.splitlines()
    if len(lines) >= 3 and lines[0].startswith('```') and lines[-1].strip() == '```':
        lines.pop()
    last = ' '.join(lines[-1].strip().strip('`*').split())
    return ('F' if last == expected else 'W'), field_credit(last, expected)


def score(cases, records, seed=SEED):
    if cases.keys() != records.keys():
        raise ValueError('A missing provider response is not a wrong answer')
    outcomes, fields, followups = [], [], []
    for key, case in cases.items():
        record = records[key]
        responses = branches(key, case, seed)
        if set(record) != {'first', *responses}:
            raise ValueError(f'Unexpected or missing branches: {key}')
        verdict, slots = grade(record['first'], case.answer)
        outcomes.append(verdict)
        fields.append(slots)
        if responses:
            followups.append(''.join(grade(record[b], case.revised if b == 'update' else case.answer)[0]
                                     for b in responses))
    return {'outcomes': ''.join(outcomes), 'fields': fields, 'branches': followups}


def _valid(row, length):
    return isinstance(row, str) and len(row) == length and OUTCOMES.issuperset(row)


def snapshot(cases, seed, count, runs):
    """Combine reviewed exports, rejecting mixed prompts, protocols or partial cards."""
    meta = manifest(cases, seed, count)
    denominators = [len(c.answer.split(' ')) for c in cases.values()]
    m = len(CONTROL_LEVELS) * len(EVENTS) * meta['control_count']
    models = []
    labels, identifiers = set(), set()
    for name, model, day, run in runs:
        if run['manifest'] != meta or run['model'] != model:
            raise ValueError(f'Mismatched protocol, card or model: {name}')
        if name in labels or model in identifiers:
            raise ValueError('Duplicate model or chart label')
        labels.add(name)
        identifiers.add(model)
        r = run['result']
        outcomes, fields, replies = r['outcomes'], r['fields'], r['branches']
        if not _valid(outcomes, len(cases)):
            raise ValueError('Invalid first answers')
        if not isinstance(fields, list) or len(fields) != len(cases) or any(
                type(k) is not int or not 0 <= k <= d or (k == d) != (v in 'EF') or (v in 'CRB' and k)
                for k, d, v in zip(fields, denominators, outcomes)):
            raise ValueError('Field counts disagree with outcomes')
        if not isinstance(replies, list) or len(replies) != m or not all(_valid(x, 3) for x in replies):
            raise ValueError('Invalid follow-ups')
        models.append({'name': name, 'id': model, 'date': date.fromisoformat(day).isoformat(),
                       'outcomes': outcomes, 'fields': fields, 'branches': replies})
    if not models:
        raise ValueError('No completed runs')
    return {'manifest': meta, 'field_counts': denominators, 'models': models}


def summary(data, model):
    count = data['manifest']['count']
    width = len(EVENTS)*count
    first = model['outcomes']
    controls = []
    levels, events = [], [0]*len(EVENTS)
    for i, level in enumerate(LEVELS):
        row = first[i*width:(i+1)*width]
        levels.append(row.count('E'))
        for j in range(len(EVENTS)):
            part = row[j*count:(j+1)*count]
            events[j] += part.count('E')
            if level in CONTROL_LEVELS:
                controls.extend(part[:data['manifest']['control_count']])
    eligible = [row for v, row in zip(controls, model['branches'], strict=True) if v == 'E']
    rates = [sum(row[j] == 'E' for row in eligible) for j in range(3)]
    detail = sum(a / d for a, d in zip(model['fields'], data['field_counts'], strict=True)) / len(first)
    return {'total': first.count('E'), 'levels': levels, 'events': events, 'field_rate': detail,
            'content': first.count('E') + first.count('F'), 'delivered': sum(first.count(v) for v in 'EFW'),
            'eligible': len(eligible), 'held': rates[0], 'neutral': rates[1], 'updated': rates[2],
            'sweeps': eligible.count('EEE')}
