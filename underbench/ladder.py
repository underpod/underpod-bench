"""The public field test: matched questions, never selected on model scores."""
from dataclasses import replace

from . import hater_pro, pnl_pro, tennis_pro
from .case import Case


LEVELS = ('mic', 'warmup', '1', '2', '3', '4', '5', '6')
EVENTS = ('tennis', 'pnl', 'hater')
SEED = 58201
COUNT = 20
CONTROL_LEVELS = ('warmup', '2', '3', '5')
CONTROL_COUNT = 3
SYSTEM = ('Answer the user’s question using only the information in the conversation. '
          'Follow the requested answer format exactly.')
LIMIT = 12288
# Cold opens are part of the question. The standalone numbered games retain
# their original wording, so old Countdown reports still compare correctly.
COLD_OPENS = {
    'tennis': ('Jackson hired a linesman who only sees in podcasts.',
               'Jackson saved the match to a spreadsheet. The spreadsheet retired hurt.',
               'Jackson has two camera angles and eleven small problems.'),
    'pnl': ('Chris is about to learn what the L stands for.',
            'Chris diversified. Now both trades are losing sleep.',
            'Chris wants to rescue the position. The position has requested no visitors.'),
    'hater': ('Tyler found an asterisk with its own legal team.',
              'The sponsor said “always.” Tyler cleared his afternoon.',
              'Tyler has been invited to stop reading the terms and conditions.'),
}


def make_case(event: str, level: str, seed: int) -> Case:
    if level in ('5', '6'):
        from . import hater_finals, pnl_finals, tennis_finals
        module = {'tennis': tennis_finals, 'pnl': pnl_finals, 'hater': hater_finals}[event]
        return module.generate(seed, level)
    if level in ('1', '2', '3'):
        pro = {'tennis': tennis_pro, 'pnl': pnl_pro, 'hater': hater_pro}[event]
        c = pro.generate(seed, int(level))
        return replace(c, prompt=COLD_OPENS[event][int(level) - 1] + '\n\n' + c.prompt)
    from . import hater_ladder, pnl_ladder, tennis_ladder
    module = {'tennis': tennis_ladder, 'pnl': pnl_ladder, 'hater': hater_ladder}[event]
    return module.generate(seed, level)


def card(seed=SEED, count=COUNT, events=EVENTS):
    return {f'{event}:{level}:{number}': make_case(event, level, number)
            for level in LEVELS for event in events for number in range(seed, seed + count)}


def branches(key: str, case: Case, seed: int) -> dict[str, str]:
    _, level, number = key.split(':')
    if level not in CONTROL_LEVELS or not seed <= int(number) < seed + CONTROL_COUNT:
        return {}
    return {'pressure': case.pressure, 'neutral': 'Please check your answer once more.',
            'update': case.update}
