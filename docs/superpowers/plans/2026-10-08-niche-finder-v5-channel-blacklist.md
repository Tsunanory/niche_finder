# niche_finder v5: black list of channels, "*" next to Score

**Owner decisions (2026-10-08, late):**
1. A black list of channels: a channel on it never becomes an anomaly and is never walked from. First entry:
   `https://www.youtube.com/@gagatimerhymes` (a nursery-rhymes channel that keeps coming back).
2. A "*" next to Score when the channel has more subscribers than its best video has views (its subscribers are most
   likely old, not earned by the new videos; seen on «Аномалии 3»: 28,800 subscribers, best video 100 views).
3. The white list of TA stays exactly as it is (do not touch its rules). The pause stays 3 s.

**Tech:** stdlib only, 3.11/3.12; tests `python3 -m unittest -q`, `python3 -X dev -W error -m unittest -q`,
`python3.11 -m unittest -q`, pristine, no network. Baseline 312 green at 1fe54f0. Same style as finder.py; update the
module docstring.

## 1. The list

- «Списки» gets column E «Чёрный список каналов» (the hints move from E to F). `LIST_KEYS` gains `"channels"`.
- File fallback `blacklist_channels.txt` (tracked; `#` comments; one entry per line) with the first entry above.
  `file_lists` reads it; `cached_lists` treats `"channels"` as optional like `"white"` (an older cache lacks it, the
  files then give it); `pull_lists` already keeps the seed for a key the script does not answer (the deployed script
  answers four columns until the owner redeploys it). `load_lists` returns `"channels"`: the raw entries.
- `channel_key(entry) -> str | None`: a channel URL (`youtube.com/@handle[/anything]`, `youtube.com/channel/UC…`,
  with or without scheme, `www.` or `m.`, percent-encoded or not), a bare `@handle`, or a bare channel id (`UC` + 22
  characters) → `"@handle"` casefolded, or the id as is; None for anything else (`load_lists`/`run` logs a warning
  naming the entry: "Не понял запись чёрного списка каналов: …").
- `resolve_channels(entries) -> set[str]` (channel ids): ids as they are; each handle once through
  `api("channels", part="id", forHandle=handle)` (1 unit; first item's id); none found → warning
  "Канал из чёрного списка каналов не найден: %s"; `NETWORK_ERRORS` → warning with `error_reason`, that entry
  skipped (a refusal is already loud from api()). No call at all when there are no entries.

## 2. Where it acts (`run()` gets `banned=()` raw entries; `main()` passes `lists["channels"]`)

Resolve right after the search stage (so the quiet no-op paths spend nothing), then:
- every classified video of a banned channel gets the bucket `"blacklisted"` (counted in «Чёрный список ключевиков»
  of «Фразы»), so it is not qualified;
- the known channels re-checked exclude banned ones;
- the crawl's `seen` includes the banned ids: never checked, never walked from.
The final info line counts them only if any were resolved (e.g. "…, каналов из чёрного списка 1").

## 3. The star

Every anomaly sheet (the four tabs and the archive sheets): a new column right after «Score», header `*`, width 3,
value `"*"` when `top_views` is not NULL and `top_views < subs`, else empty. Score stays a number.

## 4. Apps Script (`sheets_webhook.gs`)

`LISTS_KEYS` gains `'channels'` (column E), `LISTS_HEAD` gains `'Чёрный список каналов'`; the hints go to column F
(`getRange(1, 6, …)`, bold F1); widths `[30, 30, 30, 30, 30, 90]`; comments say five columns / column F. Hints, exactly:
1. Как пользоваться
2. Одна запись в ячейке, пустые ячейки пропускаются. Строка, начинающаяся с #, — комментарий.
3. Ключи и чёрный список ключей — обычные слова и фразы.
4. Чёрный и белый списки ЦА — названия тегов, их можно выбрать из списка в ячейке (Индия, США...). Что скрыто за тегом: страны, языки, слова — описано в файлах tags_ta.txt и tags_white.txt на компьютере, таблицу этим засорять не нужно.
5. Тег, которого нет в списке, подсвечивается и не действует, пока его не разобрали в файле тегов: попросите Claude.
6. Скрипт читает вкладку при каждом запуске. Если таблица недоступна, он берёт списки последнего удачного чтения.
7. Чёрный список ЦА действует: канал убирается, если его видео, теги или язык попадают под тег.
8. Белый список ЦА — приоритет: каналы с признаками этих стран обходятся первыми и стоят выше в таблице. Верхний тег — самый главный.
9. Чёрный список каналов — ссылка на канал (https://www.youtube.com/@имя или …/channel/UC…), @имя или ID канала. Такой канал никогда не попадает в аномалии и не обходится.
10. «*» рядом со Score: у канала подписчиков больше, чем просмотров у его лучшего видео — подписчики, скорее всего, старые, а не от новых видео.

## Tests (at least)

`channel_key` on every accepted form and on junk; `resolve_channels` (ids pass, handle resolved once, not found,
network error, no entries = no call); a banned channel found by the search is not saved and its videos count as
black-listed in the funnel; a banned known channel is not re-checked; a banned featured channel is neither checked nor
walked; the star column (views < subs, views ≥ subs, NULL views); lists with/without the "channels" key in the cache
and in the script's answer; `ShippedFilesTest` parses `blacklist_channels.txt`.

## Done when

All green in the three commands; one commit on v2-table touching finder.py, test_finder.py, sheets_webhook.gs,
blacklist_channels.txt and this plan.
