"""Per-metro distance limits (1a) and metro-from-own-location (1b).

Real cases, taken from the 2026-10-11 and 2026-11-29 runs where the crawl
filed a studio under whichever metro it happened to be searching.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from processors.metro_assign import (  # noqa: E402
    UNLOCATED, address_city_state, assign_metros, build_city_index,
    decide_metro, haversine_km, load_metros,
)
from processors.quality_gate import check_studio_locations  # noqa: E402

REPO = Path(__file__).resolve().parent.parent.parent
METROS_PATH = REPO / "data" / "metros.json"
METROS = load_metros(METROS_PATH)
BY_ID = {m["metro"]: m for m in METROS}

# Minimal crawl-city lists in scrape.ALL_METROS shape (the real list is bigger).
CITY_INDEX = build_city_index([
    {"id": "denver_co", "state": "CO", "cities": ["Denver", "Aurora"]},
    {"id": "chicago_il", "state": "IL", "cities": ["Chicago", "Aurora"]},
    {"id": "philadelphia_pa", "state": "PA", "cities": ["Philadelphia", "Media"]},
])


def point_due_north(metro_id, km):
    """A coordinate `km` due north of a metro's centre."""
    m = BY_ID[metro_id]
    return m["lat"] + km / 111.195, m["lng"]


def rec(sid, metro, lat=None, lng=None, address=None, name=None):
    return {"id": sid, "name": name or sid, "metro": metro, "city": "X",
            "state": BY_ID[metro]["state"], "lat": lat, "lng": lng, "address": address}


