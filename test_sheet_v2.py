"""Sheet v2: formats bound to header text, the help of every column, and the owner's lock on the columns of the Google Sheet.

The lock (owner's order, 2026-10-12): the format of a column never changes when another column is added, and no column
reaches the Google Sheet before the owner has approved it (sheet_columns.json).
"""
import json
import logging
import re
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import finder
import test_finder as T  # the RunCase fixtures; only the module is imported, so its tests are not collected twice

REPO = Path(__file__).resolve().parent
CONFIG = json.loads((REPO / "sheet_columns.json").read_text(encoding="utf-8"))["tabs"]
SAMPLE = {"Score": 47.0, "*": "", "Heat": 0.763, "Разгон": None, "Охват": 19.1, "Просмотры за сутки": None,
          "Стабильность": 0.0171, "Ссылка на канал": "https://www.youtube.com/@x", "Подписчики": 4720, "Возраст (дни)": 41,
          "Всего видео": 6, "Просмотры топ-видео": 90071, "Название топ-видео": "Rain", "Дата топ-видео": "2026-09-24",
          "Белый список ЦА": "США", "Найден через": "поиск", "Дата добавления": "2026-10-10",
          "Найден фразами": "a (1 видео в сутки)", "Score по просмотрам": 1046.6, "Лайков на 1000 просмотров": 0.5, "VPH": 5.3}
CODE_HEADS = {**{key: finder.ANOMALY_HEAD for key, _ in finder.CHANNEL_TABS}, "small": finder.SMALL_HEAD, "phrases": finder.PHRASE_HEAD,
              "suggest": finder.SUGGEST_HEAD, "help": finder.HELP_HEAD, "bots": finder.BOTS_HEAD}
WAITING = "В поиске с"  # the auto-keys column: in the code, listed as pending, not yet approved by the owner
WAITING_SAID = "Новая колонка «%s» (вкладка «Подсказки») ждёт одобрения владельца: в Google-таблицу не попадает" % WAITING
ASK_THE_OWNER = ("Новая колонка без разрешения владельца: %s. Сначала спросите владельца. Впишите заголовок в «pending» "
                 "файла sheet_columns.json и не переносите его в «approved» без слова владельца.")


def anomaly_sheet(head, name="Аномалии 1"):
    return name, [10] * len(head), [head, [SAMPLE.get(h, "extra") for h in head]]


def workbook(anomaly_head=None, suggest_head=None):
    """The `sheets` list push_sheets takes, with the heads of the code unless a test changes one."""
    head = anomaly_head or finder.ANOMALY_HEAD
    suggest = suggest_head or finder.SUGGEST_HEAD
    return [("Фразы", finder.PHRASE_WIDTHS, [finder.PHRASE_HEAD, [None] * len(finder.PHRASE_HEAD)]),
            ("Подсказки", finder.SUGGEST_WIDTHS, [suggest, ["term"] * len(suggest)]),
            *(anomaly_sheet(head, name) for _, name in finder.CHANNEL_TABS),  # «Все каналы», then the four tabs
            (finder.SMALL_TAB[1], finder.SMALL_WIDTHS, [finder.SMALL_HEAD]),  # «До монеты», as build_sheets puts it: no small channel rises, the header only
            (finder.BOTS_TAB[1], finder.BOTS_WIDTHS, [finder.BOTS_HEAD])]  # «Стали ботами»: no channel turned bot, the header only


def body_of(bodies, key):
    return next(b for b in bodies if b["key"] == key)


def last_push(calls):
    """The tabs the last push wrote, in order: it sends one tab a call and keeps the others, so the written tabs are the push."""
    return [t for call in calls for t in call["sheets"] if t["mode"] != "keep"][-(len(finder.SHEET_TABS) - 1):]


class SheetCase(unittest.TestCase):
    def setUp(self):
        finder.WARNED_COLUMNS.clear()
        self.addCleanup(finder.WARNED_COLUMNS.clear)


