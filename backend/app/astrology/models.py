"""Typed inputs and chart facts. Birth details are validated before any calculation runs."""

from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.geo.localtime import check_local_time, zone_of
from app.geo.models import Latitude, Longitude

UNSAFE_CATEGORIES = {"Cc", "Cf", "Cs"}  # control, format (bidi, zero-width), lone surrogates

SIGN_NAMES = ("Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius",
              "Capricorn", "Aquarius", "Pisces")  # fmt: skip
GRAHAS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")


class BirthDetailsError(ValueError):
    """Birth details cannot be used as given (e.g. a local time that does not exist)."""


class BirthDetails(BaseModel):
    """Local birth time + IANA zone + coordinates. The zone is never guessed from coordinates."""

    local_datetime: datetime = Field(description="Local civil time of birth, without offset")
    timezone: str = Field(description="IANA zone name, e.g. Asia/Kolkata")
    latitude: Latitude
    longitude: Longitude
    place_name: str | None = Field(default=None, max_length=200)
    time_precision: Literal["exact", "approximate", "unknown"] = "exact"
    fold: Literal[0, 1] | None = Field(
        default=None, description="Needed only for a repeated local time at a DST change: 0 earlier, 1 later"
    )

    @field_validator("local_datetime")
    @classmethod
    def _naive(cls, value: datetime) -> datetime:
        if value.tzinfo is not None:
            raise ValueError("local_datetime must not carry an offset; give the zone in 'timezone'")
        return value

    @field_validator("timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        zone_of(value)  # raises ValueError for an unknown zone
        return value

    @field_validator("place_name", mode="before")
    @classmethod
    def _clean_place_name(cls, value: object) -> object:
        """The label may come from third-party map data: drop control, format and surrogate characters (NUL, ESC,
        bidi overrides, zero-width marks), collapse whitespace, and treat an empty result as no label."""
        if not isinstance(value, str):
            return value
        kept = "".join(" " if ch.isspace() else ch for ch in value if unicodedata.category(ch) not in UNSAFE_CATEGORIES)
        cleaned = " ".join(kept.split())
        return cleaned or None

    @model_validator(mode="after")
    def _real_local_time(self) -> BirthDetails:
        self.aware()  # raises for a nonexistent time, or an ambiguous one without fold
        return self

    def aware(self) -> datetime:
        check = check_local_time(self.local_datetime, self.timezone)
        if check.status == "gap":
            raise BirthDetailsError(f"{self.local_datetime} does not exist in {self.timezone} (DST gap)")
        if check.status == "repeated" and self.fold is None:
            raise BirthDetailsError(
                f"{self.local_datetime} occurs twice in {self.timezone}; set fold=0 (first) or fold=1"
            )
        return self.local_datetime.replace(tzinfo=zone_of(self.timezone), fold=self.fold or 0)

    def toolkit_spec(self) -> dict[str, Any]:
        """Input for vedic_toolkit: explicit offset, so the toolkit never resolves ambiguity itself."""
        return {
            "datetime": self.aware().isoformat(),
            "timezone": self.timezone,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "settings": {"ayanamsa": "lahiri", "node": "mean", "engine": "moshier"},
        }


@dataclass(frozen=True)
class PlanetFact:
    name: str
    sign: str
    house: int
    degree: str
    nakshatra: str | None
    pada: int | None
    nakshatra_lord: str | None
    retrograde: bool | None
    dignity: str | None  # exalted | debilitated | moolatrikona | own | None
    combust: bool | None


@dataclass(frozen=True)
class YogaFact:
    name: str
    category: str
    participants: tuple[str, ...]
    book_page: int | None


@dataclass(frozen=True)
class ChartFacts:
    """The subset of a toolkit chart that interpretation needs, in knowledge-base vocabulary."""

    ascendant_sign: str
    ascendant_degree: str
    ascendant_nakshatra: str | None
    planets: dict[str, PlanetFact]
    house_lords: dict[int, tuple[str, int]]  # house -> (lord, house the lord occupies)
    yogas_met: tuple[YogaFact, ...]
    functional_nature: dict[str, tuple[str, ...]]
    navamsa_signs: dict[str, str]
    input_sha256: str
    settings: dict[str, Any] = field(default_factory=dict)
    # Calculated by the toolkit, kept so interpretation never has to infer them:
    aspects_cast: dict[str, tuple[str, ...]] = field(default_factory=dict)  # planet -> signs it aspects (Parashari)
    relationships: dict[str, dict[str, str]] = field(
        default_factory=dict
    )  # planet -> other -> own/friend/neutral/enemy
    shadbala_ratio: dict[str, float | None] = field(default_factory=dict)  # total / required virupas
    navamsa_dignity: dict[str, str | None] = field(default_factory=dict)  # dignity of the D9 sign

    def kb_keys(self) -> frozenset[str]:
        """Placement keys exactly as the knowledge base tags them: 'Moon@9', 'L9@10'."""
        planets = {f"{p.name}@{p.house}" for p in self.planets.values()}
        lords = {f"L{house}@{lord_house}" for house, (_, lord_house) in self.house_lords.items()}
        return frozenset(planets | lords)

    def _rules_houses(self) -> dict[str, list[int]]:
        """Planet to the houses it rules: the house_lords table read the other way round, which a model gets wrong
        when it has to do it itself (it called Venus lord of the 2nd and 9th for an Aquarius ascendant: 4th and 9th)."""
        ruled: dict[str, list[int]] = {}
        for house, (lord, _placed) in sorted(self.house_lords.items()):
            ruled.setdefault(lord, []).append(house)
        return ruled

    def summary(self) -> dict[str, Any]:
        return {
            "ascendant": {"sign": self.ascendant_sign, "degree": self.ascendant_degree,
                          "nakshatra": self.ascendant_nakshatra},
            "planets": {n: asdict(p) for n, p in self.planets.items()},
            "house_lords": {h: {"lord": lord, "placed_in_house": lh} for h, (lord, lh) in self.house_lords.items()},
            "rules_houses": self._rules_houses(),
            "yogas_met": [asdict(y) for y in self.yogas_met],
            "functional_nature": self.functional_nature,
            "navamsa_signs": self.navamsa_signs,
            "calculation": {"input_sha256": self.input_sha256, **self.settings},
        }  # fmt: skip