class TestConfig(unittest.TestCase):
    def test_every_metro_has_a_sourced_limit_at_most_120km(self):
        self.assertEqual(len(METROS), 11)
        for m in METROS:
            self.assertLessEqual(m["maxKm"], 120, m["metro"])
            self.assertGreaterEqual(m["maxKm"], 50, m["metro"])
            self.assertIn("MSA", m["limitSource"], m["metro"])
            self.assertIn(m["state"], m["allowedStates"], m["metro"])

    def test_philadelphia_lists_its_four_msa_states(self):
        self.assertEqual(set(BY_ID["philadelphia_pa"]["allowedStates"]), {"PA", "NJ", "DE", "MD"})

    def test_missing_limit_is_refused(self):
        bad = [dict(METROS[0])]
        del bad[0]["maxKm"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(bad, f)
        with self.assertRaises(ValueError):
            load_metros(Path(f.name))


class TestQualityGateLimits(unittest.TestCase):
    """1a: just inside passes, just outside fails, wrong state fails."""

    def check(self, studios):
        return check_studio_locations(studios, METROS_PATH)

    def test_just_inside_each_metro_limit_passes(self):
        for mid, m in BY_ID.items():
            lat, lng = point_due_north(mid, m["maxKm"] - 0.5)
            r = self.check([rec("s", mid, lat, lng)])
            self.assertEqual(r["aborts"], [], mid)

    def test_just_outside_each_metro_limit_fails(self):
        for mid, m in BY_ID.items():
            lat, lng = point_due_north(mid, m["maxKm"] + 0.5)
            r = self.check([rec("s", mid, lat, lng)])
            self.assertEqual(len(r["aborts"]), 1, mid)

    def test_wrong_state_fails_even_when_close(self):
        m = BY_ID["denver_co"]
        r = self.check([rec("s", "denver_co", m["lat"], m["lng"],
                            "1409 S Fern St Ste A, Arlington, VA 22202")])
        self.assertEqual(len(r["aborts"]), 1)

    def test_cross_state_metro_accepts_its_listed_states(self):
        # Cherry Hill NJ and Wilmington DE are both in the Philadelphia MSA.
        r = self.check([
            rec("a", "philadelphia_pa", 39.9349, -75.0307, "2000 Route 38, Cherry Hill, NJ 08002"),
            rec("b", "philadelphia_pa", 39.7447, -75.5484, "100 W 10th St, Wilmington, DE 19801"),
        ])
        self.assertEqual(r["aborts"], [])

    def test_68km_dfw_studio_now_passes_but_68km_philadelphia_does_not(self):
        lat, lng = point_due_north("dallas_fort_worth_tx", 68)
        self.assertEqual(self.check([rec("s", "dallas_fort_worth_tx", lat, lng)])["aborts"], [])
        lat, lng = point_due_north("philadelphia_pa", 68)
        self.assertEqual(len(self.check([rec("s", "philadelphia_pa", lat, lng)])["aborts"]), 1)


class TestAssignMetro(unittest.TestCase):
    """1b: the metro comes from the studio, never from the search."""

    def test_sweathouz_virginia_found_while_scraping_denver_is_out_of_coverage(self):
        # Real record from the 2026-10-11 run (Google Maps place link coords).
        s = rec("sweathouz-national-landing-contrast-therapy-studio-aurora", "denver_co",
                38.8605162, -77.0560281, "1409 S Fern St Ste A, Arlington, VA 22202",
                "SweatHouz National Landing Contrast Therapy Studio")
        kept, moved, ooc = assign_metros([s], METROS, CITY_INDEX)
        self.assertEqual(kept, [])
        self.assertEqual(len(ooc), 1)
        self.assertEqual(ooc[0]["crawl_metro"], "denver_co")
        self.assertIn("km from nearest metro", ooc[0]["reason"])

    def test_stamped_state_does_not_rescue_a_virginia_studio(self):
        # The same studio as the pre-fix geocoder wrote it: "Arlington, CO 22202".
        s = rec("x", "denver_co", 38.8605162, -77.0560281, "1409 S Fern St Ste A, Arlington, CO 22202")
        self.assertIsNone(decide_metro(s, METROS, CITY_INDEX)[0])

    def test_maryland_sweathouz_found_while_scraping_denver_is_out_of_coverage(self):
        s = rec("sweathouz-pike-and-rose", "denver_co", 39.0489249, -77.1184095,
                "11564 Old Georgetown Rd, North Bethesda, MD 20852")
        self.assertIsNone(decide_metro(s, METROS, CITY_INDEX)[0])

    def test_fort_collins_is_out_of_denver(self):
        s = rec("recovery-studio-spa-aurora", "denver_co", 40.5219848, -105.0576542,
                "1112 Oakridge Dr Ste 105, Fort Collins, CO 80528")
        mid, reason = decide_metro(s, METROS, CITY_INDEX)
        self.assertIsNone(mid)
        self.assertIn("Denver", reason)

    def test_studio_found_under_wrong_covered_metro_is_moved(self):
        # A Naperville IL studio surfaced by a Denver "Aurora" search.
        s = rec("x", "denver_co", 41.7508, -88.1535, "2555 W 75th St #125, Naperville, IL 60540")
        kept, moved, ooc = assign_metros([s], METROS, CITY_INDEX)
        self.assertEqual(kept[0]["metro"], "chicago_il")
        self.assertEqual(kept[0]["state"], "IL")
        self.assertEqual(kept[0]["city"], "Naperville")
        self.assertEqual(moved[0]["from"], "denver_co")

    def test_nearest_metro_wins_where_limits_overlap(self):
        # Fort Worth is inside DFW's limit and (barely) nowhere else; Round Rock is Austin.
        self.assertEqual(decide_metro(rec("x", "austin_tx", 32.7555, -97.3308), METROS)[0],
                         "dallas_fort_worth_tx")
        self.assertEqual(decide_metro(rec("x", "dallas_fort_worth_tx", 30.5083, -97.6789), METROS)[0],
                         "austin_tx")

    def test_correctly_filed_studio_is_unchanged(self):
        s = rec("naosu", "denver_co", 39.7530, -104.9930, "2601 Larimer St, Denver, CO 80205")
        kept, moved, ooc = assign_metros([s], METROS, CITY_INDEX)
        self.assertEqual((len(kept), moved, ooc), (1, [], []))
        self.assertEqual(kept[0]["metro"], "denver_co")

    def test_no_coords_uses_city_and_state(self):
        self.assertEqual(decide_metro(rec("x", "denver_co", address="1 Main St, Aurora, IL 60505"),
                                      METROS, CITY_INDEX)[0], "chicago_il")
        self.assertEqual(decide_metro(rec("x", "chicago_il", address="1 Main St, Aurora, CO 80012"),
                                      METROS, CITY_INDEX)[0], "denver_co")

    def test_no_coords_unknown_city_is_out_of_coverage(self):
        self.assertIsNone(decide_metro(rec("x", "denver_co", address="1 Main St, Scranton, PA 18509"),
                                       METROS, CITY_INDEX)[0])

    def test_no_location_at_all(self):
        s = rec("sweathouz-denver-denver", "denver_co")
        self.assertEqual(decide_metro(s, METROS, CITY_INDEX), (None, UNLOCATED))
        # Fresh crawl: not published.
        self.assertEqual(len(assign_metros([dict(s)], METROS, CITY_INDEX)[2]), 1)
        # Already published: kept and reported, never silently removed.
        unl = []
        kept, _, ooc = assign_metros([dict(s)], METROS, CITY_INDEX, keep_unlocated=True, unlocated=unl)
        self.assertEqual((len(kept), ooc, len(unl)), (1, [], 1))

    def test_address_parse(self):
        self.assertEqual(address_city_state("1409 S Fern St Ste A, Arlington, VA 22202"), ("Arlington", "VA"))
        self.assertEqual(address_city_state("2555 W 75th St #125, Naperville, IL"), ("Naperville", "IL"))
        self.assertEqual(address_city_state("12401 SW 134th Ct"), (None, None))

    def test_haversine_sanity(self):
        # Denver → Fort Collins ≈ 87 km (the value the gate logged).
        self.assertAlmostEqual(haversine_km(39.7392, -104.9903, 40.5219848, -105.0576542), 87, delta=1)


class TestGeocoderUsesTrueState(unittest.TestCase):
    def test_reverse_geocode_state_beats_stamped_state(self):
        from processors.geocoder import _compose_address
        rev = {"city": "Arlington", "postcode": "22202", "ISO3166-2-lvl4": "US-VA"}
        self.assertEqual(_compose_address("1409 S Fern St", rev, "CO"), "1409 S Fern St, Arlington, VA 22202")

    def test_coordinate_sanity_is_any_covered_metro_not_the_search_metro(self):
        from processors.geocoder import _in_metro_bbox
        self.assertTrue(_in_metro_bbox(41.7508, -88.1535, "denver_co"))    # Naperville
        self.assertFalse(_in_metro_bbox(38.8605, -77.0560, "denver_co"))   # Arlington VA


class TestRegistryRename(unittest.TestCase):
    def test_rename_repoints_every_key_and_avoids_collisions(self):
        from processors.identity import SlugRegistry
        reg = SlugRegistry({"place:a": "old-slug", "addr:x|1 main": "old-slug", "place:b": "new-slug"})
        new = reg.rename("old-slug", "new-slug")
        self.assertEqual(new, "new-slug-2")
        self.assertEqual(reg.mapping["place:a"], "new-slug-2")
        self.assertEqual(reg.mapping["addr:x|1 main"], "new-slug-2")
        self.assertEqual(reg.mapping["place:b"], "new-slug")


if __name__ == "__main__":
    unittest.main()