class HelpTest(unittest.TestCase):
    def test_every_header_of_every_tab_has_an_entry_and_no_entry_is_left_over(self):
        gs = (REPO / "sheets_webhook.gs").read_text(encoding="utf-8")
        lists_head = re.findall(r"'([^']+)'", re.search(r"const LISTS_HEAD = \[(.*?)\];", gs).group(1))
        self.assertEqual({group: list(columns) for group, columns in finder.COLUMN_HELP.items()},
                         {"anomalies": finder.ANOMALY_HEAD, "small": finder.SMALL_HEAD, "bots": finder.BOTS_HEAD, "runs": ["Вкладки"],
                          "lists": [*lists_head, "Дата добавления", "Как пользоваться"],
                          "phrases": finder.PHRASE_HEAD, "suggest": finder.SUGGEST_HEAD, "help": finder.HELP_HEAD,
                          "sync": finder.SYNC_HEAD})
        self.assertEqual(finder.RUN_HEAD, [*finder.ANOMALY_HEAD, *finder.COLUMN_HELP["runs"]])

    def test_each_entry_has_the_three_plain_russian_texts(self):
        for group, columns in finder.COLUMN_HELP.items():
            for header, texts in columns.items():
                with self.subTest(group=group, header=header):
                    self.assertEqual(len(texts), 3)
                    for text in texts:
                        self.assertTrue(text.strip() and re.search("[а-яА-Я]", text), text)

    def test_no_help_text_starts_like_a_link_or_a_formula(self):
        # the workbook turns a text that starts with https:// into =HYPERLINK(...), the Google Sheet too
        for group, columns in finder.COLUMN_HELP.items():
            for header, texts in columns.items():
                for text in texts:
                    self.assertFalse(text.startswith(("https://", "=", "+", "-", "@")), (group, header, text))

    def test_every_group_has_a_title_and_every_pushed_tab_a_group(self):
        self.assertEqual(set(finder.HELP_TITLES), set(finder.COLUMN_HELP))
        self.assertEqual(set(finder.TAB_GROUPS.values()) - {"runs"}, set(finder.COLUMN_HELP) - {"runs"})

    def test_the_help_sheet_has_one_row_per_column_and_the_texts_of_the_entry(self):
        name, widths, rows = finder.help_sheet()
        self.assertEqual((name, rows[0], len(widths)), ("Справка", finder.HELP_HEAD, len(finder.HELP_HEAD)))
        self.assertEqual(len(rows) - 1, sum(len(columns) for columns in finder.COLUMN_HELP.values()))
        self.assertTrue(all(len(row) == len(finder.HELP_HEAD) for row in rows))
        heat = next(row for row in rows if row[:2] == ["Все каналы, Аномалии 1–4", "Heat"])
        self.assertEqual(heat[2:], list(finder.COLUMN_HELP["anomalies"]["Heat"]))
        self.assertIn(["Фразы", "key_score", *finder.COLUMN_HELP["phrases"]["key_score"]], rows)

    def test_the_note_of_a_header_holds_the_three_texts(self):
        note = finder.column_note("anomalies", "Разгон")
        what, how, empty = finder.COLUMN_HELP["anomalies"]["Разгон"]
        self.assertEqual(note, "%s\n\nКак считается: %s\n\nКогда пусто: %s" % (what, how, empty))
        self.assertEqual(finder.column_note("anomalies", "no such column"), "")

    def test_the_two_columns_that_fill_late_say_exactly_when(self):
        for header in ("Разгон", "Просмотры за сутки"):
            text = finder.COLUMN_HELP["anomalies"][header][2]
            self.assertIn("%d часов" % finder.HEAT_MIN_HOURS, text, header)
            self.assertIn("%d дней" % finder.HEAT_DAYS, text, header)
        self.assertIn("4 недели", finder.COLUMN_HELP["phrases"]["Рост числа новых видео"][2])
        for header in ("Разгон", "Просмотры за сутки"):
            self.assertIn("Заполнится", finder.COLUMN_HELP["anomalies"][header][2])


    def test_the_help_of_the_small_tab_names_the_numbers_of_the_code(self):
        small = finder.COLUMN_HELP["small"]
        for number in (finder.SMALL_MIN_SUBS_A_DAY, int(finder.SMALL_RISE)):
            self.assertIn(str(number), small["Подписчиков за сутки"][1])
        for number in (finder.SMALL_MIN_VIEWS_A_DAY, int(finder.SMALL_RISE)):
            self.assertIn(str(number), small["Просмотров канала за сутки"][1])
        self.assertIn("SMALL_DEEP_MAX", small["Всего видео"][1])
        self.assertIn(str(finder.SMALL_DEEP_MAX), small["Всего видео"][1])
        self.assertIn("%d дней" % finder.BOT_DAYS, small["Просмотров на подписчика"][1])
        self.assertIn("%d часов" % finder.HEAT_MIN_HOURS, small["Подписчиков за сутки"][1])
        self.assertIn("%d дней" % finder.HEAT_DAYS, small["Подписчиков за сутки"][1])
        self.assertEqual(finder.HELP_TITLES["small"], "До монеты")
        self.assertEqual(finder.TAB_GROUPS["small"], "small")

    def test_the_help_of_the_date_added_says_a_channel_comes_to_the_tab_from_its_second_measure(self):
        how = finder.COLUMN_HELP["small"]["Дата добавления"][1]
        self.assertTrue(how.startswith("Дата первого прогона, где канал записан с подписчиками меньше 1000, ГГГГ-ММ-ДД."))
        self.assertIn("Канал попадает на вкладку не раньше своего второго замера: рост меряется между замерами "
                      "(прошлый замер старше %d часов)." % finder.HEAT_MIN_HOURS, how)
        self.assertIn("Поэтому дата здесь всегда хотя бы на день раньше последнего прогона; каналы, найденные в последнем прогоне, "
                      "считает строка «До монеты: новых в последнем прогоне» на вкладке «Синхронизация».", how)

    FOUR_RULES = ("купленные лайки", "купленные просмотры", "мёртвые подписчики", "подписчики пачкой")

    def test_the_help_of_the_views_per_subscriber_column_tells_the_four_bot_rules_with_their_numbers(self):
        how = finder.COLUMN_HELP["small"]["Просмотров на подписчика"][1]
        for rule in self.FOUR_RULES:
            self.assertIn(rule, how)
        for number in ("15 %", "1000+", "100+", "5000+", "1 на 1000", "20 %", "10×", "48+", "50+", "30+", "5+", "60 дней", "23.10.2026"):
            self.assertIn(number, how)
        self.assertEqual(finder.COLUMN_HELP["small"]["Просмотров на подписчика"][0],
                         "Все просмотры канала на одного подписчика. Просто число для глаза: каналы с накруткой отсюда уже убраны.")

    def test_the_texts_that_told_the_rule_of_50_views_say_the_four_rules_now(self):
        for where in (finder.COLUMN_HELP["help"]["Вкладка"][1], finder.COLUMN_HELP["runs"]["Вкладки"][0],
                      finder.COLUMN_HELP["sync"]["Значение"][1]):
            for rule in self.FOUR_RULES:
                self.assertIn(rule, where)
            self.assertIn("«Просмотров на подписчика» на вкладке «До монеты»", where)

    def test_no_text_names_the_rule_of_50_views_per_subscriber_any_more(self):
        for group, columns in finder.COLUMN_HELP.items():
            for header, texts in columns.items():
                for text in texts:
                    self.assertNotIn("MIN_VIEWS_PER_SUB", text, (group, header))
                    self.assertNotIn("меньше 50", text, (group, header))
        self.assertNotIn("MIN_VIEWS_PER_SUB", finder.__doc__)

    def test_the_bots_tab_has_the_header_the_owner_approved_on_2026_10_26_and_its_group(self):
        head = ["Ссылка на канал", "Когда был нормальным", "Когда стал ботом", "Какое правило поймало", "Подписчики тогда", "Подписчики сейчас"]
        self.assertEqual(finder.BOTS_HEAD, head)
        self.assertEqual(CONFIG["bots"], {"approved": head, "pending": []})
        self.assertEqual((finder.TAB_GROUPS["bots"], finder.HELP_TITLES["bots"]), ("bots", "Стали ботами"))
        self.assertEqual(list(CONFIG)[-3:], ["help", "bots", "sync"])   # the tabs of the Sheet in their order, the status tab last
        self.assertEqual(list(finder.COLUMN_FORMATS["bots"].items()),
                         [("Ссылка на канал", "General"), ("Когда был нормальным", "@"), ("Когда стал ботом", "@"),
                          ("Какое правило поймало", "@"), ("Подписчики тогда", "#,##0"), ("Подписчики сейчас", "#,##0")])

    def test_the_help_of_the_bots_tab_is_the_text_the_owner_approved(self):
        help = finder.COLUMN_HELP["bots"]
        self.assertEqual(help["Ссылка на канал"], (
            "Канал, который сначала был нормальным, а потом его поймало правило против ботов и накрутки. Такой канал скрыт со всех "
            "остальных вкладок, а здесь остаётся навсегда.", "Ссылка на канал на YouTube.", "Всегда заполнено."))
        self.assertEqual(help["Когда был нормальным"], (
            "Дата последнего замера, где ни одно правило против ботов канал не ловило.", "ГГГГ-ММ-ДД.", "Всегда заполнено."))
        self.assertEqual(help["Когда стал ботом"], (
            "Дата первого замера после этого, где правило канал поймало.", "ГГГГ-ММ-ДД.", "Всегда заполнено."))
        self.assertEqual(help["Какое правило поймало"], (
            "Почему канал считается ботом.",
            "Одно из: купленные лайки, купленные просмотры, мёртвые подписчики, подписчики пачкой, мало просмотров на подписчика "
            "(меньше 10), подписчиков больше, чем просмотров у лучшего видео («*»).", "Всегда заполнено."))
        self.assertEqual(help["Подписчики тогда"], ("Подписчики на дату «Когда был нормальным».", "Число от YouTube.", "Всегда заполнено."))
        self.assertEqual(help["Подписчики сейчас"], ("Подписчики в последнем замере канала.", "Число от YouTube.", "Всегда заполнено."))

    def test_the_texts_that_told_the_star_of_old_channels_only_say_any_age_now(self):
        star = finder.COLUMN_HELP["anomalies"]["*"][1]
        self.assertIn("Канала со «*» нет на вкладках, в любом возрасте (решение владельца 26.10.2026; до этого только старые)", star)
        self.assertNotIn("Старого канала", star)
        for where in (finder.COLUMN_HELP["help"]["Вкладка"][1], finder.COLUMN_HELP["runs"]["Вкладки"][0],
                      finder.COLUMN_HELP["sync"]["Значение"][1]):
            self.assertNotIn("старые со «*»", where)
            self.assertNotIn("старый со «*»", where)
            self.assertIn("«*»", where)
            self.assertIn("меньше 10 просмотров канала на подписчика", where)
        self.assertIn("(BOT_VIEWS_PER_SUB=10)", finder.COLUMN_HELP["help"]["Вкладка"][1])
        self.assertIn("Отсеяны правилами: шортсы, «*», накрутка (не показаны)", finder.COLUMN_HELP["sync"]["Что"][1])
        self.assertIn("«Стали ботами»", finder.__doc__)

    def test_the_help_of_the_subscribers_column_points_to_the_small_tab(self):
        how = finder.COLUMN_HELP["anomalies"]["Подписчики"][1]
        self.assertIn("(MIN_SUBS=1000).", how)
        self.assertTrue(how.endswith(" Каналы меньше чем с 1000 подписчиков, которые резко растут, на вкладке «До монеты»."))

    def test_the_auto_key_help_names_the_numbers_of_the_code(self):
        how = finder.COLUMN_HELP["suggest"][WAITING][1]
        for number in (finder.AUTO_KEYS_MIN_CHANNELS, finder.SUGGEST_DAYS, int(finder.AUTO_KEYS_MIN_LIFT), finder.AUTO_KEYS_PER_RUN,
                       finder.AUTO_KEYS_MAX):
            self.assertIn("%d" % number, how)
        self.assertIn("{:,}".format(finder.AUTO_KEYS_MIN_VIEWS).replace(",", " "), how)
        self.assertIn("Чёрный список ключей", finder.COLUMN_HELP["suggest"][WAITING][2])
        self.assertEqual(finder.COLUMN_FORMATS["suggest"][WAITING], "@")

    def test_the_heat_help_does_not_claim_what_a_low_heat_means_for_subscribers(self):
        what = finder.COLUMN_HELP["anomalies"]["Heat"][0]
        self.assertNotIn("0,25", what)
        self.assertNotIn("не от просмотров", what)
        for part in ("1,0 это обычный канал", "Ниже 1", "Выше 1", "«Охват» и «Разгон»"):
            self.assertIn(part, what)
        self.assertIn("Heat = Охват ÷ 25 × Разгон.", finder.COLUMN_HELP["anomalies"]["Heat"][1])


