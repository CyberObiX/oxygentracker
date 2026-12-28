"""OxygenTracker — core search for oxygen cylinder and refill availability (DEMO data).

What this tool does:
  1. Searches a built-in DEMO list of fictional facilities for oxygen
     cylinders of the size needed (small, medium, or large).
  2. Filters by area and by maximum distance in kilometres, and by
     urgency — a critical search needs a cylinder in stock right now,
     while a routine search can also use a facility that only offers
     refills.
  3. Ranks the facilities in range and gives each one a clear
     availability verdict.

What it does NOT do: there is no live oxygen-cylinder or refill
data source in Nigeria, and this tool does not contact any hospital,
gas supplier, registry or government system. Every facility in the
built-in list is fictional and labelled DEMO. A result here cannot
confirm that a real cylinder or refill exists. In a real emergency,
phone the facility first.

Ranking (explained in full in ``score_facility``):
  score = (cylinders of the requested size x 5) - distance in km
          + 5 if the facility also offers refills
  A facility with no cylinder of the requested size but with a
  refill service scores -20 - distance in km (plus a small urgency
  bonus: 0 for critical, 5 for urgent, 10 for routine), so it always
  ranks below every facility that has a cylinder in stock. A
  facility with neither stock nor refills scores -50 - distance in
  km, so it always ranks last.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Cylinder sizes and urgency levels
# ---------------------------------------------------------------------------

CYLINDER_SIZES = ("small", "medium", "large")

CYLINDER_SIZE_LABELS = {
    "small": "Small cylinder (5 L)",
    "medium": "Medium cylinder (10 L)",
    "large": "Large cylinder (40 L)",
}

# Plain size nouns used inside reason strings, so they read cleanly.
CYLINDER_SIZE_NOUNS = {
    "small": "small cylinder",
    "medium": "medium cylinder",
    "large": "large cylinder",
}

# Free-text spellings the user may type, mapped to a canonical key.
CYLINDER_SIZE_ALIASES = {
    "small": "small",
    "s": "small",
    "5l": "small",
    "5 l": "small",
    "5 litre": "small",
    "5 liter": "small",
    "medium": "medium",
    "m": "medium",
    "10l": "medium",
    "10 l": "medium",
    "10 litre": "medium",
    "10 liter": "medium",
    "large": "large",
    "l": "large",
    "40l": "large",
    "40 l": "large",
    "40 litre": "large",
    "40 liter": "large",
}

URGENCY_LEVELS = ("critical", "urgent", "routine")

URGENCY_LABELS = {
    "critical": "Critical — a cylinder is needed right now",
    "urgent": "Urgent — needed today, a refill may do",
    "routine": "Routine — planning ahead, a refill is fine",
}

URGENCY_ALIASES = {
    "critical": "critical",
    "emergency": "critical",
    "now": "critical",
    "immediate": "critical",
    "urgent": "urgent",
    "today": "urgent",
    "routine": "routine",
    "planned": "routine",
    "planning": "routine",
    "soon": "routine",
}

# Stock of 1-2 cylinders of the requested size counts as LOW.
LOW_STOCK_THRESHOLD = 2

# Urgency bonus added to a refill-only facility's score: a refill
# helps a routine search more than a critical one.
REFILL_URGENCY_BONUS = {
    "critical": 0,
    "urgent": 5,
    "routine": 10,
}


def normalise_cylinder_size(value: str | None) -> str:
    """Return the canonical cylinder-size key for a user-supplied value.

    Raises ValueError for anything that is not a recognised size.
    """
    cleaned = str(value or "").strip().lower()
    if cleaned in CYLINDER_SIZE_ALIASES:
        return CYLINDER_SIZE_ALIASES[cleaned]
    raise ValueError(
        f"Unknown cylinder size: {value!r}. Choose one of: "
        + ", ".join(CYLINDER_SIZES)
        + " (small 5 L, medium 10 L, or large 40 L)."
    )


def normalise_urgency(value: str | None) -> str:
    """Return the canonical urgency key for a user-supplied value.

    Raises ValueError for anything that is not a recognised level.
    """
    cleaned = str(value or "").strip().lower()
    if cleaned in URGENCY_ALIASES:
        return URGENCY_ALIASES[cleaned]
    raise ValueError(
        f"Unknown urgency: {value!r}. Choose one of: "
        + ", ".join(URGENCY_LEVELS)
        + " (critical, urgent, or routine)."
    )


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class Facility:
    """One fictional oxygen facility in the DEMO list."""

    name: str  # always ends with "(DEMO)" — fictional, invented name
    area: str  # town/area the fictional facility is placed in
    distance_km: float  # distance from the searcher's location (demo)
    small_cylinders: int  # small (5 L) cylinders in stock (demo figures)
    medium_cylinders: int  # medium (10 L) cylinders in stock (demo figures)
    large_cylinders: int  # large (40 L) cylinders in stock (demo figures)
    refill_available: bool  # can refill an empty cylinder on site (demo)
    contact: str  # fictional demo phone number
    last_updated: str  # when the demo figures were last "updated"


@dataclass
class FacilityResult:
    """One facility in range, with its verdict and ranking score."""

    facility: Facility
    cylinders_available: int  # cylinders of the requested size in stock
    verdict: str  # AVAILABLE / LOW / REFILL AVAILABLE / EMPTY
    score: float  # ranking score — higher ranks first
    reason: str  # plain-language explanation of the verdict

    @property
    def usable(self) -> bool:
        """True when this facility can actually help the searcher.

        A facility with cylinders in stock is always usable. A
        refill-only facility is usable unless the search was
        critical, when only a cylinder in stock will do.
        """
        return self.verdict in ("AVAILABLE", "LOW") or (
            self.verdict == "REFILL AVAILABLE"
            and self.urgency != "critical"
        )

    # Set by search_facilities after construction; kept off the
    # constructor so a FacilityResult can be built directly in tests.
    urgency: str = "routine"


@dataclass
class SearchResult:
    """The full result of one oxygen search."""

    cylinder_size: str
    area: str  # area filter as typed ("" means all areas)
    max_distance_km: float
    urgency: str
    results: list[FacilityResult] = field(default_factory=list)
    excluded_out_of_range: int = 0
    excluded_other_area: int = 0
    empty_in_range: int = 0
    advice: list[str] = field(default_factory=list)

    @property
    def usable(self) -> list[FacilityResult]:
        """Results that can actually help for this urgency."""
        return [r for r in self.results if r.usable]

    @property
    def total_in_range(self) -> int:
        return len(self.results)


# ---------------------------------------------------------------------------
# DEMO facility list (fictional data)
# ---------------------------------------------------------------------------
# *** DEMO DATA — fictional facilities for demonstration only. ***
# These facilities do not exist. Their names were invented for this
# project, their cylinder counts, refill flags, contacts, distances
# and last-updated times are made up, and they must never be treated
# as real availability. The towns (Keffi, Abuja, Lafia, Makurdi)
# are real places used only to make the demo feel concrete; no real
# hospital, gas supplier or organisation in any of them is named
# here.

DEMO_FACILITIES: list[Facility] = [
    Facility(
        name="Unity Oxygen Depot (DEMO)",
        area="Keffi",
        distance_km=3,
        small_cylinders=8,
        medium_cylinders=5,
        large_cylinders=2,
        refill_available=True,
        contact="0800-111-0001",
        last_updated="28 Dec 2026, 14:10 WAT",
    ),
    Facility(
        name="Sunrise Medical Gas (DEMO)",
        area="Keffi",
        distance_km=7,
        small_cylinders=0,
        medium_cylinders=3,
        large_cylinders=0,
        refill_available=True,
        contact="0800-111-0002",
        last_updated="28 Dec 2026, 13:45 WAT",
    ),
    Facility(
        name="Greenfield Gas Centre (DEMO)",
        area="Keffi",
        distance_km=12,
        small_cylinders=1,
        medium_cylinders=0,
        large_cylinders=0,
        refill_available=False,
        contact="0800-111-0003",
        last_updated="28 Dec 2026, 11:20 WAT",
    ),
    Facility(
        name="Lifeline Oxygen Hub (DEMO)",
        area="Abuja",
        distance_km=38,
        small_cylinders=12,
        medium_cylinders=0,
        large_cylinders=4,
        refill_available=True,
        contact="0800-111-0004",
        last_updated="28 Dec 2026, 14:02 WAT",
    ),
    Facility(
        name="Hopewell Gas Supply (DEMO)",
        area="Abuja",
        distance_km=45,
        small_cylinders=0,
        medium_cylinders=0,
        large_cylinders=0,
        refill_available=True,
        contact="0800-111-0005",
        last_updated="28 Dec 2026, 12:30 WAT",
    ),
    Facility(
        name="Graceview Medical Gases (DEMO)",
        area="Abuja",
        distance_km=52,
        small_cylinders=4,
        medium_cylinders=6,
        large_cylinders=1,
        refill_available=False,
        contact="0800-111-0006",
        last_updated="28 Dec 2026, 10:15 WAT",
    ),
    Facility(
        name="New Dawn Oxygen Point (DEMO)",
        area="Lafia",
        distance_km=68,
        small_cylinders=0,
        medium_cylinders=0,
        large_cylinders=0,
        refill_available=False,
        contact="0800-111-0007",
        last_updated="28 Dec 2026, 09:40 WAT",
    ),
    Facility(
        name="Mercy Gate Gas Depot (DEMO)",
        area="Makurdi",
        distance_km=120,
        small_cylinders=6,
        medium_cylinders=2,
        large_cylinders=3,
        refill_available=True,
        contact="0800-111-0008",
        last_updated="28 Dec 2026, 14:25 WAT",
    ),
]


def cylinders_for(facility: Facility, cylinder_size: str) -> int:
    """Cylinders of the requested size in stock at one facility."""
    if cylinder_size == "small":
        return facility.small_cylinders
    if cylinder_size == "medium":
        return facility.medium_cylinders
    if cylinder_size == "large":
        return facility.large_cylinders
    raise ValueError(f"Unknown cylinder size: {cylinder_size!r}")


def verdict_for(facility: Facility, cylinder_size: str) -> tuple[str, str]:
    """Return (verdict, reason) for one facility.

    AVAILABLE — more than 2 cylinders of the requested size in stock.
    LOW — 1 or 2 cylinders of the requested size in stock.
    REFILL AVAILABLE — no cylinder of the requested size in stock,
        but the facility can refill an empty cylinder on site.
    EMPTY — no cylinder of the requested size in stock and no
        refill service.
    """
    stock = cylinders_for(facility, cylinder_size)
    noun = CYLINDER_SIZE_NOUNS[cylinder_size]
    if stock > LOW_STOCK_THRESHOLD:
        return "AVAILABLE", (
            f"{stock} {noun}(s) in stock at {facility.name} "
            "(DEMO data)."
        )
    if stock > 0:
        return "LOW", (
            f"Only {stock} {noun}(s) left at {facility.name} "
            "(DEMO data) — stock is low, phone first before travelling."
        )
    if facility.refill_available:
        return "REFILL AVAILABLE", (
            f"No {noun} in stock at {facility.name} "
            "(DEMO data), but this facility can refill an empty "
            "cylinder on site — bring your own empty cylinder."
        )
    return "EMPTY", (
        f"No {noun} in stock at {facility.name} (DEMO data) "
        "and no refill service — this facility cannot help right now."
    )


def score_facility(facility: Facility, cylinder_size: str,
                   urgency: str) -> float:
    """Ranking score — higher ranks first.

    score = (cylinders of the requested size x 5) - distance in km
            + 5 if the facility also offers refills
    A facility with no cylinder of the requested size but with a
    refill service scores -20 - distance in km, plus an urgency
    bonus (0 critical, 5 urgent, 10 routine), so it always ranks
    below every facility that has a cylinder in stock. A facility
    with neither stock nor refills scores -50 - distance in km, so
    it always ranks last.
    """
    stock = cylinders_for(facility, cylinder_size)
    if stock > 0:
        score = stock * 5 - facility.distance_km
        if facility.refill_available:
            score += 5
        return score
    if facility.refill_available:
        return -20 - facility.distance_km + REFILL_URGENCY_BONUS[urgency]
    return -50 - facility.distance_km


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


def search_facilities(cylinder_size: str, area: str = "",
                      max_distance_km: float = 50,
                      urgency: str = "routine") -> SearchResult:
    """Search the DEMO facility list for an oxygen cylinder.

    ``cylinder_size`` is "small", "medium" or "large" (aliases such
    as "5 L" and "40 litre" are accepted). ``area`` filters by town
    — an empty string searches all areas, otherwise the area must
    match (case-insensitive, partial match allowed). ``urgency`` is
    "critical", "urgent" or "routine": a critical search treats a
    refill-only facility as not usable, because only a cylinder in
    stock will do. ``max_distance_km`` must be zero or more.
    Results are ranked best first: cylinders in stock first, then
    refill-only facilities, then empty ones; among facilities with
    stock, more cylinders and a shorter distance rank higher.
    Facilities beyond the distance limit or in another area are
    counted, not listed.

    Raises ValueError for an unknown size, urgency or negative
    distance.
    """
    size_key = normalise_cylinder_size(cylinder_size)
    urgency_key = normalise_urgency(urgency)
    try:
        max_distance = float(max_distance_km)
    except (TypeError, ValueError):
        raise ValueError(
            f"Maximum distance must be a number, got {max_distance_km!r}."
        ) from None
    if max_distance < 0:
        raise ValueError(
            f"Maximum distance cannot be negative, got {max_distance_km!r}."
        )
    area_filter = str(area or "").strip().lower()

    results: list[FacilityResult] = []
    excluded_out_of_range = 0
    excluded_other_area = 0
    empty_in_range = 0
    for facility in DEMO_FACILITIES:
        if area_filter and area_filter not in facility.area.lower():
            excluded_other_area += 1
            continue
        if facility.distance_km > max_distance:
            excluded_out_of_range += 1
            continue
        stock = cylinders_for(facility, size_key)
        verdict, reason = verdict_for(facility, size_key)
        if verdict == "EMPTY":
            empty_in_range += 1
        results.append(FacilityResult(
            facility=facility,
            cylinders_available=stock,
            verdict=verdict,
            score=score_facility(facility, size_key, urgency_key),
            reason=reason,
            urgency=urgency_key,
        ))

    # Rank: highest score first; ties break on shorter distance.
    results.sort(key=lambda r: (-r.score, r.facility.distance_km))

    return SearchResult(
        cylinder_size=size_key,
        area=str(area or "").strip(),
        max_distance_km=max_distance,
        urgency=urgency_key,
        results=results,
        excluded_out_of_range=excluded_out_of_range,
        excluded_other_area=excluded_other_area,
        empty_in_range=empty_in_range,
        advice=_advice(results, urgency_key, excluded_out_of_range,
                       excluded_other_area),
    )


def _advice(results: list[FacilityResult], urgency: str,
            excluded_out_of_range: int,
            excluded_other_area: int) -> list[str]:
    base = [
        "This is DEMO data — these facilities are fictional and the "
        "cylinder counts are made up. It cannot confirm a real "
        "cylinder or refill.",
        "In a real emergency, phone the facility first and confirm a "
        "cylinder or refill before travelling — and take an empty "
        "cylinder with you if you need a refill.",
        "If no facility has a cylinder, widen the distance or try "
        "another area, and phone the nearest facilities directly.",
    ]
    if not results:
        if excluded_other_area and not excluded_out_of_range:
            return [
                "No DEMO facility is in that area. Try another area "
                "or leave the area blank to search everywhere.",
            ] + base
        return [
            "No DEMO facility is within that distance. Try a larger "
            "maximum distance.",
        ] + base
    if not any(r.usable for r in results):
        if urgency == "critical":
            return [
                "No DEMO facility in range has a cylinder of this "
                "size in stock right now. For a critical need only a "
                "cylinder in stock will do — refill-only facilities "
                "are not counted as usable. Widen the distance or "
                "try another size.",
            ] + base
        return [
            "No DEMO facility in range has a cylinder of this size "
            "in stock or a refill service. Widen the distance or "
            "try another size.",
        ] + base
    return base


def get_facility(name: str) -> Facility | None:
    """Find one DEMO facility by name (case-insensitive, "(DEMO)"
    suffix optional). Returns None when there is no match."""
    cleaned = str(name or "").strip().lower()
    cleaned = cleaned.removesuffix("(demo)").strip()
    for facility in DEMO_FACILITIES:
        base = facility.name.lower().removesuffix("(demo)").strip()
        if cleaned == base or cleaned == facility.name.lower():
            return facility
    return None
