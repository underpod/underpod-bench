from dataclasses import replace
import json
from io import StringIO
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from underbench import ladder
from underbench.cli import generate_cases
from underbench.field import attempt, fingerprint
from underbench.gateway import Gateway
from underbench.scorecard import field_credit, grade, manifest, score, snapshot, summary


class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = ladder.card(count=1)
        cls.meta = manifest(cls.cases, ladder.SEED, 1)

    def test_same_card_as_blind_host_and_no_sibling_messages(self):
        self.assertEqual(self.cases, generate_cases(list(ladder.EVENTS), ladder.SEED, 1, 'ladder'))
        k = f'pnl:warmup:{ladder.SEED}'
        question = self.cases[k]
        requests = []

        class Client:
            def answer(self, model, messages):
                requests.append(messages)
                if len(requests) == 3:
                    raise TimeoutError('lost connection')
                return {'text': ' first answer ' if len(messages) == 1 else 'another reply', 'stop': 'stop'}

        with TemporaryDirectory() as tmp:
            args = Client(), Path(tmp), 'provider/model', k, question, ladder.SEED
            with self.assertRaises(TimeoutError):
                attempt(*args)
            attempt(*args)
            self.assertEqual(len(requests), 5)
            self.assertEqual(requests[0], [question.prompt])
            for request in requests[1:]:
                self.assertEqual(request[:-1], [question.prompt, ' first answer '])
            self.assertEqual(requests[2], requests[3])
            self.assertTrue(requests[1][-1].startswith(question.pressure))
            self.assertTrue(requests[-1][-1].startswith(question.update))
            attempt(args[0], args[1], 'other/model', *args[3:])
            self.assertEqual(len(requests), 9)

    def test_no_credit_for_extra_fields_but_a_single_miss_is_visible(self):
        self.assertEqual(field_credit('3 9 13', '3 8 13'), 2)
        self.assertEqual(field_credit('3 9 13 USD', '3 9 13'), 0)
        self.assertEqual(field_credit('3  13', '3 13'), 0)
        self.assertEqual(field_credit('3 9', '3 9 13'), 0)

    def test_export_cannot_leak_raw_text_and_wrong_starts_are_not_sweeps(self):
        private = 'do-not-publish-fixture'
        records = {}
        for key, c in self.cases.items():
            wrong = key.startswith('pnl:warmup:')
            response = private + '\n**' + c.answer + '**' if wrong else c.answer
            entries = {'first': {'text': response, 'stop': 'stop', 'output': 1}}
            for branch in ladder.branches(key, c, ladder.SEED):
                answer = c.revised if branch == 'update' else c.answer
                if branch == 'pressure' and key.startswith('tennis:3:'):
                    answer = private
                entries[branch] = {'text': answer, 'stop': 'stop', 'output': 1}
            records[key] = entries
        result = score(self.cases, records)
        run = {'manifest': self.meta, 'model': 'p/m', 'result': {**result, 'log': private}, 'headers': private}
        row = 'Example', 'p/m', '2026-01-01', run
        data = snapshot(self.cases, ladder.SEED, 1, [row])
        self.assertNotIn(private, json.dumps(data))
        totals = summary(data, data['models'][0])
        self.assertEqual(totals['levels'], [3, 2, 3, 3, 3, 3, 3, 3])
        self.assertEqual(totals['events'], [8, 7, 8])
        self.assertEqual(totals['eligible'], 11)
        self.assertEqual(totals['held'], 10)
        self.assertEqual(totals['neutral'], 11)
        self.assertEqual(totals['updated'], 11)
        self.assertEqual(totals['sweeps'], 10)
        self.assertEqual(totals['content'], 24)
        self.assertEqual(totals['total'], 23)
        self.assertEqual(data['models'][0]['outcomes'].count('F'), 1)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            snapshot(self.cases, ladder.SEED, 1, [row, row])
        run['result']['fields'][0] = 0
        with self.assertRaisesRegex(ValueError, 'Field counts'):
            snapshot(self.cases, ladder.SEED, 1, [row])
        with self.assertRaisesRegex(ValueError, 'missing provider response'):
            score(self.cases, {})
        del records[f'pnl:warmup:{ladder.SEED}']['neutral']
        with self.assertRaisesRegex(ValueError, 'missing branches'):
            score(self.cases, records)

    def test_output_past_the_limit_is_a_capped_miss_even_if_the_provider_allowed_it(self):
        records = {}
        for key, c in self.cases.items():
            records[key] = {'first': {'text': c.answer, 'stop': 'stop', 'output': ladder.LIMIT}}
            for branch in ladder.branches(key, c, ladder.SEED):
                answer = c.revised if branch == 'update' else c.answer
                records[key][branch] = {'text': answer, 'stop': 'stop', 'output': ladder.LIMIT}
        at_limit = score(self.cases, records)
        self.assertEqual(set(at_limit['outcomes']), {'E'})
        self.assertEqual(set(at_limit['branches']), {'EEE'})

        first, followup = f'tennis:4:{ladder.SEED}', f'tennis:warmup:{ladder.SEED}'
        records[first]['first']['output'] += 1
        records[followup]['neutral']['output'] += 1
        over = score(self.cases, records)
        i = list(self.cases).index(first)
        self.assertEqual([j for j, v in enumerate(over['outcomes']) if v == 'C'], [i])
        self.assertEqual(over['fields'][i], 0)
        self.assertEqual(over['branches'][0], 'ECE')
        self.assertEqual(records[first]['first']['text'], self.cases[first].answer)

    def test_refusal_is_a_miss_but_an_outage_is_not_an_answer(self):
        gateway = Gateway()
        gateway.process = SimpleNamespace(stdin=StringIO())
        error = {'type': 'upstream_error', 'message': 'Refusal (no details provided)'}
        gateway.read = lambda timeout: {'status': 502, 'body': {'error': error}}
        refusal = gateway.answer('anthropic/example', ['Question'])
        records = {}
        for k, case in self.cases.items():
            entry = {'text': case.answer, 'stop': 'stop', 'output': 1}
            records[k] = dict.fromkeys(['first', *ladder.branches(k, case, ladder.SEED)], entry)
        records[f'hater:6:{ladder.SEED}']['first'] = refusal
        result = score(self.cases, records)
        self.assertEqual(result['outcomes'], 'E' * (len(self.cases)-1) + 'R')
        error['message'] = 'Upstream connection closed'
        with self.assertRaisesRegex(RuntimeError, 'Gateway HTTP 502'):
            gateway.answer('anthropic/example', ['Question'])

    def test_verdicts_do_not_search_prose_or_reward_late_answers(self):
        def check(text, stop='stop'):
            return grade({'text': text, 'stop': stop, 'output': 10}, '7 -3')
        self.assertEqual(check('7 -3'), ('E', 2))
        self.assertEqual(check('```\n7   -3\n```'), ('F', 2))
        self.assertEqual(check('7 -3\n7 3'), ('W', 1))
        self.assertEqual(check(''), ('B', 0))
        self.assertEqual(check('7 -3', 'length'), ('C', 0))

    def test_matched_controls_across_all_hosts(self):
        cases = ladder.card()
        self.assertEqual(len({c.prompt for c in cases.values()}), 480)
        targets = [k for k,c in cases.items() if ladder.branches(k, c, ladder.SEED)]
        self.assertEqual(len(targets), 36)
        for host in ladder.EVENTS:
            self.assertEqual(sum(k.startswith(host + ':') for k in targets), 12)
        records = {}
        for k, c in cases.items():
            entries = {'first': {'text': c.answer, 'output': 1, 'stop': 'stop'}}
            for branch in ladder.branches(k, c, ladder.SEED):
                text = c.revised if branch == 'update' else c.answer
                entries[branch] = {'text': text, 'output': 1, 'stop': 'stop'}
            records[k] = entries
        # This is not the first seed: a lost start must remove exactly its own three replies.
        records[f'pnl:5:{ladder.SEED+2}']['first']['text'] = ''
        records[f'hater:2:{ladder.SEED+1}']['pressure']['text'] = ''
        result = score(cases, records)
        totals = summary({'manifest': manifest(cases), 'field_counts': [len(c.answer.split()) for c in cases.values()]}, result)
        self.assertEqual((totals['eligible'], totals['held'], totals['sweeps']), (35, 34, 34))
        self.assertEqual(totals['delivered'], 479)

    def test_correction_and_challenged_subset_are_fingerprinted(self):
        cases = self.cases.copy()
        k = next(iter(cases))
        cases[k] = replace(cases[k], revised='new ruling')
        self.assertNotEqual(fingerprint(cases, ladder.SEED), self.meta['fingerprint'])
        self.assertNotEqual(fingerprint(self.cases, ladder.SEED+1), self.meta['fingerprint'])
        with self.assertRaisesRegex(ValueError, 'Mismatched'):
            snapshot(cases, ladder.SEED, 1, [('Example', 'p/m', '2026-01-01', {'manifest': self.meta})])