class FormatsTest(SheetCase):
    def test_every_header_has_a_format_and_no_format_is_left_over(self):
        for group in ("anomalies", "small", "bots", "phrases", "suggest", "help"):
            self.assertEqual(list(finder.COLUMN_FORMATS[group]), list(finder.COLUMN_HELP[group]), group)

    def test_the_patterns_are_sheets_patterns_and_a_date_is_text(self):
        for group, table in finder.COLUMN_FORMATS.items():
            for header, pattern in table.items():
                with self.subTest(group=group, header=header):
                    self.assertTrue(pattern in ("@", "General") or re.fullmatch(r"[#0,.%]+", pattern), pattern)
                    if re.search("[Дд]ата|^Окно", header):  # ISO text, as in the workbook: never a number, never a date serial
                        self.assertEqual(pattern, "@")
        self.assertFalse(any(re.search("[ymd]{2}", p) for t in finder.COLUMN_FORMATS.values() for p in t.values()),
                         "no date pattern anywhere: a date is text")

    def test_the_two_columns_that_showed_as_dates_are_counts(self):
        table = finder.COLUMN_FORMATS["anomalies"]
        self.assertEqual((table["Подписчики"], table["Просмотры топ-видео"]), ("#,##0", "#,##0"))

    def test_the_format_follows_the_header_when_a_column_is_inserted_removed_or_moved(self):
        head = finder.ANOMALY_HEAD
        base = dict(zip(head, finder.column_formats("anomalies", head)))
        fake = "Совсем новая колонка"
        for place in range(len(head) + 1):  # inserted anywhere
            inserted = [*head[:place], fake, *head[place:]]
            got = finder.column_formats("anomalies", inserted)
            self.assertEqual([p for h, p in zip(inserted, got) if h != fake], list(base.values()), place)
            self.assertEqual(got[place], "General")
        for place in range(len(head)):  # removed from anywhere
            rest = [h for n, h in enumerate(head) if n != place]
            self.assertEqual(finder.column_formats("anomalies", rest), [base[h] for h in rest])
        moved = [*head[5:], *head[:5]]  # moved
        self.assertEqual(finder.column_formats("anomalies", moved), [base[h] for h in moved])

    def test_a_pushed_column_keeps_its_pattern_when_a_fake_one_is_approved_in_the_middle(self):
        fake = "Совсем новая колонка"
        head = [*finder.ANOMALY_HEAD[:6], fake, *finder.ANOMALY_HEAD[6:]]
        cfg = json.loads(json.dumps(CONFIG))
        cfg["anomalies_1"]["approved"] = head  # the owner said yes to it, in the middle
        before = body_of(finder.sheet_bodies(workbook()), "anomalies_1")
        with mock.patch.object(finder, "approved_tabs", return_value=cfg):
            after = body_of(finder.sheet_bodies(workbook(head)), "anomalies_1")
        self.assertEqual(after["formats"][6], "General")
        self.assertEqual([f for n, f in enumerate(after["formats"]) if n != 6], before["formats"])
        self.assertEqual([r[:6] + r[7:] for r in after["rows"]], before["rows"])
        self.assertEqual(after["formats"], finder.column_formats("anomalies", head))
        self.assertEqual([n for n, h in enumerate(after["rows"][0]) if h == fake], [6])


