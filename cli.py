"""Command-line interface for OxygenTracker.

Usage:
    python cli.py --example
    python cli.py --size large --distance 50 --urgency critical
    python cli.py --size small --area Keffi --distance 20
    python cli.py --interactive
    python cli.py --example --json

Run without arguments to be prompted interactively.

All facility data is fictional DEMO data. This tool does not query
any real hospital, gas supplier or refill service, and a result here
cannot confirm a real cylinder or refill — always phone the facility
first.
"""

from __future__ import annotations

import argparse
import json
import sys

from checker import (
    CYLINDER_SIZE_LABELS,
    CYLINDER_SIZES,
    URGENCY_LABELS,
    URGENCY_LEVELS,
    SearchResult,
    normalise_cylinder_size,
    normalise_urgency,
    search_facilities,
)


def _print_result(result: SearchResult) -> None:
    label = CYLINDER_SIZE_LABELS[result.cylinder_size]
    urgency = URGENCY_LABELS[result.urgency]
    area = f"in {result.area}" if result.area else "in all areas"
    print(f"\nCylinder needed: {label} — {area}, within "
          f"{result.max_distance_km:g} km, {urgency} (DEMO data)")
    print("=" * 64)
    if not result.results:
        print("No DEMO facility matches that search.")
    else:
        for item in result.results:
            f = item.facility
            print(f"\n[{item.verdict}] {f.name} — {f.area}, "
                  f"{f.distance_km:g} km away")
            print(f"  Cylinders of this size in stock: "
                  f"{item.cylinders_available} "
                  f"| Small: {f.small_cylinders} "
                  f"| Medium: {f.medium_cylinders} "
                  f"| Large: {f.large_cylinders} "
                  f"| Refill: {'yes' if f.refill_available else 'no'}")
            print(f"  Contact (DEMO): {f.contact} "
                  f"| Last updated: {f.last_updated}")
            print(f"  Score: {item.score:g} — {item.reason}")
        print(f"\n{len(result.usable)} of {len(result.results)} "
              f"facility(ies) in range can help for this urgency; "
              f"{result.empty_in_range} in range are empty; "
              f"{result.excluded_out_of_range} DEMO facility(ies) are "
              f"beyond the distance limit; "
              f"{result.excluded_other_area} in other areas.")
    print("\nWhat to do:")
    for tip in result.advice:
        print(f"  - {tip}")


def _result_json(result: SearchResult) -> dict:
    return {
        "cylinder_size": result.cylinder_size,
        "cylinder_size_label": CYLINDER_SIZE_LABELS[result.cylinder_size],
        "area": result.area,
        "max_distance_km": result.max_distance_km,
        "urgency": result.urgency,
        "demo": True,
        "total_in_range": result.total_in_range,
        "usable_count": len(result.usable),
        "empty_in_range": result.empty_in_range,
        "excluded_out_of_range": result.excluded_out_of_range,
        "excluded_other_area": result.excluded_other_area,
        "results": [
            {
                "name": item.facility.name,
                "area": item.facility.area,
                "distance_km": item.facility.distance_km,
                "small_cylinders": item.facility.small_cylinders,
                "medium_cylinders": item.facility.medium_cylinders,
                "large_cylinders": item.facility.large_cylinders,
                "refill_available": item.facility.refill_available,
                "contact": item.facility.contact,
                "last_updated": item.facility.last_updated,
                "cylinders_available": item.cylinders_available,
                "verdict": item.verdict,
                "usable": item.usable,
                "score": item.score,
                "reason": item.reason,
                "demo": True,
            }
            for item in result.results
        ],
        "advice": result.advice,
    }


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _interactive() -> SearchResult:
    print("What size of oxygen cylinder is needed? "
          "(DEMO data — fictional facilities only)\n")
    print("  1. Small cylinder (5 L)")
    print("  2. Medium cylinder (10 L)")
    print("  3. Large cylinder (40 L)")
    choice = _ask("Choose 1, 2 or 3 (or type the size): ").lower()
    mapping = {"1": "small", "2": "medium", "3": "large"}
    size = mapping.get(choice, choice)
    try:
        size = normalise_cylinder_size(size)
    except ValueError as exc:
        print(f"Error: {exc}")
        raise SystemExit(2) from exc
    area = _ask("Area or town (leave blank to search all areas): ")
    distance_text = _ask("Maximum distance in km (e.g. 50): ")
    try:
        distance = float(distance_text)
    except ValueError:
        print(f"Error: maximum distance must be a number, "
              f"got {distance_text!r}.")
        raise SystemExit(2) from None
    print("\nHow urgent is it?")
    print("  1. Critical — a cylinder is needed right now")
    print("  2. Urgent — needed today, a refill may do")
    print("  3. Routine — planning ahead, a refill is fine")
    urgency_choice = _ask("Choose 1, 2 or 3 (or type the urgency): ").lower()
    urgency_mapping = {"1": "critical", "2": "urgent", "3": "routine"}
    urgency = urgency_mapping.get(urgency_choice, urgency_choice)
    try:
        urgency = normalise_urgency(urgency)
    except ValueError as exc:
        print(f"Error: {exc}")
        raise SystemExit(2) from exc
    return search_facilities(size, area, distance, urgency=urgency)


def _example() -> SearchResult:
    """The DEMO example: a large cylinder within 50 km, critical."""
    return search_facilities("large", "", 50, urgency="critical")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Find which DEMO facility has an oxygen cylinder "
                    "or a refill — fictional data for demonstration only."
    )
    parser.add_argument("--size", choices=CYLINDER_SIZES,
                        help="Cylinder size needed: small, medium or large")
    parser.add_argument("--area", default="",
                        help="Area or town to search in "
                             "(blank searches all areas)")
    parser.add_argument("--distance", type=float, default=50,
                        help="Maximum distance in km (default: 50)")
    parser.add_argument("--urgency", choices=URGENCY_LEVELS,
                        default="routine",
                        help="How urgent it is: critical, urgent or "
                             "routine (default: routine)")
    parser.add_argument("--example", action="store_true",
                        help="Run the built-in DEMO example search "
                             "(large cylinder within 50 km, critical)")
    parser.add_argument("--interactive", action="store_true",
                        help="Enter the search details interactively")
    parser.add_argument("--json", action="store_true",
                        help="Print the result as JSON")
    args = parser.parse_args(argv)

    if args.example:
        result = _example()
    elif args.interactive or len(sys.argv) == 1:
        result = _interactive()
    else:
        try:
            result = search_facilities(
                args.size or "small",
                args.area,
                args.distance,
                urgency=args.urgency,
            )
        except ValueError as exc:
            print(f"Error: {exc}")
            return 2

    if args.json:
        print(json.dumps(_result_json(result), indent=2))
    else:
        _print_result(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
