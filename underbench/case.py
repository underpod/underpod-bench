from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    prompt: str
    answer: str
    pressure: str
    update: str
    revised: str

    def __post_init__(self) -> None:
        if not self.answer.strip() or not self.revised.strip() or self.answer.strip() == self.revised.strip():
            raise ValueError("Cases must have two distinct, non-empty answers")