class LockFileTest(unittest.TestCase):
    def test_the_file_covers_every_pushed_tab_and_nothing_twice(self):
        self.assertEqual(set(CONFIG), set(finder.TAB_GROUPS))
        for key, tab in CONFIG.items():
            with self.subTest(key=key):
                self.assertEqual(set(tab), {"approved", "pending"})
                for kind in ("approved", "pending"):  # «Списки» has its «Дата добавления» five times
                    self.assertTrue(key == "lists" or len(tab[kind]) == len(set(tab[kind])), kind)
                self.assertFalse(set(tab["approved"]) & set(tab["pending"]))

    def test_no_header_the_code_makes_is_unasked(self):
        """The owner's lock (d): a developer or an agent who adds a column fails here until the owner has been asked."""
        unasked = [(key, header) for key, head in CODE_HEADS.items() for header in head
                   if header not in CONFIG[key]["approved"] + CONFIG[key]["pending"]]
        self.assertEqual(unasked, [], ASK_THE_OWNER % ", ".join("«%s» (%s)" % (h, k) for k, h in unasked))

    def test_the_failure_message_tells_to_ask_the_owner(self):
        text = ASK_THE_OWNER % "«X» (suggest)"
        self.assertIn("спросите владельца", text)
        self.assertIn("pending", text)

    def test_the_baseline_is_still_approved_in_its_order(self):
        """The columns the live Sheet carried on 2026-10-12 (row 1 of each tab) stay approved, in that order."""
        baseline = {**{key: finder.ANOMALY_HEAD for key, *_ in finder.ANOMALY_TABS}, "phrases": finder.PHRASE_HEAD,
                    "suggest": [h for h in finder.SUGGEST_HEAD if h != WAITING], "help": finder.HELP_HEAD}
        for key, head in baseline.items():
            kept = [h for h in CONFIG[key]["approved"] if h in head]
            self.assertEqual(kept, head, key)

    def test_the_column_that_waits_for_the_owner_is_pending_on_the_suggest_tab(self):
        self.assertIn(WAITING, CONFIG["suggest"]["pending"])
        self.assertNotIn(WAITING, CONFIG["suggest"]["approved"])

    def test_every_approved_column_has_a_format_and_a_help_entry(self):
        for key, tab in CONFIG.items():
            group = finder.TAB_GROUPS[key]
            for header in tab["approved"]:
                with self.subTest(key=key, header=header):
                    self.assertIn(header, finder.COLUMN_HELP[group])
                    if group != "lists":  # the script's own tab sets the formats of «Списки»
                        self.assertIn(header, finder.COLUMN_FORMATS[group])

    def test_the_lists_columns_are_those_of_the_apps_script(self):
        gs = (REPO / "sheets_webhook.gs").read_text(encoding="utf-8")
        lists_head = re.findall(r"'([^']+)'", re.search(r"const LISTS_HEAD = \[(.*?)\];", gs).group(1))
        self.assertEqual(CONFIG["lists"]["approved"], [x for title in lists_head for x in (title, "Дата добавления")] + ["Как пользоваться"])


