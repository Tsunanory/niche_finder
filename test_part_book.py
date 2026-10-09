import part_book as M
import finder

import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch


NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)


def add_row(con, run_at, keyword, **cells):
    row = dict(run_at=finder.stamp(run_at), keyword=keyword, found=0,
               blacklisted=0, ta=0, live_or_bad=0, too_short=0,
               qualified=0, channels=0, anomalies=0, cut=0)
    if "window_from" in cells:
        row.update(searches=1, probe=0, exhausted=1, let_go=0, on_topic=0,
                   views_n=0, views_sum=0, ratio_n=0, ratio_sum=0,
                   new_anomalies=0, crawl_anomalies=0, core=None,
                   core_anomalies=0, core_fresh=0, arch=0,
                   arch_luck=None, head_found=0, head_new=0, deep_new=0)
    row.update(cells)
    for key in ("window_from", "window_to"):
        if isinstance(row.get(key), datetime):
            row[key] = finder.stamp(row[key])
    con.execute("INSERT INTO funnel (%s) VALUES (%s)" %
                (", ".join(row), ", ".join("?" for _ in row)), tuple(row.values()))


class MigrationTest(unittest.TestCase):
    def test_old_rows_survive_idempotent_migration_with_empty_new_cells(self):
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        finder.prepare(con)
        add_row(con, NOW, "old phrase", found=12, qualified=8, cut=1)
        M.prepare_v5(con)
        M.prepare_v5(con)
        columns = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
        self.assertEqual(len(columns), 32)
        self.assertNotIn("total_est", columns)
        self.assertTrue({name for name, _ in M.FUNNEL_V5} <= columns)
        values = con.execute("SELECT %s FROM funnel" % ", ".join(n for n, _ in M.FUNNEL_V5)).fetchone()
        self.assertTrue(all(v is None for v in values))
        self.assertEqual(M.phrase_rows(con), ([], {}))
        name, widths, rows = M.phrase_sheet_of(con)
        self.assertEqual((name, len(widths), rows[0]), ("Фразы", 27, M.PHRASE_HEAD))
        self.assertEqual(len(rows[1]), 27)
        self.assertEqual(rows[1][:3], [finder.label(finder.stamp(NOW)), "old phrase", finder.label(finder.stamp(NOW))[:10]])
        self.assertEqual(rows[1][3:9], [None] * 6)
        self.assertEqual(rows[1][9:18], [12, 0, 0, 0, 0, 8, 0, 0, "да"])
        self.assertEqual(rows[1][18:], [None] * 9)
        con.execute("INSERT INTO video_views VALUES (?, ?, ?, ?, ?)", (finder.stamp(NOW), "v", 2.5, 100, 1))
        M.prepare_v5(con)
        self.assertEqual(tuple(con.execute("SELECT age, views, full FROM video_views").fetchone()), (2.5, 100, 1))


class BookTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        M.prepare_v5(self.con)

    def test_running_totals_keep_per_visit_copies_and_count_only_known_sizes(self):
        old = NOW - timedelta(days=5)
        add_row(self.con, NOW, "a", window_from=NOW - timedelta(days=2), window_to=NOW,
                searches=2, found=100, exhausted=0, views_n=1, views_sum=900,
                ratio_n=1, ratio_sum=3)
        add_row(self.con, old, "b", window_from=old - timedelta(days=1), window_to=old,
                found=7, core=7)
        add_row(self.con, old, "a", window_from=old - timedelta(days=3), window_to=old,
                found=12, core=6, views_n=2, views_sum=301, ratio_n=2, ratio_sum=3)
        rows, last = M.phrase_rows(self.con)
        self.assertEqual([(r["run_at"], r["keyword"]) for r in rows],
                         [(finder.stamp(old), "a"), (finder.stamp(old), "b"), (finder.stamp(NOW), "a")])
        self.assertEqual(rows[0]["t"], dict(run_at=finder.stamp(old), searches=1, found=12,
                         views_n=2, views_sum=301, ratio_n=2, ratio_sum=3,
                         ex_found=6, ex_days=3, best=4))
        self.assertEqual(last["a"], dict(run_at=finder.stamp(NOW), searches=3, found=112,
                         views_n=3, views_sum=1201, ratio_n=3, ratio_sum=6,
                         ex_found=6, ex_days=3, best=50))
        self.assertEqual(last["b"]["found"], 7)
        self.assertEqual(M.phrase_rows(self.con, until=finder.stamp(old))[1]["a"], rows[0]["t"])
        last["a"]["found"] = 999
        self.assertEqual(rows[-1]["t"]["found"], 112)

    def test_typical_rate_uses_active_known_phrase_median_including_boundary(self):
        last = {
            "a": dict(run_at=finder.stamp(NOW), ex_found=2, ex_days=1),
            "b": dict(run_at=finder.stamp(NOW - timedelta(days=30)), ex_found=12, ex_days=2),
            "stale": dict(run_at=finder.stamp(NOW - timedelta(days=30, seconds=1)), ex_found=999, ex_days=1),
            "unknown": dict(run_at=finder.stamp(NOW), ex_found=0, ex_days=0),
        }
        self.assertEqual(M.typical_rate(last), 4)
        self.assertEqual(M.typical_rate({}), 0.0)
        self.assertEqual(M.typical_rate({"unknown": last["unknown"]}), 0.0)

    def test_memory_uses_newest_visit_and_cumulative_score_weights(self):
        for run, end, found, core, exhausted, probe, cut in [
            (NOW - timedelta(days=3), NOW - timedelta(days=5), 20, 20, 1, 0, 0),
            (NOW, NOW - timedelta(days=2), 45, None, 0, 0, 1),
        ]:
            add_row(self.con, run, "a", window_from=end - timedelta(days=1), window_to=end,
                    found=found, core=core, exhausted=exhausted, probe=probe, cut=cut,
                    ratio_n=5, ratio_sum=10)
        add_row(self.con, NOW, "b", window_from=NOW - timedelta(days=32),
                window_to=NOW - timedelta(days=2), found=3, core=3, probe=1)
        add_row(self.con, NOW, "legacy")
        rows, last = M.phrase_rows(self.con)
        memory, weights = M.search_memory(self.con)
        self.assertEqual(set(memory), {"a", "b"})
        self.assertEqual(M.visit_of(rows[-2]), {
            "from": NOW - timedelta(days=3), "to": NOW - timedelta(days=2),
            "found": 45, "exhausted": False, "probe": False, "cut": True})
        for keyword in ("a", "b"):
            row = next(r for r in reversed(rows) if r["keyword"] == keyword)
            self.assertEqual(memory[keyword], M.cursor_after(M.visit_of(row)))
            self.assertAlmostEqual(weights[keyword], M.weight_of(M.key_score(last[keyword], M.typical_rate(last))))
        self.assertEqual(memory["a"]["cursor"], NOW - timedelta(days=3))
        self.assertFalse(memory["a"]["wide"])
        self.assertEqual(memory["b"]["length"], 7)

    def test_sheet_keeps_first_added_date_and_active_unsearched_totals(self):
        old = NOW - timedelta(days=40)
        previous = NOW - timedelta(days=30)
        add_row(self.con, old, "quiet")
        add_row(self.con, previous, "quiet", window_from=previous - timedelta(days=7),
                window_to=previous, found=9, core=9, views_n=2, views_sum=301)
        stale = previous - timedelta(seconds=1)
        add_row(self.con, stale, "stale", window_from=stale - timedelta(days=1), window_to=stale)
        add_row(self.con, NOW, "current", window_from=NOW - timedelta(days=1), window_to=NOW, found=1, core=1)
        name, widths, table = M.phrase_sheet_of(self.con)
        self.assertEqual((name, widths, table[0]), ("Фразы", M.PHRASE_WIDTHS, M.PHRASE_HEAD))
        self.assertTrue(all(len(r) == 27 for r in table))
        latest = {r[1]: r for r in table[1:] if r[0] == finder.label(finder.stamp(NOW))}
        self.assertEqual(set(latest), {"current", "quiet"})
        quiet = latest["quiet"]
        self.assertEqual(quiet[2], finder.label(finder.stamp(old))[:10])
        self.assertEqual(quiet[3:8], [1, 9, 2, 150, None])
        self.assertEqual(quiet[9:19], [None] * 9 + [0])
        self.assertEqual({r[2] for r in table[1:] if r[1] == "quiet"}, {quiet[2]})
        self.assertIsNone(latest["current"][6])

    def test_latest_sheet_includes_active_legacy_only_phrases(self):
        first = NOW - timedelta(days=30)
        add_row(self.con, first, "legacy", found=17)
        add_row(self.con, first - timedelta(seconds=1), "stale legacy", found=99)
        add_row(self.con, NOW, "new", window_from=NOW - timedelta(days=1), window_to=NOW)
        latest = {r[1]: r for r in M.phrase_sheet_of(self.con)[2][1:]
                  if r[0] == finder.label(finder.stamp(NOW))}
        self.assertEqual(set(latest), {"new", "legacy"})
        row = latest["legacy"]
        self.assertEqual(len(row), 27)
        self.assertEqual(row[2], finder.label(finder.stamp(first))[:10])
        # Totals start at v5, so no v5 visits mean zero, not 17 old videos.
        self.assertEqual(row[3:9], [0, 0, 0, None, None, 1.0])
        self.assertEqual(row[18], 0)
        self.assertEqual(row[-1], "")

    def test_sheet_sorts_raw_run_time_then_arch_luck_score_and_phrase(self):
        common = dict(window_from=NOW - timedelta(days=1), window_to=NOW, found=4,
                      core=4, ratio_n=10, ratio_sum=10)
        for phrase, fields in [
            ("plain-b", {}), ("arch-b", dict(arch=1, arch_luck=.1)),
            ("strong", dict(ratio_sum=30)), ("arch-a", dict(arch=1, arch_luck=.01)),
            ("plain-a", {}),
        ]:
            add_row(self.con, NOW, phrase, **(common | fields))
        add_row(self.con, NOW - timedelta(days=1), "old", **(common | dict(arch=1, arch_luck=0)))
        # Equal display labels cannot collapse runs or change their chronological order.
        with patch.object(M, "label", return_value="2026-10-09 00.00"):
            table = M.phrase_sheet_of(self.con)[2]
        self.assertEqual([r[1] for r in table[1:]],
                         ["arch-a", "arch-b", "strong", "old", "plain-a", "plain-b", "old"])
        self.assertEqual([table[1][25], table[2][25]], ["да (случайно в 1%)", "да (случайно в 10%)"])

    def test_sheet_reports_completeness_and_renamed_growth(self):
        for i in range(4):
            end = NOW - timedelta(days=21 - 7 * i)
            add_row(self.con, end, "growing", window_from=end - timedelta(days=7), window_to=end,
                    found=14 if i < 2 else 28, core=14 if i < 2 else 28)
        add_row(self.con, NOW, "topic", window_from=NOW - timedelta(days=2), window_to=NOW,
                found=50, core=6, exhausted=0)
        add_row(self.con, NOW, "sample", window_from=NOW - timedelta(days=1), window_to=NOW,
                found=50, exhausted=0)
        table = M.phrase_sheet_of(self.con)[2]
        latest = {r[1]: r for r in table[1:] if r[0] == finder.label(finder.stamp(NOW))}
        self.assertEqual(table[0][-1], "Рост числа новых видео")
        self.assertEqual(latest["growing"][21:23], ["да", 4.0])
        self.assertEqual(latest["growing"][-1], 2.0)
        self.assertEqual(latest["topic"][21:23], ["по теме", 3.0])
        self.assertEqual(latest["sample"][21:23], ["нет", None])
        self.assertEqual(latest["sample"][-1], "")

    def test_old_cumulative_cells_stay_fixed_when_typical_rate_changes(self):
        old = NOW - timedelta(days=1)
        add_row(self.con, old, "a", window_from=old - timedelta(days=1), window_to=old,
                found=2, core=2, views_n=3, views_sum=601, ratio_n=3, ratio_sum=9)
        before = M.phrase_sheet_of(self.con)[2][1]
        add_row(self.con, NOW, "b", window_from=NOW - timedelta(days=1), window_to=NOW,
                found=100, core=100)
        after = next(r for r in M.phrase_sheet_of(self.con)[2][1:]
                     if r[:2] == before[:2])
        self.assertEqual(after[:8], before[:8])
        self.assertEqual(after[9:], before[9:])
        self.assertNotEqual(after[8], before[8])

    def test_scorecard_empty_and_legacy_only_are_silent(self):
        self.assertEqual(M.scorecard(self.con), [])
        self.assertEqual(M.channel_lines(self.con, NOW), (None, None))
        add_row(self.con, NOW, "legacy")
        self.assertEqual(M.scorecard(self.con), [])

    def test_scorecard_uses_only_rows_with_known_topic_counts(self):
        for keyword, found, on_topic in [("known", 10, 8), ("unknown", 5, None)]:
            add_row(self.con, NOW, keyword, window_from=NOW - timedelta(days=1), window_to=NOW,
                    found=found, on_topic=on_topic)
        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 5."))
        self.assertEqual(line, "Итоги 5. В этом запуске все слова фразы есть у 80% найденных видео; меньше всего у: known (80%)")

    def test_nullable_v5_metrics_do_not_break_scorecard_or_sheet(self):
        cells = {key: None for key, _ in M.FUNNEL_V5}
        cells.update(window_from=NOW - timedelta(days=1), window_to=NOW)
        add_row(self.con, NOW, "nullable", found=5, **cells)
        lines = M.scorecard(self.con)
        self.assertEqual([int(s.split('.')[0].split()[-1]) for s in lines], [1, 2, 3, 4])
        self.assertIn("последние 7 суток 0, на 100 поисков 0.0 (поисков 0)", lines[0])
        self.assertEqual(M.phrase_rows(self.con)[1]["nullable"]["searches"], 0)
        row = M.phrase_sheet_of(self.con)[2][1]
        self.assertEqual(len(row), 27)
        self.assertEqual(row[18], 0)

    def test_incomplete_window_is_displayed_as_legacy_and_not_scored(self):
        add_row(self.con, NOW, "partial", window_from=NOW - timedelta(days=1), window_to=None)
        self.assertEqual(M.phrase_rows(self.con), ([], {}))
        self.assertEqual(M.scorecard(self.con), [])
        row = M.phrase_sheet_of(self.con)[2][1]
        self.assertEqual(len(row), 27)
        self.assertEqual(row[3:9], [None] * 6)
        self.assertEqual(row[18:], [None] * 9)
    def test_scorecard_reports_numeric_week_month_windows_flags_and_pages(self):
        end = NOW - timedelta(days=2)
        for phrase, days, cells in [
            ("narrow", 2, dict(found=10, core=10, new_anomalies=2, crawl_anomalies=1,
                               core_fresh=1, arch=1, arch_luck=.1, on_topic=8)),
            ("topic", 3, dict(found=60, core=6, searches=2, exhausted=0, new_anomalies=1,
                              crawl_anomalies=1, let_go=2.5, core_fresh=1, on_topic=6,
                              head_found=50, head_new=1, deep_new=1)),
            ("sample", 1, dict(found=100, searches=2, exhausted=0, new_anomalies=4,
                               on_topic=20, head_found=50, head_new=3, deep_new=1)),
            ("retry", 4, dict(found=40, exhausted=0, let_go=1)),
            ("probe", 30, dict(found=1, core=1, probe=1, new_anomalies=99, on_topic=1)),
        ]:
            add_row(self.con, NOW, phrase, window_from=end - timedelta(days=days), window_to=end, **cells)
        prior = NOW - timedelta(days=8)
        add_row(self.con, prior, "prior", window_from=prior - timedelta(days=4),
                window_to=prior - timedelta(days=2), found=10, core=10, searches=2, new_anomalies=2)
        stale = NOW - timedelta(days=31)
        add_row(self.con, stale, "stale", window_from=stale - timedelta(days=1), window_to=stale,
                found=999, new_anomalies=999)
        lines = M.scorecard(self.con)
        self.assertEqual([int(s.split('.')[0].split()[-1]) for s in lines], [1, 2, 3, 4, 5, 9])
        self.assertIn("последние 7 суток 9, на 100 поисков 150.0 (поисков 6)", lines[0])
        self.assertIn("7 суток до них 2, на 100 поисков 100.0 (поисков 2)", lines[0])
        self.assertIn("87.5 против 28.6; на 100 поисков 140.0 против 133.3; находок всего 7 против 4", lines[1])
        self.assertIn("Окна за 7 суток (5): кончились по словам Google 2; по теме, оценка 1; выборка (окно в сутки не дочитано) 1; недочитано и взято заново 1", lines[2])
        self.assertIn("пропущено суток (пауза дольше 30 суток) 3.5; отстают больше чем на сутки: 3 фраз; больше всех retry, на 3", lines[2])
        self.assertIn("Малых выдач за 28 суток 4, из них со свежей аномалией 2, архианомалий 1 (25% малых)", lines[3])
        self.assertIn("у 17% найденных видео; меньше всего у: retry (0%), topic (10%), sample (20%)", lines[4])
        self.assertIn("(2 окон): первая страница: видео 100, новых аномалий 4 (40.0 на 1000); вторая и дальше: видео 60, новых аномалий 2 (33.3 на 1000)", lines[5])

    def test_scorecard_compares_thirds_only_after_nine_historical_phrases(self):
        old = NOW - timedelta(days=14)
        for i in range(8):
            add_row(self.con, old, "p%d" % i, window_from=old - timedelta(days=1), window_to=old,
                    found=10, core=10)
        add_row(self.con, NOW, "p0", window_from=NOW - timedelta(days=1), window_to=NOW,
                found=100, core=100, new_anomalies=1)
        self.assertFalse(any(s.startswith("Итоги 6.") for s in M.scorecard(self.con)))
        add_row(self.con, old, "p8", window_from=old - timedelta(days=1), window_to=old,
                found=10, core=10)
        for i in range(1, 9):
            add_row(self.con, NOW, "p%d" % i, window_from=NOW - timedelta(days=1), window_to=NOW,
                    found=100, core=100, new_anomalies=3 if i == 8 else 0)
        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 6."))
        self.assertIn("верхняя треть фраз (3) дала 10.0, нижняя (3) 3.3", line)
        self.assertIn("находок в обеих третях 4", line)

    def test_channel_lines_use_first_source_latest_subscribers_and_age_bounds(self):
        for channel, age, first_subs, latest_subs, top, source in [
            ("grown", 28, 1000, 1300, 1000, finder.FROM_SEARCH),
            ("star", 14, 1000, 1299, 999, "https://example.test/seed"),
            ("unknown_top", 20, 1000, 1500, None, None),
            ("not_revisited", 20, 1000, None, 1000, finder.FROM_SEARCH),
            ("too_old", 29, 1000, 2000, 1000, finder.FROM_SEARCH),
            ("too_young", 13, 1000, 2000, 1000, "https://example.test/seed"),
        ]:
            first = finder.stamp(NOW - timedelta(days=age))
            self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (first, channel, "https://example.test/" + channel, first_subs, first, top, source))
            if latest_subs is not None:
                self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (finder.stamp(NOW), channel, "https://example.test/" + channel, latest_subs, first, 9999, finder.FROM_SEARCH))
        self.assertEqual(M.channel_lines(self.con, NOW), ((3, 2, 2), (3, 2, 40.0)))
        add_row(self.con, NOW, "current", window_from=NOW - timedelta(days=1), window_to=NOW)
        lines = M.scorecard(self.con)
        self.assertIn("Итоги 7. Каналы-находки, впервые увиденные 14-28 суток назад: 3; у 2 подписчиков стало больше на 30% и более; без «*» при первой встрече 2", lines)
        self.assertIn("Итоги 8. Каналы-находки за 28 суток, впервые увиденные: поиском 3, обходом 2 (доля обхода 40%)", lines)


if __name__ == "__main__":
    unittest.main()
