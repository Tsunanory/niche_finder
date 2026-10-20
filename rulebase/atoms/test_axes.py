"""Tests for the axis vocabulary (axes.json, contract 02 §6) and the title matcher in meta.py. Synthetic titles only.

python3 -m unittest discover -s rulebase/atoms -p 'test_axes.py' -v
"""
import json
import unittest
from pathlib import Path

import meta

SEASON = ("new_year new_years_eve mlk_day valentines presidents_day st_patricks easter mothers_day memorial_day fathers_day "
          "juneteenth july_4th summer back_to_school labor_day autumn halloween thanksgiving black_friday winter christmas_eve "
          "christmas hanukkah kwanzaa spring").split()
FUNCTION = ("sleep study reading work_focus driving relax morning_coffee late_night rain_cozy cooking workout meditation_yoga "
            "date_night party gaming cleaning spa_massage baby_sleep").split()
MOOD = ("calm sad romantic sensual dark dreamy happy uplifting nostalgic energetic playful_slow mysterious epic").split()

SAMPLES = {  # one title per tag: guards against a dead tag
    "new_year": "Happy New Year Jazz", "new_years_eve": "New Year's Eve Party Mix", "mlk_day": "MLK Day Soul",
    "valentines": "Valentine's Day Piano", "presidents_day": "Presidents Day Weekend Mix", "st_patricks": "St. Patrick's Day Folk",
    "easter": "Easter Sunday Piano", "mothers_day": "Mother's Day Piano", "memorial_day": "Memorial Day Weekend Mix",
    "fathers_day": "Father's Day Blues", "juneteenth": "Juneteenth Soul", "july_4th": "4th of July Picnic",
    "summer": "Summer Afternoon Jazz", "back_to_school": "Back to School Piano", "labor_day": "Labor Day BBQ Mix",
    "autumn": "Autumn Leaves Piano", "halloween": "Spooky Halloween Jazz", "thanksgiving": "Thanksgiving Dinner Jazz",
    "black_friday": "Black Friday Chill", "winter": "Winter Cabin Jazz", "christmas_eve": "Christmas Eve Piano",
    "christmas": "Christmas Carols Mix", "hanukkah": "Hanukkah Songs", "kwanzaa": "Kwanzaa Celebration Songs",
    "spring": "Spring Morning Piano",
    "sleep": "Deep Sleep Piano", "study": "Study Music", "reading": "Reading Nook Jazz", "work_focus": "Deep Focus Mix",
    "driving": "Night Drive Mix", "relax": "Relaxing Jazz", "morning_coffee": "Morning Coffee Jazz",
    "late_night": "Late Night Jazz", "rain_cozy": "Rainy Day Cozy Mix", "cooking": "Cooking Playlist", "workout": "Workout Mix",
    "meditation_yoga": "Yoga and Meditation", "date_night": "Date Night R&B", "party": "House Party Mix",
    "gaming": "Gaming Chill", "cleaning": "Cleaning Playlist", "spa_massage": "Spa Massage Music", "baby_sleep": "Baby Sleep Lullaby",
    "calm": "Calm Piano", "sad": "Sad Piano", "romantic": "Romantic Piano", "sensual": "Sensual R&B", "dark": "Dark Jazz",
    "dreamy": "Dreamy Mix", "happy": "Happy Songs", "uplifting": "Uplifting Piano", "nostalgic": "Nostalgic 70s Soul",
    "energetic": "Energetic Mix", "playful_slow": "Playful Lazy Jazz", "mysterious": "Mysterious Ambient", "epic": "Epic Mix",
}


def tags(title):
    return meta.axis_tags(title)