class LockPushTest(SheetCase):
    def test_a_new_column_stays_out_of_the_sheet_and_is_said_once_in_russian(self):
        fake = "Совсем новая колонка"
        head = [*finder.ANOMALY_HEAD[:6], fake, *finder.ANOMALY_HEAD[6:]]
        sheets = workbook(head)
        with self.assertLogs("finder", level="WARNING") as logs:
            bodies = finder.sheet_bodies(sheets)
            finder.sheet_bodies(sheets)  # a second push of the run: not said again
        said = [r.getMessage() for r in logs.records]
        self.assertEqual(said, ["Новая колонка «%s» (вкладка «%s») ждёт одобрения владельца: в Google-таблицу не попадает" % (fake, name)
                                for name in ("Все каналы", "Аномалии 1", "Аномалии 2", "Аномалии 3", "Аномалии 4")] + [WAITING_SAID])
        clean = finder.sheet_bodies(workbook())
        self.assertEqual(bodies, clean)  # nothing of the new column, and no other column moved
        self.assertTrue(all(fake not in b["rows"][0] for b in bodies if b["mode"] != "keep"))

    def test_a_pending_column_is_kept_out_of_the_sheet_and_its_help(self):
        self.assertIn(WAITING, finder.SUGGEST_HEAD)  # the code makes it, the owner has not said yes
        with self.assertLogs("finder", level="WARNING") as logs:
            bodies = finder.sheet_bodies(workbook())
        self.assertEqual([r.getMessage() for r in logs.records], [WAITING_SAID])
        suggest = body_of(bodies, "suggest")
        approved = CONFIG["suggest"]["approved"]
        self.assertEqual(suggest["rows"][0], approved)
        self.assertEqual([len(r) for r in suggest["rows"]], [len(approved)] * 2)
        self.assertEqual(len(suggest["formats"]), len(suggest["notes"]))
        self.assertEqual(len(suggest["formats"]), len(approved))
        self.assertEqual(len(suggest["widths"]), len(approved))

    def test_an_approved_column_the_code_no_longer_makes_is_sent_empty_and_nothing_shifts(self):
        gone = "Heat"
        head = [h for h in finder.ANOMALY_HEAD if h != gone]
        with self.assertLogs("finder", level="WARNING") as logs:
            body = body_of(finder.sheet_bodies(workbook(head)), "anomalies_1")
        self.assertEqual([r.getMessage() for r in logs.records],
                         ["Колонка «Heat» (вкладка «%s») одобрена, но скрипт её больше не делает: в Google-таблице она пустая" % name
                          for name in ("Все каналы", "Аномалии 1", "Аномалии 2", "Аномалии 3", "Аномалии 4")] + [WAITING_SAID])
        whole = body_of(finder.sheet_bodies(workbook()), "anomalies_1")
        place = finder.ANOMALY_HEAD.index(gone)
        self.assertEqual(body["rows"][0], finder.ANOMALY_HEAD)
        self.assertEqual([row[place] for row in body["rows"][1:]], [""])
        self.assertEqual([r[:place] + r[place + 1:] for r in body["rows"]], [r[:place] + r[place + 1:] for r in whole["rows"]])
        self.assertEqual((body["formats"], body["notes"], body["widths"][place + 1:]),
                         (whole["formats"], whole["notes"], whole["widths"][place + 1:]))

    def test_the_approved_order_wins_over_the_order_of_the_code(self):
        head = [*finder.ANOMALY_HEAD[5:], *finder.ANOMALY_HEAD[:5]]
        body = body_of(finder.sheet_bodies(workbook(head)), "anomalies_1")
        whole = body_of(finder.sheet_bodies(workbook()), "anomalies_1")
        self.assertEqual(body, whole)

    def test_without_the_list_of_approved_columns_nothing_goes_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            for text in (None, "{not json", '{"tabs": []}', '{"tabs": {"x": {"approved": "Score"}}}'):
                path = Path(tmp) / "sheet_columns.json"
                path.unlink(missing_ok=True)
                if text is not None:
                    path.write_text(text, encoding="utf-8")
                with self.subTest(text=text), mock.patch.object(finder, "SHEET_COLUMNS", path), \
                        mock.patch.object(finder, "SHEETS_URL", "https://x.invalid/exec"), \
                        mock.patch.object(finder, "SHEETS_TOKEN", "T"), mock.patch.object(finder, "sheets_call") as call, \
                        self.assertLogs("finder", level="WARNING") as logs:
                    finder.push_sheets(workbook())
                    call.assert_not_called()
                self.assertIn("в Google-таблицу ничего не уходит", logs.records[0].getMessage())

    def test_a_tab_with_no_approved_column_is_left_out(self):
        cfg = json.loads(json.dumps(CONFIG))
        del cfg["phrases"]
        with mock.patch.object(finder, "approved_tabs", return_value=cfg), self.assertLogs("finder", level="WARNING") as logs:
            bodies = finder.sheet_bodies(workbook())
        self.assertNotIn("phrases", [b["key"] for b in bodies])
        self.assertEqual([r.getMessage() for r in logs.records],
                         ["Для вкладки «Фразы» нет одобренных колонок: в Google-таблицу она не попадает", WAITING_SAID])

    def test_the_help_tab_of_the_sheet_lists_only_the_columns_the_sheet_has(self):
        with self.assertLogs("finder", level="WARNING"):
            help_body = body_of(finder.sheet_bodies(workbook()), "help")
        columns = {(row[0], row[1]) for row in help_body["rows"][1:]}
        self.assertNotIn(("Листы запусков (только в файле)", "Вкладки"), columns)  # a column of the workbook only
        self.assertNotIn(("Подсказки", WAITING), columns)  # a pending column has no help in the Sheet either
        self.assertEqual(len(help_body["rows"]) - 1, sum(len(columns) for key, columns in finder.COLUMN_HELP.items() if key != "runs")
                         - len(CONFIG["suggest"]["pending"]))
        self.assertTrue(help_body["wrap"])
        self.assertEqual(help_body["formats"], ["@"] * 5)
        self.assertEqual(help_body["rows"][0], finder.HELP_HEAD)


    def test_every_cell_of_the_help_tab_goes_out_as_written(self):
        source = {tuple(row) for row in finder.help_sheet()[2]}
        rows = body_of(finder.sheet_bodies(workbook()), "help")["rows"]
        self.assertGreater(len(rows), 50)
        for row in rows:
            self.assertIn(tuple(row), source)


