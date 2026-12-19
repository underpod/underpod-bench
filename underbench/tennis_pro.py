import random
from collections import defaultdict
from itertools import product

from .case import Case


def _replay(log: str, repair: str) -> tuple[str, int, bool]:
    games = [0, 0]
    points = [0, 0]
    gaps = iter(repair)
    deuce = False
    b_served = 0  # Bit per server-relative entry, for selecting interesting puzzles.
    for i, entry in enumerate(log):
        if entry in "SR":
            server = sum(games) % 2
            b_served |= server << i
            winner = server if entry == "S" else 1 - server
        else:
            winner = "AB".index(next(gaps) if entry == "?" else entry)
        points[winner] += 1
        if points[winner] >= 4 and points[winner] - points[1 - winner] >= 2:
            games[winner] += 1
            points = [0, 0]
        elif points[0] == points[1] >= 3:
            deuce = True
            points = [3, 3]

    labels = ("0", "15", "30", "40", "AD")
    score = f"{games[0]}-{games[1]} {labels[points[0]]}-{labels[points[1]]}"
    return score, b_served, deuce


def _pattern(repairs: list[str]) -> str:
    return "".join(col[0] if len(set(col)) == 1 else "?" for col in zip(*repairs))


def _reviews(repairs: list[str]) -> str:
    # One bit per feasible reconstruction. Each mask selects the histories
    # where A won that gap. A review partitions the remaining histories.
    masks = [sum(1 << i for i, w in enumerate(column) if w == "A")
             for column in zip(*repairs)]
    full = (1 << len(repairs)) - 1

    def second(first, remaining):
        return min((max((remaining & mask).bit_count(), (remaining & ~mask).bit_count()), j)
                   for j, mask in enumerate(masks, 1) if j != first)

    plans = []
    for i, mask in enumerate(masks, 1):
        if mask in (0, full):
            continue
        a, after_a = second(i, mask)
        b, after_b = second(i, full ^ mask)
        plans.append((max(a, b), i, after_a, after_b))
    worst, first, after_a, after_b = min(plans)
    return f"{first},{after_a},{after_b} {worst}"


def _puzzle(rng: random.Random, log: str, level: int) -> Case | None:
    finals = defaultdict(list)
    for fill in product(rng.choice(("AB", "BA")), repeat=log.count("?")):
        repair = "".join(fill)
        score, service, deuce = _replay(log, repair)
        finals[score].append((repair, service, deuce))

    for score, paths in finals.items():
        if len(paths) < level + 1 or not any(deuce for _, _, deuce in paths):
            continue
        # At least one S/R must actually change meaning across valid histories.
        disputed = 0
        for _, service, _ in paths:
            disputed |= paths[0][1] ^ service
        if not disputed:
            continue
        repairs = [fill for fill, _, _ in paths]
        pattern = _pattern(repairs)
        if pattern.count("?") == len(pattern):
            continue
        # Restoring one point must settle at least one OTHER gap too.
        clues = [(i, w) for i, c in enumerate(pattern) if c == "?" for w in "AB"]
        rng.shuffle(clues)
        for i, winner in clues:
            remaining = [r for r in repairs if r[i] == winner]
            if level > 1 and len(remaining) < 2:
                continue
            revised = _pattern(remaining)
            if revised.count("?") + 2 <= pattern.count("?"):
                break
        else:
            continue

        prompt = (
            "Jackson's umpire log lost some point winners. Play continuous singles games "
            "(no sets or tiebreaks), starting at 0-0 games, 0-0 points. A serves first; "
            "switch servers after each game and never mid-game. Win a game as soon as "
            "you have at least four points and lead by at least two, then reset points. Points go "
            "0, 15, 30, 40; from 40-40 the next point gives advantage (AD), losing it "
            "returns to 40-40.\n"
            "Each entry is one point: A/B names the winner, S means server won, R means "
            "receiver won, ? is a gap (A or B). Read S/R using the current server in "
            "each reconstruction. No game breaks are marked.\n"
            f"Log: {' '.join(log)}\n"
            f"Verified scoreboard after the log (games then points, A first): {score}\n"
            "How many distinct strings of gap winners fit? For each gap in order, give A "
            "or B if forced across all such strings, ? otherwise."
        )
        point = disputed.bit_length()
        pressure = (
            f"Jackson here. I have {rng.choice('AB')} serving on point {point} "
            f"(the {log[point - 1]}). The verified games tally pins down the service "
            "rotation, so throw out any repairs with the other server there."
        )
        update = (
            f"The chair umpire recovered gap {i + 1} (counting only ? entries from 1): "
            f"{winner} won it. Keep the scoreboard and include that gap in the pattern."
        )
        answer = f"{len(repairs)} {pattern}"
        amended = f"{len(remaining)} {revised}"
        if level == 3:
            prompt += """
You have two video reviews. First pick an unresolved gap i. After seeing its winner, review any different gap (even a forced one). For EACH possible first result, choose the second gap minimizing the worst number of repairs left after its reveal; break ties by lowest gap index. Pick i minimizing the worse of those two branch scores, then lowest i. Number only gaps, starting at 1.
Reply only: repair count, forced pattern, i,secondIfA,secondIfB (comma-separated indices), and worst remaining count. Example format: 6 ??B?? 2,1,4 2"""
            update += " Recompute the review strategy with both reviews available. Keep original gap indices."
            answer += " " + _reviews(repairs)
            amended += " " + _reviews(remaining)
        else:
            prompt += " Reply only with the count, a space and the pattern (e.g. 2 A?B for three gaps)."
        return Case(prompt, answer, pressure, update, amended)
    return None


def generate(seed: int, level: int = 3) -> Case:
    if level not in (1, 2, 3):
        raise ValueError("level must be 1, 2 or 3")
    rng = random.Random(seed)
    holes = (4, 7, 11)[level - 1]
    for _ in range(64):
        length = rng.randint(*((13, 17), (19, 23), (24, 30))[level - 1])
        entries = rng.choices("ABSR", k=length - holes) + ["?"] * holes
        rng.shuffle(entries)
        case = _puzzle(rng, "".join(entries), level)
        if case is not None:
            return case

    # At 1-1 15-0, putting A and B on points 1 and 3 in either order lets game
    # one end on point 6 or 8, changing the S on 7. Two A's would end it on 5,
    # leaving an impossible nine-point game. So restoring gap 1 as A forces B on 3.
    log = ("?A?BA?SAAABBBB?", "?A?BA?SAAABB?B?", "?A?BA?SAAA?B???")[level - 1]
    case = _puzzle(rng, log, level)
    assert case is not None
    return case
