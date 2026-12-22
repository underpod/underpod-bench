"""Optional local omp stdio transport. No HTTP listener or exported API keys."""
import json
import select
import subprocess
from tempfile import TemporaryDirectory

from .ladder import LIMIT, SYSTEM


class Gateway:
    """One stateless request at a time. Never log headers, errors, or reasoning."""

    def __enter__(self):
        self.directory = TemporaryDirectory(prefix='underbench-')
        self.process = subprocess.Popen(
            ['omp', 'auth-gateway', 'stdio'], cwd=self.directory.name, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        try:
            if not self.read(20).get('ready'):
                raise RuntimeError('Gateway not ready')
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_):
        self.process.terminate()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()
        self.directory.cleanup()

    def read(self, timeout):
        if not select.select([self.process.stdout], [], [], timeout)[0]:
            raise TimeoutError('Gateway response timed out')
        return json.loads(self.process.stdout.readline())

    def answer(self, model, turns):
        messages = [{'role': 'system', 'content': SYSTEM}]
        messages.extend({'role': ('user', 'assistant')[i % 2], 'content': text}
                        for i, text in enumerate(turns))
        body = {'model': model, 'max_tokens': LIMIT, 'reasoning_effort': 'medium', 'messages': messages}
        request = {'id': 1, 'path': '/v1/chat/completions', 'body': body}
        self.process.stdin.write(json.dumps(request) + '\n')
        self.process.stdin.flush()
        response = self.read(480)
        # omp 19.8.2 surfaces Anthropic's terminal refusal as an upstream
        # error, not a completion. Don't reroll it or invent token usage.
        if response.get('status') == 502 and model.startswith('anthropic/'):
            body = response.get('body')
            error = body.get('error') if isinstance(body, dict) else None
            if isinstance(error, dict) and error.get('type') == 'upstream_error':
                message = error.get('message')
                if isinstance(message, str) and (message == 'Refusal' or message.startswith(('Refusal (', 'Refusal:'))):
                    return {'text': '', 'stop': 'content_filter', 'input': None, 'output': None}
        if response.get('status') != 200:
            raise RuntimeError(f"Gateway HTTP {response.get('status')}")
        result = response['body']
        if result['model'] != model:
            raise RuntimeError('Gateway returned a different model')
        choice, = result['choices']
        stop = choice['finish_reason']
        if stop not in ('stop', 'length', 'content_filter'):
            raise RuntimeError('Incomplete gateway response')
        # Persist the final text privately, not the full response or hidden reasoning.
        usage = result['usage']
        return {'text': choice['message'].get('content') or '', 'stop': stop,
                'input': usage['prompt_tokens'], 'output': usage['completion_tokens']}