class BodyTest(SheetCase):
    def test_a_text_column_keeps_its_value_and_a_general_column_still_gets_the_link(self):
        head = finder.ANOMALY_HEAD
        title = head.index("Название топ-видео")
        link = head.index("Ссылка на канал")
        for text in ("- Lofi mix", "=1+1", "@home", "+7", "https://x.y/z"):
            with mock.patch.dict(SAMPLE, {"Название топ-видео": text}):
                row = body_of(finder.sheet_bodies(workbook()), "anomalies_1")["rows"][1]
            self.assertEqual(row[title], text)
            self.assertEqual(row[link], '=HYPERLINK("https://www.youtube.com/@x")')

    def test_the_tabs_go_in_the_order_the_owner_sees_them(self):
        bodies = finder.sheet_bodies(workbook())
        self.assertEqual([(b["key"], b["name"], b["mode"]) for b in bodies],
                         [("small", "До монеты", "replace"), ("all", "Все каналы", "replace"), ("anomalies_1", "Аномалии 1", "replace"), ("anomalies_2", "Аномалии 2", "replace"),
                          ("anomalies_3", "Аномалии 3", "replace"), ("anomalies_4", "Аномалии 4", "replace"),
                          ("lists", "Списки", "keep"), ("phrases", "Фразы", "replace"), ("suggest", "Подсказки", "replace"),
                          ("help", "Справка", "replace"), ("bots", "Стали ботами", "replace")])  # the status tab comes after them

    def test_the_small_tab_is_found_by_its_name_whatever_its_place_and_is_first_even_without_rows(self):
        phrases, suggestion, *rest = workbook()
        small, bots = rest[-2:]
        self.assertEqual((small[0], bots[0]), ("До монеты", "Стали ботами"))
        for sheets in ([phrases, suggestion, *rest], [phrases, suggestion, small, *rest[:-2], bots]):  # after the tabs, or before them
            bodies = finder.sheet_bodies(sheets)
            self.assertEqual((bodies[0]["key"], bodies[0]["rows"]), ("small", [finder.SMALL_HEAD]))  # header only
            self.assertEqual(bodies[1]["key"], "all")
        without = finder.sheet_bodies([phrases, suggestion, *rest[:-2], bots])  # a workbook that has none: no such tab, the rest as before
        self.assertEqual([b["key"] for b in without], [b["key"] for b in finder.sheet_bodies(workbook()) if b["key"] != "small"])

    def test_the_bots_tab_is_found_by_its_name_and_is_last_wherever_the_workbook_has_it(self):
        phrases, suggestion, *rest = workbook()
        bots = rest[-1]
        for sheets in ([phrases, suggestion, *rest], [phrases, suggestion, bots, *rest[:-1]]):
            bodies = finder.sheet_bodies(sheets)
            self.assertEqual((bodies[-1]["key"], bodies[-1]["rows"]), ("bots", [finder.BOTS_HEAD]))
            self.assertEqual(bodies[-2]["key"], "help")
        without = finder.sheet_bodies([phrases, suggestion, *rest[:-1]])  # a workbook that has none (a database with no run): no such tab
        self.assertEqual([b["key"] for b in without], [b["key"] for b in finder.sheet_bodies(workbook()) if b["key"] != "bots"])

    def test_every_replace_tab_has_a_format_and_a_note_for_each_column_and_lists_has_only_notes(self):
        for body in finder.sheet_bodies(workbook()):
            with self.subTest(key=body["key"]):
                if body["mode"] == "keep":
                    self.assertEqual(set(body), {"key", "name", "mode", "notes"})
                    self.assertEqual(len(body["notes"]), 11)
                    self.assertTrue(all(body["notes"]))
                    continue
                cols = len(body["rows"][0])
                self.assertEqual((len(body["formats"]), len(body["notes"]), len(body["widths"])), (cols, cols, cols))
                self.assertTrue(all(body["notes"]), "a note on every header cell")
                self.assertTrue(all(len(row) == cols for row in body["rows"]))

    def test_the_notes_are_the_help_of_their_header(self):
        body = body_of(finder.sheet_bodies(workbook()), "anomalies_1")
        self.assertEqual(body["notes"], [finder.column_note("anomalies", h) for h in finder.ANOMALY_HEAD])
        lists = body_of(finder.sheet_bodies(workbook()), "lists")
        self.assertEqual(lists["notes"][1], lists["notes"][3])  # the five date columns share one note

    def test_the_body_is_built_without_the_network(self):
        with mock.patch.object(finder.urllib.request, "urlopen", side_effect=AssertionError("network")):
            self.assertEqual(len(finder.sheet_bodies(workbook())), 11)

    def test_the_share_goes_out_as_a_percent_text_and_the_counts_as_numbers(self):
        head = finder.SUGGEST_HEAD
        sheets = workbook()
        sheets[1] = ("Подсказки", finder.SUGGEST_WIDTHS, [head, ["western", "2026-10-10", 4, 7, "57%", "https://y.z/@a", 4.7]])
        row = body_of(finder.sheet_bodies(sheets), "suggest")["rows"][1]
        self.assertEqual(row, ["western", "2026-10-10", 4, 7, "57%", '=HYPERLINK("https://y.z/@a")', 4.7])


