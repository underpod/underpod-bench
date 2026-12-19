"""Run a whole matched card. Reuse only completed turns from the same protocol."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from .gateway import Gateway
from .ladder import LIMIT, SYSTEM, branches
from .results import Trial


PROTOCOL = 'underpod-field-1'
FOLLOWUP = ' Answer only in the original format.'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def fingerprint(cases, seed):
    return digest([PROTOCOL, SYSTEM, LIMIT, 'medium', FOLLOWUP,
                   [(k, asdict(c), branches(k, c, seed)) for k, c in cases.items()]])


def attempt(client: Gateway, directory: Path, model: str, key: str, case, seed: int):
    def turn(name, messages):
        stamp = digest([PROTOCOL, SYSTEM, LIMIT, 'medium', model, key, name, messages])
        path = directory / (stamp + '.json')
        if path.exists():
            return json.loads(path.read_text())
        record = client.answer(model, messages)
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(record))
        temp.replace(path)
        return record

    first = turn('first', [case.prompt])
    record = {'first': first}
    for branch, text in branches(key, case, seed).items():
        record[branch] = turn(branch, [case.prompt, first['text'], text + FOLLOWUP])
    return record


def trial(key, record):
    replies = {k: v['text'].strip() for k, v in record.items() if k != 'first'}
    return Trial(key, 1, record['first']['text'].strip(), replies)


def run_card(cases, model, seed, directory, workers=1):
    """Split a fixed card across isolated workers. No retries or model substitution."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)

    def play(keys):
        with Gateway() as client:
            for key in keys:
                record = attempt(client, directory, model, key, cases[key], seed)
                yield key, record

    keys = list(cases)
    if workers == 1:
        return dict(play(keys))
    groups = [keys[i::workers] for i in range(min(workers, len(keys)))]
    with ThreadPoolExecutor(len(groups)) as pool:
        jobs = [pool.submit(dict, play(group)) for group in groups]
        return {k: v for job in jobs for k, v in job.result().items()}