class AxesFile(unittest.TestCase):
    axes = json.loads((Path(meta.__file__).parent / "axes.json").read_text())

    def test_exactly_three_axes_with_section_6_tags_in_order(self):
        self.assertEqual(list(self.axes), ["season", "function", "mood"])
        self.assertEqual(list(self.axes["season"]), SEASON)
        self.assertEqual(list(self.axes["function"]), FUNCTION)
        self.assertEqual(list(self.axes["mood"]), MOOD)

    def test_words_are_nonempty_lowercase_and_unique_across_all_tags(self):
        seen = {}
        for axis, d in self.axes.items():
            for tag, words in d.items():
                self.assertTrue(words, tag)
                for w in words:
                    self.assertEqual(w, w.lower().strip(), (tag, w))
                    self.assertNotIn(w, seen, f"{w!r} under {tag} and {seen.get(w)}")
                    seen[w] = tag

    def test_every_tag_has_a_sample_title_that_tags_it(self):
        self.assertEqual(set(SAMPLES), set(SEASON + FUNCTION + MOOD))
        for tag, title in SAMPLES.items():
            axis = next(a for a, d in self.axes.items() if tag in d)
            self.assertIn(tag, tags(title)[axis], (tag, title))


class Matcher(unittest.TestCase):
    def test_false_friends_are_not_tagged(self):
        self.assertEqual(tags("Santana Latin Blues")["season"], [])
        self.assertEqual(tags("South Carolina Nights")["season"], [])
        self.assertEqual(tags("Springsteen Style Road")["season"], [])
        self.assertEqual(tags("Waterfall Piano")["season"], [])

    def test_fall_asleep_is_sleep_not_autumn(self):
        t = tags("Fall Asleep Fast")
        self.assertEqual(t["season"], [])
        self.assertIn("sleep", t["function"])

    def test_fall_vibes_is_autumn(self):
        self.assertEqual(tags("Cozy Fall Vibes")["season"], ["autumn"])

    def test_fall_in_love_is_romantic_not_autumn(self):
        t = tags("Fall in Love Again")
        self.assertEqual(t["season"], [])
        self.assertIn("romantic", t["mood"])

    def test_christmas_1950_at_the_grand_hotel(self):
        self.assertEqual(tags("Christmas 1950 at the Grand Hotel"), {"season": ["christmas"], "function": [], "mood": []})

    def test_longest_match_wins_across_tags(self):
        self.assertEqual(tags("4th of July Picnic Jazz")["season"], ["july_4th"])  # not summer
        self.assertEqual(tags("Christmas Eve Piano")["season"], ["christmas_eve"])  # not christmas
        self.assertEqual(tags("New Year's Eve Party")["season"], ["new_years_eve"])  # not new_year
        self.assertNotIn("late_night", tags("Date Night R&B")["function"])
        self.assertEqual(tags("Silent Night Piano")["function"], [])  # christmas phrase, not late_night
        self.assertNotIn("dark", tags("Dark Academia Study")["mood"])
        self.assertNotIn("party", tags("Dinner Party Jazz")["function"])

    def test_noisy_words_were_pruned_after_the_corpus_check(self):
        # decades are not a mood; bare road/car/club are places or objects; "slow jams" is romantic R&B, not playful
        self.assertEqual(tags("70s Soul and 1980s Funk"), {"season": [], "function": [], "mood": []})
        self.assertEqual(tags("Country Road Car Club"), {"season": [], "function": [], "mood": []})
        self.assertEqual(tags("Slow Jams Mix")["mood"], ["romantic"])

    def test_several_non_nested_tags_can_co_occur(self):
        t = tags("Rainy Night Jazz for Studying")
        self.assertEqual(t["function"], ["study", "late_night", "rain_cozy"])  # section 6 order, not text order

    def test_case_hyphen_and_curly_apostrophe(self):
        self.assertEqual(tags("CHRISTMAS JAZZ")["season"], ["christmas"])
        self.assertEqual(tags("Back-to-School Focus")["season"], ["back_to_school"])
        self.assertEqual(tags("Mother’s Day Piano")["season"], ["mothers_day"])
        self.assertEqual(tags("Martin Luther King Day Soul")["season"], ["mlk_day"])
        self.assertEqual(tags("")["season"], [])
        self.assertEqual(tags(None)["mood"], [])


if __name__ == "__main__":
    unittest.main()
