"""Which chart factors a question about each life area looks at.

These are the conventional house and significator sets that the topic pipelines share. They select what to
examine, they are not interpretations: what each factor means is taken from the lectures (or reported as a gap).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TopicName = Literal["career", "marriage", "wealth", "education", "family", "personality", "spirituality", "health"]


@dataclass(frozen=True)
class TopicProfile:
    name: TopicName
    houses: tuple[tuple[int, str], ...]  # (house, what it is examined for); the first is the primary house
    significators: tuple[str, ...]  # planets traditionally associated with the area
    varga: int | None  # the divisional chart that confirms or complicates the rashi reading
    varga_note: str = ""

    @property
    def house_numbers(self) -> tuple[int, ...]:
        return tuple(h for h, _ in self.houses)


TOPICS: dict[str, TopicProfile] = {t.name: t for t in (
    TopicProfile("career", ((10, "profession, status, public life"), (6, "service, daily work, competition"),
                            (2, "earnings"), (11, "gains, networks"), (1, "the self, initiative")),
                 ("Sun", "Saturn", "Mercury", "Jupiter"), 10),
    TopicProfile("marriage", ((7, "partner and partnership"), (2, "family life, household"),
                              (11, "fulfilment of desires"), (1, "the self in relationship")),
                 ("Venus", "Jupiter"), 9),
    TopicProfile("wealth", ((2, "accumulated wealth"), (11, "income and gains"), (5, "past merit, speculation"),
                            (9, "fortune"), (1, "the self")),
                 ("Jupiter", "Venus"), 2, "D2 (Hora) is calculated; the lectures were not found to teach reading it"),
    TopicProfile("education", ((4, "basic learning"), (5, "intellect, higher learning"), (9, "higher education"),
                               (1, "the self")),
                 ("Mercury", "Jupiter"), 24),
    TopicProfile("family", ((4, "home, mother"), (2, "family, speech"), (5, "children"), (3, "siblings")),
                 ("Moon", "Jupiter"), None),
    TopicProfile("personality", ((1, "self and temperament"), (5, "mind and intellect")),
                 ("Sun", "Moon", "Mercury"), None),
    TopicProfile("spirituality", ((9, "dharma, teachers"), (12, "detachment, liberation"), (5, "devotion, practice"),
                                  (8, "transformation, the hidden")),
                 ("Jupiter", "Ketu"), 20),
    TopicProfile("health", ((1, "constitution"), (6, "illness and recovery"), (8, "chronic matters"),
                            (12, "loss, hospitalisation")),
                 ("Sun", "Moon"), None),
)}  # fmt: skip
