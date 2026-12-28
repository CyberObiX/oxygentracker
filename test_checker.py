"""Tests for OxygenTracker."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from checker import (  # noqa: E402
    CYLINDER_SIZES,
    DEMO_FACILITIES,
    URGENCY_LEVELS,
    cylinders_for,
    get_facility,
    normalise_cylinder_size,
    normalise_urgency,
    score_facility,
    search_facilities,
    verdict_for,
)

HERE = Path(__file__).parent.parent

ALLOWED_AREAS = {"Keffi", "Abuja", "Lafia", "Makurdi"}


class TestSizeNormalisation(unittest.TestCase):
    def test_canonical_sizes_accepted(self):
        for key in ("small", "medium", "large"):
            self.assertEqual(normalise_cylinder_size(key), key)

    def test_aliases_accepted(self):
        self.assertEqual(normalise_cylinder_size("5 L"), "small")
        self.assertEqual(normalise_cylinder_size("10 litre"), "medium")
        self.assertEqual(normalise_cylinder_size("40L"), "large")
        self.assertEqual(normalise_cylinder_size("Large"), "large")

    def test_invalid_size_raises(self):
        for bad in ("", "extra large", "jumbo", "20 L", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    normalise_cylinder_size(bad)


class TestUrgencyNormalisation(unittest.TestCase):
    def test_canonical_urgencies_accepted(self):
        for key in ("critical", "urgent", "routine"):
            self.assertEqual(normalise_urgency(key), key)

    def test_aliases_accepted(self):
        self.assertEqual(normalise_urgency("emergency"), "critical")
        self.assertEqual(normalise_urgency("today"), "urgent")
        self.assertEqual(normalise_urgency("planned"), "routine")

    def test_invalid_urgency_raises(self):
        for bad in ("", "asap", "whenever", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    normalise_urgency(bad)


class TestDemoData(unittest.TestCase):
    def test_demo_list_has_eight_facilities(self):
        self.assertEqual(len(DEMO_FACILITIES), 8)

    def test_every_demo_facility_is_labelled_demo(self):
        for facility in DEMO_FACILITIES:
            with self.subTest(name=facility.name):
                self.assertIn("(DEMO)", facility.name)

    def test_demo_areas_are_plausible_nigerian_towns(self):
        for facility in DEMO_FACILITIES:
            with self.subTest(name=facility.name):
                self.assertIn(facility.area, ALLOWED_AREAS)

    def test_demo_counts_are_non_negative(self):
        for facility in DEMO_FACILITIES:
            for field in ("small_cylinders", "medium_cylinders",
                          "large_cylinders"):
                self.assertGreaterEqual(getattr(facility, field), 0)

    def test_demo_data_has_varied_availability(self):
        self.assertTrue(any(f.small_cylinders > 0
                            for f in DEMO_FACILITIES))
        self.assertTrue(any(f.small_cylinders == 0
                            for f in DEMO_FACILITIES))
        self.assertTrue(any(f.large_cylinders > 0
                            for f in DEMO_FACILITIES))
        self.assertTrue(any(f.large_cylinders == 0
                            for f in DEMO_FACILITIES))
        self.assertTrue(any(f.refill_available for f in DEMO_FACILITIES))
        self.assertTrue(any(not f.refill_available
                            for f in DEMO_FACILITIES))

    def test_every_demo_facility_has_contact_and_update_time(self):
        for facility in DEMO_FACILITIES:
            with self.subTest(name=facility.name):
                self.assertTrue(facility.contact)
                self.assertTrue(facility.last_updated)


class TestCylindersFor(unittest.TestCase):
    def test_cylinders_for_each_size(self):
        facility = DEMO_FACILITIES[0]  # Unity Oxygen Depot (DEMO)
        self.assertEqual(cylinders_for(facility, "small"), 8)
        self.assertEqual(cylinders_for(facility, "medium"), 5)
        self.assertEqual(cylinders_for(facility, "large"), 2)

    def test_cylinders_for_invalid_size_raises(self):
        with self.assertRaises(ValueError):
            cylinders_for(DEMO_FACILITIES[0], "jumbo")


class TestVerdicts(unittest.TestCase):
    def test_available_when_more_than_two_in_stock(self):
        verdict, _reason = verdict_for(DEMO_FACILITIES[3], "large")
        self.assertEqual(verdict, "AVAILABLE")

    def test_low_when_one_or_two_in_stock(self):
        verdict, _reason = verdict_for(DEMO_FACILITIES[0], "large")
        self.assertEqual(verdict, "LOW")
        verdict, _reason = verdict_for(DEMO_FACILITIES[2], "small")
        self.assertEqual(verdict, "LOW")

    def test_refill_available_when_no_stock_but_refill(self):
        # Sunrise (DEMO) has no large cylinders but offers refills.
        verdict, _reason = verdict_for(DEMO_FACILITIES[1], "large")
        self.assertEqual(verdict, "REFILL AVAILABLE")

    def test_empty_when_no_stock_and_no_refill(self):
        # Greenfield (DEMO) has no large cylinders and no refills.
        verdict, _reason = verdict_for(DEMO_FACILITIES[2], "large")
        self.assertEqual(verdict, "EMPTY")

    def test_reason_names_the_facility_and_demo(self):
        _verdict, reason = verdict_for(DEMO_FACILITIES[0], "large")
        self.assertIn("Unity Oxygen Depot (DEMO)", reason)
        self.assertIn("DEMO data", reason)


class TestSearchFilters(unittest.TestCase):
    def test_small_search_within_20km(self):
        result = search_facilities("small", "", 20)
        names = [r.facility.name for r in result.results]
        self.assertEqual(names, [
            "Unity Oxygen Depot (DEMO)",
            "Greenfield Gas Centre (DEMO)",
            "Sunrise Medical Gas (DEMO)",
        ])
        self.assertEqual(result.excluded_out_of_range, 5)

    def test_area_filter_keffi_only(self):
        result = search_facilities("large", "Keffi", 200)
        names = [r.facility.name for r in result.results]
        self.assertEqual(names, [
            "Unity Oxygen Depot (DEMO)",
            "Sunrise Medical Gas (DEMO)",
            "Greenfield Gas Centre (DEMO)",
        ])
        self.assertEqual(result.excluded_other_area, 5)
        self.assertEqual(result.excluded_out_of_range, 0)

    def test_area_filter_is_case_insensitive_and_partial(self):
        result = search_facilities("small", "kef", 200)
        self.assertEqual(result.total_in_range, 3)
        result = search_facilities("small", "ABUJA", 200)
        self.assertEqual(result.total_in_range, 3)

    def test_area_filter_unknown_area_matches_nothing(self):
        result = search_facilities("small", "Kano", 200)
        self.assertEqual(result.results, [])
        self.assertEqual(result.excluded_other_area, 8)

    def test_distance_filter_excludes_far_facilities(self):
        result = search_facilities("small", "", 10)
        self.assertTrue(all(r.facility.distance_km <= 10
                            for r in result.results))
        self.assertEqual(result.total_in_range, 2)

    def test_zero_distance_matches_nothing(self):
        result = search_facilities("small", "", 0)
        self.assertEqual(result.results, [])
        self.assertEqual(result.total_in_range, 0)
        self.assertEqual(result.excluded_out_of_range, 8)

    def test_negative_distance_raises(self):
        with self.assertRaises(ValueError):
            search_facilities("small", "", -5)

    def test_invalid_size_raises(self):
        with self.assertRaises(ValueError):
            search_facilities("jumbo", "", 20)

    def test_invalid_urgency_raises(self):
        with self.assertRaises(ValueError):
            search_facilities("small", "", 20, urgency="asap")


class TestUrgency(unittest.TestCase):
    def test_critical_refill_only_is_not_usable(self):
        result = search_facilities("large", "", 50, urgency="critical")
        sunrise = next(r for r in result.results
                       if "Sunrise" in r.facility.name)
        self.assertEqual(sunrise.verdict, "REFILL AVAILABLE")
        self.assertFalse(sunrise.usable)
        self.assertNotIn(sunrise, result.usable)

    def test_routine_refill_only_is_usable(self):
        result = search_facilities("large", "", 50, urgency="routine")
        sunrise = next(r for r in result.results
                       if "Sunrise" in r.facility.name)
        self.assertTrue(sunrise.usable)
        self.assertIn(sunrise, result.usable)

    def test_empty_is_never_usable(self):
        for urgency in URGENCY_LEVELS:
            result = search_facilities("large", "", 50, urgency=urgency)
            greenfield = next(r for r in result.results
                              if "Greenfield" in r.facility.name)
            self.assertFalse(greenfield.usable)

    def test_stock_is_usable_at_every_urgency(self):
        for urgency in URGENCY_LEVELS:
            result = search_facilities("large", "", 50, urgency=urgency)
            lifeline = next(r for r in result.results
                            if "Lifeline" in r.facility.name)
            self.assertTrue(lifeline.usable)


class TestRanking(unittest.TestCase):
    def test_stock_ranks_before_refill_and_empty(self):
        result = search_facilities("large", "", 50, urgency="critical")
        verdicts = [r.verdict for r in result.results]
        self.assertEqual(verdicts, [
            "LOW", "AVAILABLE", "REFILL AVAILABLE", "EMPTY",
            "REFILL AVAILABLE",
        ])

    def test_scores_descend_in_rank_order(self):
        result = search_facilities("small", "", 200)
        scores = [r.score for r in result.results]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_score_formula(self):
        facility = DEMO_FACILITIES[0]  # 8 small, 3 km, refill yes
        self.assertEqual(score_facility(facility, "small", "routine"), 42)
        # 2 large cylinders, 3 km, refill yes: 2*5 - 3 + 5 = 12
        self.assertEqual(score_facility(facility, "large", "routine"), 12)
        # Empty facility scores below every stocked one
        empty = DEMO_FACILITIES[2]  # 0 large, 12 km, no refill
        self.assertEqual(score_facility(empty, "large", "routine"), -62)

    def test_refill_score_depends_on_urgency(self):
        facility = DEMO_FACILITIES[1]  # 0 large, 7 km, refill yes
        self.assertEqual(score_facility(facility, "large", "critical"), -27)
        self.assertEqual(score_facility(facility, "large", "urgent"), -22)
        self.assertEqual(score_facility(facility, "large", "routine"), -17)

    def test_example_search_large_within_50km_critical(self):
        result = search_facilities("large", "", 50, urgency="critical")
        usable = [r.facility.name for r in result.usable]
        self.assertEqual(usable, [
            "Unity Oxygen Depot (DEMO)",
            "Lifeline Oxygen Hub (DEMO)",
        ])
        self.assertEqual(result.results[0].verdict, "LOW")
        self.assertEqual(result.empty_in_range, 1)


class TestGetFacility(unittest.TestCase):
    def test_finds_by_full_name(self):
        facility = get_facility("Unity Oxygen Depot (DEMO)")
        self.assertIsNotNone(facility)
        self.assertEqual(facility.area, "Keffi")

    def test_finds_without_demo_suffix_and_case_insensitive(self):
        facility = get_facility("lifeline oxygen hub")
        self.assertIsNotNone(facility)
        self.assertEqual(facility.area, "Abuja")

    def test_unknown_name_returns_none(self):
        self.assertIsNone(get_facility("No Such Depot"))
        self.assertIsNone(get_facility(""))


class TestCliSmoke(unittest.TestCase):
    def test_cli_example_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--example"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("Unity Oxygen Depot (DEMO)", result.stdout)
        self.assertIn("Lifeline Oxygen Hub (DEMO)", result.stdout)
        self.assertIn("LOW", result.stdout)
        self.assertIn("DEMO data", result.stdout)

    def test_cli_example_json_runs(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--example", "--json"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        data = json.loads(result.stdout)
        self.assertTrue(data["demo"])
        self.assertEqual(data["cylinder_size"], "large")
        self.assertEqual(data["urgency"], "critical")
        self.assertEqual(data["usable_count"], 2)
        self.assertTrue(all(r["demo"] for r in data["results"]))

    def test_cli_direct_flags_run(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"),
             "--size", "small", "--area", "Keffi", "--distance", "10"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("Small cylinder (5 L)", result.stdout)
        self.assertIn("Unity Oxygen Depot (DEMO)", result.stdout)

    def test_cli_invalid_size_fails(self):
        result = subprocess.run(
            [sys.executable, str(HERE / "cli.py"), "--size", "jumbo"],
            capture_output=True, text=True, cwd=HERE,
        )
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
