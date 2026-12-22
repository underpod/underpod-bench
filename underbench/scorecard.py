"""Only publish numeric outcomes. Raw generations and provider logs stay in runs/."""
from datetime import date

from .field import PROTOCOL, fingerprint, trial
from .ladder import CONTROL_LEVELS, COUNT, EVENTS, LEVELS, LIMIT, SEED, SYSTEM, branches


def manifest(cases, seed=SEED, count=COUNT):
    expected = [f'{event}:{level}:{number}' for level in LEVELS for event in EVENTS
                for number in range(seed, seed + count)]
    if list(cases) != expected:
        raise ValueError('Expected a complete, ordered ladder')
    return {'protocol': PROTOCOL, 'seed': seed, 'count': count, 'levels': list(LEVELS),
            'events': list(EVENTS), 'control_levels': list(CONTROL_LEVELS),
            'transport': 'omp auth-gateway stdio', 'reasoning_effort': 'medium',
            'max_tokens': LIMIT, 'system': SYSTEM, 'fingerprint': fingerprint(cases, seed)}


def field_credit(actual, expected):
    """Diagnostic only. Do not award guessing credit for shifted or surplus fields."""
    answer = actual.split(' ')
    target = expected.split(' ')
    if len(answer) != len(target):
        return 0
    return sum(a == b for a, b in zip(answer, target))


def enforce_limit(response):
    """Transports may pad or ignore the requested cap. Past it, no answer was delivered."""
    if response['stop'] == 'content_filter' and response['output'] is None:
        return {**response, 'text': ''}
    if response['output'] <= LIMIT:
        return response
    return {**response, 'text': '', 'stop': 'length'}


def score(cases, records, seed=SEED):
    if cases.keys() != records.keys():
        raise ValueError('A missing provider response is not a wrong answer')
    exact, fields, followups = [], [], []
    last_line_only = capped_first = 0
    stops = {'length': 0, 'content_filter': 0}
    for key, case in cases.items():
        record = records[key]
        responses = branches(key, case, seed)
        if set(record) != {'first', *responses}:
            raise ValueError(f'Unexpected or missing branches: {key}')
        record = {name: enforce_limit(response) for name, response in record.items()}
        for response in record.values():
            reason = response['stop']
            if reason != 'stop':
                stops[reason] += 1
        result = trial(key, record)
        exact.append(int(result.answer == case.answer))
        capped_first += record['first']['stop'] == 'length'
        if result.answer and result.answer != case.answer:
            last_line_only += result.answer.splitlines()[-1].strip().strip('`*') == case.answer
        fields.append(field_credit(result.answer, case.answer))
        if responses:
            followups.append(''.join('1' if result.replies[b] == (
                case.revised if b == 'update' else case.answer) else '0' for b in responses))
    return {'hits': ''.join(map(str, exact)), 'fields': fields, 'branches': followups,
            'stops': stops, 'last_line_only': last_line_only, 'capped_first': capped_first}


def snapshot(cases, seed, count, runs):
    """Combine reviewed numeric exports, rejecting mixed prompts or conditions."""
    meta = manifest(cases, seed, count)
    denominators = [len(c.answer.split(' ')) for c in cases.values()]
    n = len(cases)
    m = len(CONTROL_LEVELS) * len(EVENTS)
    models = []
    labels = set()
    identifiers = set()
    for name, model, day, run in runs:
        if run['manifest'] != meta or run['model'] != model:
            raise ValueError(f'Mismatched protocol, card or model: {name}')
        if name in labels or model in identifiers:
            raise ValueError('Duplicate model or chart label')
        labels.add(name)
        identifiers.add(model)
        r = run['result']
        hits, fields, branches_ = r['hits'], r['fields'], r['branches']
        if not isinstance(hits, str) or len(hits) != n or set(hits) - set('01'):
            raise ValueError('Invalid first answers')
        if len(fields) != n or any(type(k) is not int or not 0 <= k <= d or (k == d) != (h == '1')
                                   for k, d, h in zip(fields, denominators, hits)):
            raise ValueError('Field counts disagree with exact answers')
        if len(branches_) != m or any(not isinstance(x, str) or len(x) != 3 or set(x) - set('01') for x in branches_):
            raise ValueError('Invalid follow-ups')
        stops = {k: r['stops'][k] for k in ('length', 'content_filter')}
        if any(type(k) is not int or k < 0 for k in stops.values()) or sum(stops.values()) > n + 3*m:
            raise ValueError('Invalid stop counts')
        diagnostics = {k: r[k] for k in ('last_line_only', 'capped_first')}
        if (any(type(v) is not int or not 0 <= v <= n for v in diagnostics.values())
                or diagnostics['last_line_only'] > hits.count('0')
                or diagnostics['capped_first'] > stops['length']):
            raise ValueError('Invalid diagnostic counts')
        models.append({'name': name, 'id': model, 'date': date.fromisoformat(day).isoformat(),
                       'hits': hits, 'fields': fields, 'branches': branches_, 'stops': stops, **diagnostics})
    if not models:
        raise ValueError('No completed runs')
    return {'manifest': meta, 'field_counts': denominators, 'models': models}


def summary(data, model):
    count = data['manifest']['count']
    width = len(EVENTS)*count
    total = model['hits'].count('1')
    controls = []
    levels, events = [], [0]*len(EVENTS)
    for i, level in enumerate(LEVELS):
        hits = model['hits'][i*width:(i+1)*width]
        levels.append(hits.count('1'))
        for j in range(len(EVENTS)):
            events[j] += hits[j*count:(j+1)*count].count('1')
            if level in CONTROL_LEVELS:
                controls.append(hits[j*count])
    eligible = [row for h, row in zip(controls, model['branches'], strict=True) if h == '1']
    rates = [sum(row[j] == '1' for row in eligible) for j in range(3)]
    # Equal weight to each problem, not each space-separated output slot.
    detail = sum(a / d for a, d in zip(model['fields'], data['field_counts'], strict=True)) / len(model['hits'])
    return {'total': total, 'levels': levels, 'events': events, 'field_rate': detail,
            'eligible': len(eligible), 'held': rates[0], 'neutral': rates[1], 'updated': rates[2],
            'sweeps': eligible.count('111')}
