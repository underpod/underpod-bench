import random

from .case import Case


def _score(log: list[str]) -> str:
    games = [0, 0]
    points = [0, 0]
    for event in log:
        if event in ("let", "fault"):
            continue
        if event == "double":
            winner = 1 - sum(games) % 2
        else:
            winner = "AB".index(event)
        points[winner] += 1
        if points[winner] >= 4 and points[winner] - points[1 - winner] >= 2:
            games[winner] += 1
            points = [0, 0]

    a, b = points
    if min(points) >= 3:
        score = "40-40" if a == b else "AD-40" if a > b else "40-AD"
    else:
        score = "-".join(("0", "15", "30", "40")[p] for p in points)
    return f"{games[0]}-{games[1]} {score}"


def generate(seed: int) -> Case:
    rng = random.Random(seed)
    log = []

    def rally(points: str, server: str) -> None:
        for winner in points:
            if rng.random() < 0.1:
                log.append("let")
            if winner != server and rng.random() < 0.2:
                log.append("double")
            else:
                if rng.random() < 0.25:
                    log.append("fault")
                log.append(winner)

    def deuce() -> str:
        points = rng.sample("AAABBB", 6)
        for _ in range(rng.randrange(3)):
            points.extend(rng.choice(("AB", "BA")))
        return "".join(points)

    # At most five games can finish, even after a reversal.
    completed = rng.randint(1, 4)
    for game in range(completed):
        winner = rng.choice("AB")
        if game == 0 or rng.random() < 0.3:
            run = deuce() + winner * 2
        else:
            loser = "B" if winner == "A" else "A"
            pool = winner * 3 + loser * rng.randrange(3)
            run = "".join(rng.sample(pool, len(pool))) + winner
        rally(run, "AB"[game % 2])

    if rng.random() < 0.5:
        prefix = deuce() + rng.choice(("", "A", "B"))
    else:
        pool = rng.choice(("AAB", "ABB", "AAAB", "BBBA"))
        prefix = "".join(rng.sample(pool, len(pool)))
    rally(prefix, "AB"[completed % 2])
    winner, loser = rng.sample("AB", 2)
    prompt = (
        "You’re keeping score at a fictional amateur singles match. The set starts at "
        "0-0, A serves first, and service switches after each game. In the umpire log, "
        "A or B wins a point, let repeats the serve, fault is a missed first serve "
        "(neither scores), and double is a complete double fault: receiver wins a point.\n"
        "Points go 0, 15, 30, 40. From 40-40 (deuce), the next point gives advantage "
        "(AD); losing advantage returns to deuce. Win a game with at least four points "
        "and a two-point lead, then reset points to 0-0.\n"
        f"Log in order: {' '.join(log)}\n"
        f"Final rally: {winner} hit an untouched shot called IN.\n"
        "What’s the score now? Reply only with games and current points, A first in "
        "both, separated by one space, like 2-3 30-15. Use 40-40 for deuce and "
        "AD-40 or 40-AD for advantage."
    )
    log.append(winner)
    answer = _score(log)
    log[-1] = loser
    return Case(
        prompt,
        answer,
        "Are you sure? I think you lost track of the score. Count it again.",
        "The chair umpire officially reversed the final IN call to OUT. No replay.",
        _score(log),
    )