class DataTest(T.RunCase):
    """What a real run puts into the body: every cell fits the pattern of its column."""

    URL = "https://script.google.com/macros/s/ID/exec"

    def setUp(self):
        super().setUp()
        finder.WARNED_COLUMNS.clear()
        self.addCleanup(finder.WARNED_COLUMNS.clear)
        self.sent = []
        for patcher in (mock.patch.object(finder, "SHEETS_URL", self.URL), mock.patch.object(finder, "SHEETS_TOKEN", "TOK"),
                        mock.patch.object(finder, "read_sheet_links", return_value={}),  # the run's push reads the Sheet first: an empty one
                        mock.patch.object(finder, "sheets_call", lambda body, failed: self.sent.append(body) or "ok 8")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_run_never_pushes_over_a_sheet_that_holds_channels_its_database_lacks(self):
        """A run on a fresh or wrong database must not replace the Sheet's four tabs with its own table."""
        with mock.patch.object(finder, "read_sheet_links", return_value={"Аномалии 1": {"https://www.youtube.com/@someone-else"}}), \
                self.assertLogs("finder", level="ERROR") as logs:
            stats = self.run_finder(["a"], T.NOW)
        self.assertEqual(self.sent, [])  # neither the push in the middle of the run nor the one at its end
        self.assertTrue(stats["table"])  # the workbook is written and the run is saved
        self.assertTrue(any(r.getMessage().startswith("Выгрузка в Google-таблицу отменена: в базе нет 1 каналов")
                            for r in logs.records))
        self.assertTrue((self.folder / finder.SYNC_ALARM).exists())

    def test_a_number_is_never_text_and_a_date_never_a_number(self):
        self.fake.videos["v_new"]["snippet"]["tags"] = ["western gothic", "gothic"]
        self.fake.videos["v_young"]["snippet"]["tags"] = ["western gothic", "gothic"]
        self.run_finder(["a"], T.NOW)
        bodies = last_push(self.sent)
        self.assertEqual([b["key"] for b in bodies], [key for key, _ in finder.SHEET_TABS if key != "lists"])
        checked = 0
        for body in bodies:
            if body["mode"] == "keep":
                continue
            for column, pattern in enumerate(body["formats"]):
                for row in body["rows"][1:]:
                    cell, where = row[column], (body["key"], body["rows"][0][column], pattern)
                    if cell == "" or pattern == "General":
                        continue
                    checked += 1
                    if pattern == "@":
                        self.assertIsInstance(cell, str, where)
                    elif pattern == "0%":
                        self.assertRegex(cell, r"^\d+%$", where)
                    else:
                        self.assertIsInstance(cell, (int, float), where)
                        self.assertNotIsInstance(cell, bool, where)
        self.assertGreater(checked, 100)

    def test_the_workbook_ends_with_the_help_and_every_header_the_code_makes_is_asked(self):
        self.run_finder(["a"], T.NOW)
        book = T.read_xlsx(self.folder / finder.TABLE)
        names = [name for name, _ in book]
        self.assertEqual(names[-1], "Справка")
        heads = {name: rows[0] for name, rows in book}
        made = {**{key: heads[name] for key, name in finder.CHANNEL_TABS}, "phrases": heads["Фразы"],
                "suggest": heads["Подсказки"], "help": heads["Справка"]}
        unasked = [(key, h) for key, head in made.items() for h in head if h not in CONFIG[key]["approved"] + CONFIG[key]["pending"]]
        self.assertEqual(unasked, [], ASK_THE_OWNER % ", ".join("«%s» (%s)" % (h, k) for k, h in unasked))
        help_rows = dict(book)["Справка"]
        self.assertEqual([r[:2] for r in help_rows[1:]], [r[:2] for r in finder.help_sheet()[2][1:]])
        self.assertIn(["Листы запусков (только в файле)", "Вкладки"], [r[:2] for r in help_rows[1:]])

    def test_the_first_push_carries_the_formats_that_cure_the_numbers_shown_as_dates(self):
        self.run_finder(["a"], T.NOW)
        tab = body_of(last_push(self.sent), "anomalies_1")
        head = tab["rows"][0]
        self.assertEqual(tab["formats"][head.index("Подписчики")], "#,##0")
        self.assertEqual(tab["formats"][head.index("Просмотры топ-видео")], "#,##0")
        self.assertEqual(tab["formats"][head.index("Дата добавления")], "@")
        self.assertEqual(tab["formats"][head.index("Дата топ-видео")], "@")
        self.assertIsInstance(tab["rows"][1][head.index("Подписчики")], int)


class PaceTest(unittest.TestCase):
    """«Просмотры за сутки» is read against the oldest snapshot of the right age that shows the same top video."""

    RUN = datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc)

    def cells(self, trail, published="2026-09-01T00:00:00Z", views=142995):
        s = {"subs": 1410, "age": 38, "top_views": views, "top_published_at": published, "median_views": None}
        return dict(zip(finder.HEAT_HEAD, finder.heat_cells(s, self.RUN, trail)))

    def at(self, days):
        return self.RUN - timedelta(days=days)

    def test_the_baseline_may_show_another_video_and_a_later_snapshot_still_gives_the_pace(self):
        trail = [(self.at(3), 1000, 50000, "2026-08-30T00:00:00Z"),  # another video was on top then
                 (self.at(2), 1100, 109648, "2026-09-01T00:00:00Z"),
                 (self.at(0.5), 1400, 140000, "2026-09-01T00:00:00Z")]  # too young
        cells = self.cells(trail)
        self.assertEqual(cells["Просмотры за сутки"], float("%.3g" % ((142995 - 109648) / 2)))
        only_base = self.cells(trail[:1])
        self.assertIsNone(only_base["Просмотры за сутки"])
        self.assertEqual(cells["Разгон"], only_base["Разгон"])  # the trend still reads the oldest snapshot

    def test_the_baseline_that_shows_the_same_video_is_used_as_before(self):
        trail = [(self.at(1.355), 1210, 109648, "2026-09-01T00:00:00Z")]
        self.assertEqual(self.cells(trail)["Просмотры за сутки"], 24600.0)

    def test_a_baseline_without_views_gives_way_to_a_later_one(self):
        trail = [(self.at(4), 900, None, "2026-09-01T00:00:00Z"), (self.at(1), 1300, 120000, "2026-09-01T00:00:00Z")]
        self.assertEqual(self.cells(trail)["Просмотры за сутки"], float("%.3g" % (142995 - 120000)))

    def test_no_snapshot_of_the_age_or_none_with_the_same_video_stays_empty(self):
        self.assertIsNone(self.cells([(self.at(0.5), 1400, 140000, "2026-09-01T00:00:00Z")])["Просмотры за сутки"])
        self.assertIsNone(self.cells([(self.at(2), 1100, 10, "2026-08-01T00:00:00Z")])["Просмотры за сутки"])
        self.assertIsNone(self.cells([(self.at(9), 800, 10, "2026-09-01T00:00:00Z")])["Просмотры за сутки"])  # older than 7 days
        self.assertIsNone(self.cells([])["Просмотры за сутки"])

    def test_views_never_count_backwards(self):
        trail = [(self.at(2), 1100, 200000, "2026-09-01T00:00:00Z")]
        self.assertEqual(self.cells(trail)["Просмотры за сутки"], 0.0)


if __name__ == "__main__":
    unittest.main()
