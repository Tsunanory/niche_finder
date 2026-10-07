# YouTube-«аномалии»: инструменты, лимиты, сложность

*Дата: 2026-10-06, обновлено 2026-10-07 | Уверенность: высокая по лимитам (официальные доки), средняя по MCP/SaaS (README, код, маркетинг вендоров)*

**Аномалия** = канал с 1000+ подписчиков, первое видео опубликовано меньше 3 месяцев назад, найден через видео длиной 1–4 часа. Ниша: музыка, только длинные видео.

**Возраст = дата самого старого публичного видео канала.** Дата регистрации канала не используется нигде (купленные старые каналы с новым контентом — как раз цель).

## Вердикт

**Правило возраста (уточнено владельцем 2026-10-07):** считаем только время от **самого старого публичного видео канала** до сегодня. Дата регистрации канала не используется нигде: купленные старые каналы с новым контентом — как раз цель.

1. **MCP «под ключ» нет.** Весь пайплайн закрывает только **yutu** (официальный API, но только OAuth с правами на запись). **kirbah/mcp-youtube** делает поиск → длительность → подписчики по обычному API-ключу, но «самое старое видео» не ищет. Франкенштейн собирается, но для запуска по расписанию MCP не нужен: это те же 4 запроса к API.
2. **Лимит официального API с 01.06.2026 — два кошелька.** (а) Поиск: **100 страниц в сутки** на проект, до 50 видео на странице ≈ 5 000 видео. (б) Всё остальное (подробности видео, данные канала, список видео канала): 10 000 единиц в сутки, по 1 единице за запрос, до 50 штук за раз. Проверка «самого старого видео» поиск не тратит.
3. **Больше 100 страниц бесплатно нельзя.** Ключ или проект друга использовать нельзя: Google запрещает несколько проектов под одну задачу ради квоты и передачу ключей третьим лицам. Больше — только арендой чужого (Apify: ≈ $90–150/мес, чтобы просто повторить бесплатные 5 000 видео в сутки) или заявкой на повышение квоты.
4. **Веб-поиск YouTube с 8 января 2026 не сортирует по дате.** Скрейперы (SerpApi, Scavio, HasData, yt-dlp) видят свежее только как «Сегодня/Неделя» по релевантности. `publishedAfter` + `order=date` остались только в официальном API (с оговоркой Google о задержках индекса и неполной выдаче).
5. **Скринеры:** ни один не документирует фильтр «дата первого видео». Ближе всех Algrow и TubeLab; ChannelCrawler и CreatorDB считают по дате создания канала и не годятся.
6. **Свежесть до минуты не нужна.** Каналу нужны 1000+ подписчиков, он не «родился час назад». Его можно поймать по любому длинному видео за последние сутки: хватит 1–2 проходов в день.
7. **Правила Google, о которых я сначала не написал:** нельзя агрегировать данные API по разным каналам (кроме каналов одного владельца) и нельзя использовать API ради «инсайтов о бизнесе YouTube» ([Developer Policies](https://developers.google.com/youtube/terms/developer-policies)). Для личного скрипта риск скорее теоретический, но заявку на повышение квоты под такой сценарий одобрят вряд ли *(оценка)*.
8. **Три варианта** (бесплатный / до $50 / полный) — раздел 5.

## 1. MCP-серверы для YouTube

**Коротко:** сервера «под ключ» нет. Весь пайплайн (свежий поиск → длительность → подписчики → самое старое видео) закрывают три варианта, у каждого свой подвох. Проверено по исходникам и докам (`gh api`, ничего не запускали), 2026-10-06.

Шаги пайплайна: **①** поиск свежих длинных видео, **②** точная длительность, **③** подписчики + список видео канала, **④** самое старое видео канала.

| Сервер | Бэкенд | ① | ② | ③ | ④ | Цена | Годность 0–3 |
|---|---|---|---|---|---|---|---|
| **eat-pray-ai/yutu** (697★, пуш 2026-10-05, Apache-2.0) | официальный Data API, **только OAuth** | да: `published_after`, `order=date`, `video_duration`, `video_category_id` | да | да + ID загрузок | да, листает до конца | бесплатно (квота) | **3** |
| **serpapi/serpapi-mcp** (179★) | SerpApi (скрейпинг) | частично: `sp`-фильтры есть, но сортировка по дате в YouTube мертва | да (строкой) | да: движок `youtube_channel`, подписчики и число видео | да: `sort=oldest` | $25 за 1k вызовов … $275 за 30k | 3, дорого |
| **apify/actors-mcp-server** + акторы | Apify | да: `grow_media/youtube-search-api` — поверх официального API через «внешний токен-сервер», `publishedAfter` + `order=date`, в строке есть подписчики канала | да | да | да: `streamers/youtube-channel-scraper`, `sortVideosBy=OLDEST` | $1 за 1k видео на Free, $0,60 на Starter, $0,50 на Scale (сетка с 30.03.2026) | 3, чужой пул квоты |
| scavio-ai/scavio-mcp | Scavio (скрейпинг) | частично (сортировка по дате не проверена) | да | да: подписчики + `creation_date` | листанием | $24–399/мес | 2 |
| HasData/youtube-mcp | HasData (скрейпинг) | частично (то же) | да | да | листанием, 10 кредитов за страницу | $49–208/мес | 2 |
| TheWhiteWater/tube-bridge (0★) | Data API (ключ) + yt-dlp | да | **баг**: ровные 1:00:00, 2:00:00, 1:30:00 парсит как пусто | да | только ≤ 100 видео | бесплатно | 2 |

Остальные из awesome-списка — 0–1: транскрипты (`kimtaeyoon83`, `artemchuikin`, `SubDownload`, `scribefy`, `TranscriptFetch` — у последнего нет связи «видео → канал»), Klavis (OAuth без пагинации), Bright Data (в MCP только по URL), `bangermap` (ранжирует выбросы внутри канала, не скринер; но хороший MIT-код клиента), `Trends-MCP` (индекс спроса), `macrocosmos` (YouTube выпилили в январе 2026), `all-in-one` (заброшен), `free-web-search-ultimate` (YouTube-части нет).

**Вне awesome-списка** (GitHub + реестры glama.ai, smithery.ai, pulsemcp.com):

| Сервер | Бэкенд | ① | ② | ③ | ④ | Годность 0–3 |
|---|---|---|---|---|---|---|
| **kirbah/mcp-youtube** (29★, пуш 2026-10-05, MIT) | Data API, **API-ключ** | да: `order=date`, `videoDuration`, `recency` (пресеты от часа до года) | да, пачками | да, пачками: подписчики, `createdAt` | нет | **3 для ①–③** |
| node2flow-th/youtube-mcp-community (0★) | Data API, только OAuth с полным `youtube` | да + `page_token` | да, до 50 ID | да + ID загрузок | да | 3, но 0 звёзд и 10 инструментов записи |
| ZubeidHendricks/youtube-mcp-server (579★) | Data API, до 3 ключей с «перекатом» | частично: `publishedAfter`, без длительности | по одному видео | да, пачками | только первая страница | 2 |
| mohamdben-yahia/youtube-mcp (2★) | Data API + RSS | частично, без длительности | да | да | да, `page_token` | 2; есть `find_breakout_growth_channels` (возраст канала в месяцах + подписчики) |
| kevinwatt/yt-dlp-mcp (286★) | yt-dlp, без ключа | частично: фильтр даты загрузки по релевантности (пресет «час» YouTube убрал в январе) | да | нет | нет | 1 |

Ещё: coyaSONG и jikime — 2 (всё по одному ID), pandich93/youtube-niche-finder — 2 (тяжёлый: Postgres + воркер), остальные ≤ 1. «Перекат» ключей у ZubeidHendricks: если ключи из разных проектов — это обход квоты, запрещено ToS.

**Франкенштейн:** kirbah (①–③ по API-ключу) + yutu или node2flow (④ через плейлист загрузок). Для крона проще те же 4 вызова API прямо из скрипта — MCP нужен только для ручного разглядывания.

**Подвохи лидеров:**

1. **yutu:** OAuth с правами на чтение **и запись** (`youtube`, `youtube.force-ssl`), API-ключ не поддерживает. В тестовом режиме Google токен живёт 7 дней. Страница = 20 результатов, поэтому 50 видео съедают **3 из 100** поисков в сутки. Для крона — его CLI с `--output json`, не LLM.
2. **SerpApi / Scavio / HasData** скрейпят веб-поиск, а там с января 2026 нет сортировки по дате — «свежесть» только «Сегодня/Неделя» по релевантности.
3. **Apify `grow_media`** честно пишет, что ходит в YouTube Data API через свой «внешний токен-сервер», «без ключа и квот» — то есть живёт на чужом пуле квоты. Может отвалиться в любой момент; цену снижали «после недавнего сбоя».
4. Оценка агента на «20 слов каждый час»: Apify ≈ $17–115/мес, HasData ≈ $49–59, Scavio ≈ $130–151, SerpApi ≈ $275. *(Оценка, не проверялась.)*

## 2. Скринеры (аналоги DEX Screener для YouTube)

**Коротко:** ни один скринер не документирует фильтр «дата первого видео». Данные — из документации и прайсов вендоров (2026-10-06/07), живых запросов не делали.

| Сервис | Что у него значит «возраст» | Другие фильтры | API и лимиты | Цена | Годность 0–3 |
|---|---|---|---|---|---|
| **Algrow** | `min_age`/`max_age` = «возраст канала в днях». У Shorts-эндпоинта поле `channel_age_days` описано как «дней с первой загрузки»; у longform поле названо `upload_day`, определение в доке не нашли — **не проверено** | подписчики, `min_duration`/`max_duration` (средняя длина, сек), язык, монетизация, ключевые слова `q`; в списке категорий музыки нет, но в базе она есть (у тренд-эндпоинта есть флаг её исключения) | REST: 30 запросов/мин, **1000 запросов/сутки на аккаунт** (Starter), 50 строк на страницу, до 20 страниц = 1000 строк на запрос | Starter **$25/мес** ($17.50 при оплате за год), API «Basic»; Professional $45 — «Full API», 2000 запросов/сутки; пробного периода нет | 3, если «возраст» = первая загрузка; риск ToS |
| **TubeLab** | фильтра по дате старта нет. Сортировка `recency` = «когда канал начал загружать»; `publishedAtFrom/To` — дата **последнего** видео (по выборке из 100). Оценка первого видео — поле `oldestParsedPublishedAtEstimate` | подписчики, средняя длина (сек), язык, смысловой запрос ниши | REST + MCP: 5 кредитов за вызов, до 40 строк, 10 запросов/мин | Pro $49 (на сайте $39 со скидкой): 400 кредитов = **80 вызовов в месяц**; Starter $29 без API | 2 |
| ChannelCrawler | `joined_days_ago` = **дата создания канала** — не годится | подписчики, средняя длина (мин), категория Music | REST, 100 строк + курсор, бесплатный preview | $24 за 100 кредитов (0,1 кредита за канал) | 1 |
| CreatorDB | `joinedDate` = дата создания — не годится | подписчики, средняя длина | REST | $0.04 за кредит | 1 |
| vidIQ MCP, NexLev | у vidIQ — «дата создания»; у NexLev по докам — «дней с начала» (UI) и дата первой загрузки (MCP) | — | MCP-квоты по тарифам | vidIQ Max $49; NexLev €13–42 | 2 |

Остальные (Subscribr, OutlierKit, Social Blade, Playboard, Viewstats, 1of10, Modash, HypeAuditor, NoxInfluencer, TubeBuddy) — 0–1: нет фильтра возраста/длины, нет API или цена от $16 200/год (Modash).

**Подвохи:**

1. **ToS.** Algrow запрещает «скрипты, боты, API-вызовы и иные не ручные способы» работы с сервисом — при том, что сам продаёт API (противоречие; проверено по тексту [условий](https://algrow.online/terms)). Нужно письменное «да» от поддержки. У TubeLab условия тоже ограничивают ботов и сбор баз (по отчёту агента).
2. **Охват и свежесть** баз для новых каналов 1000+ не проверены ни у кого.
3. **Длина** — средняя по каналу, а не конкретное видео 1–4 часа. Конкретное видео проверяем через `videos.list`.
4. Любой найденный канал всё равно проверяем через официальный API: самое старое видео моложе 90 дней. Скринер только поставляет кандидатов.

**Тест, который решает вопрос (1 месяц Algrow Starter, $25):** взять 20 каналов из выдачи `max_age=90`, `min_subs=1000`, `min_duration=3600`, `max_duration=14400`, `q=lofi,ambient,sleep music`; по каждому найти самое старое видео через API и посчитать, сколько реально моложе 90 дней. Отдельно: взять 3–5 известных «купленных» каналов (старая регистрация, свежий контент) и проверить, есть ли они в базе и в выдаче.

## 3. Лимиты и правила

### 3.1. YouTube Data API v3 — официальный путь

1. **Квоты разделили 1 июня 2026.** У `search.list` теперь своё ведро: **100 вызовов в сутки**, каждый вызов = 1 единица. Все остальные методы делят **10 000 единиц в сутки**. Сброс в полночь по тихоокеанскому времени ([Quota Calculator](https://developers.google.com/youtube/v3/determine_quota_cost), [Revision history, 2026-06-01](https://developers.google.com/youtube/v3/revision_history), [Getting started](https://developers.google.com/youtube/v3/getting-started)).
2. **Дешёвое обогащение.** `videos.list`, `channels.list`, `playlistItems.list` стоят 1 единицу за вызов, до 50 ID за вызов. 10 000 единиц ≈ до 500 000 объектов в сутки ([Quota Calculator](https://developers.google.com/youtube/v3/determine_quota_cost)).
3. **Фильтров «от 1 часа» нет.** `videoDuration=long` = «длиннее 20 минут». Отбор 1–4 ч делаем сами по `contentDetails.duration` из `videos.list` ([search.list](https://developers.google.com/youtube/v3/docs/search/list)).
4. **Поиск по API неполный.** `order=date` опирается на поисковый индекс: «задержки индексации… неполные выборки». Сортировка не по релевантности с `publishedAfter` может дать «меньшую или неполную выдачу». `maxResults` — до 50, страниц бывает меньше обещанного ([search.list](https://developers.google.com/youtube/v3/docs/search/list); давние жалобы: [SO 58034602](https://stackoverflow.com/questions/58034602/youtube-data-api-v3-search-missing-videos), [SO 69278969](https://stackoverflow.com/questions/69278969/youtube-data-api-v3-search-using-channel-id-doesnt-return-some-videos)).
5. **Данные канала.** `statistics.subscriberCount` округлён до 3 значащих цифр (для порога 1000 не мешает), есть `hiddenSubscriberCount`, `videoCount`, ID плейлиста загрузок ([channels](https://developers.google.com/youtube/v3/docs/channels)). Дата создания канала в API есть (`snippet.publishedAt`), но мы её **не используем**.

**Правила, которые влияют на дизайн:**

1. Обходить квоту нельзя: «не будете превышать или обходить ограничения использования или квоты» ([YouTube API Services ToS §15](https://developers.google.com/youtube/terms/api-services-terms-of-service), [Google APIs ToS](https://developers.google.com/terms)). Значит, плодить ключи/проекты ради квоты — нарушение. Легальный путь — **расширение квоты через API Compliance Audit** ([Developer Policies](https://developers.google.com/youtube/terms/developer-policies)).
2. API-клиенту запрещено скрейпить YouTube и использовать скрейпленные данные ([Developer Policies, «Scraping»](https://developers.google.com/youtube/terms/developer-policies)). Гибрид «поиск скрейпером + обогащение через API» в одном клиенте нарушает политику.
3. Неавторизованные данные API можно хранить не дольше 30 дней, потом обновить или удалить ([Developer Policies III.E.4](https://developers.google.com/youtube/terms/developer-policies)).

### 3.2. «Лимиты MCP» — откуда они на самом деле

1. У протокола MCP своих лимитов нет. Каждый MCP-сервер — обёртка, лимиты берутся у его бэкенда: Data API (квоты выше), yt-dlp/InnerTube (лимиты по IP), платные API (тарифы — раздел 1).
2. yt-dlp по своей вики: гостевая сессия ≈ **300 видео/час (1000 запросов страниц/плеера в час)**, с аккаунтом ≈ 2000 видео/час (4000 запросов) с риском бана аккаунта; советуют паузу 5–10 с ([yt-dlp wiki: Extractors](https://github.com/yt-dlp/yt-dlp/wiki/Extractors)).
3. MCP в кроне = LLM в цикле: токены, задержки, недетерминизм. По глобальному правилу владельца любой плановый LLM-джоб обязан идти только на Luna (`gpt-5.6-luna`). Проще и дешевле: скрипт ходит в API напрямую, MCP — только для ручного «разглядывания» найденного. *(Вывод, не цитата.)*

### 3.3. Веб-поиск YouTube без API — что сломалось в 2026

1. **8 января 2026** YouTube убрал «Сортировку по дате загрузки» и фильтр «За последний час». Остались: «Сегодня / Неделя / Месяц / Год», «Prioritize: Relevance / Popularity» ([Digital Information World](https://www.digitalinformationworld.com/2026/01/youtube-updates-search-filters-removes.html), [PennLive](https://www.pennlive.com/life/2026/01/youtube-users-react-to-major-changes-really-disappointing.html), [HN](https://news.ycombinator.com/item?id=46571628)).
2. Обход через URL-параметр `sp=CAI…` работал до весны; 16.04.2026 автор расширения Control Panel for YouTube: сортировку «полностью убрали» ([issue #186](https://github.com/insin/control-panel-for-youtube/issues/186)).
3. yt-dlp: режим `ytsearchdate` сломан, мейнтейнер: «YouTube убрал фильтр… остаётся только удалить ytsearchdate» (08.02.2026, [yt-dlp #15898](https://github.com/yt-dlp/yt-dlp/issues/15898)).
4. Условия YouTube запрещают автоматический доступ, кроме поисковиков по robots.txt или с письменного разрешения ([YouTube ToS](https://www.youtube.com/t/terms)). В robots.txt закрыты `/results` (поиск) и `/feeds/videos.xml` (RSS) ([robots.txt](https://www.youtube.com/robots.txt), проверено 2026-10-06).
5. RSS канала отдаёт только последние 15 видео (проверено на канале YouTube, 2026-10-06). Поискового RSS нет.

**Итог 3.3:** «свежая выдача» через веб теперь только «Сегодня/Неделя» по релевантности. Официальный API остаётся единственным местом с `publishedAfter` и `order=date`.

### 3.4. Как часто можно «вбить запрос и вытянуть всю выдачу»

Один опрос одного ключевого слова = 1 вызов `search.list` (до 50 видео) + 1 `videos.list` + до 1 `channels.list` + несколько `playlistItems.list` (только для каналов, прошедших порог подписчиков).

| Режим (один API-проект) | Поисков в сутки | Подходит для |
|---|---|---|
| 4 ключевых слова каждый час | 96 | узкая ниша, быстрая реакция |
| 8 слов каждые 2 часа | 96 | баланс |
| 12 слов каждые 3 часа | 96 | широкая ниша |
| 25 слов каждые 6 часов | 100 | максимум охвата |

- Обогащение на такой объём: примерно 300–500 единиц из 10 000 в сутки. Узкое место — только 100 поисков. *(Оценка.)*
- Окно `publishedAfter` между опросами короткое, поэтому 1 страница (50 видео) почти всегда покрывает всю свежую выдачу по слову. Каждая лишняя страница = ещё 1 поиск из 100.
- **2+ компьютера для API не дают ничего:** квота живёт на проекте, не на IP. Разнос по машинам помогает только скрейпингу (лимит по IP), а он против правил YouTube.
- Больше 100 поисков в сутки — только расширение квоты (аудит, недели, результат не гарантирован). *(Срок — оценка.)*
- **Ключ или проект друга использовать нельзя:** Google запрещает несколько проектов под одну задачу ради большей квоты и передачу ключей третьим лицам ([Developer Policies Guide](https://developers.google.com/youtube/terms/developer-policies-guide), [Developer Policies](https://developers.google.com/youtube/terms/developer-policies)). Квота считается на проект, город и IP не важны.
- **Рекомендуемый режим:** 1 проход в сутки (`publishedAfter` = последние 24 ч), ≈ 20 слов × до 5 страниц. Свежесть до минуты не нужна: каналу нужны 1000+ подписчиков, его ловим по любому длинному видео за сутки.

## 4. Пайплайн (ядро всех трёх вариантов)

Аномалия: подписчиков ≥ 1000 **и** самое старое публичное видео канала моложе 90 дней. Дата создания канала не используется.

1. `search.list` (1 из 100 в сутки): `q=<слово>`, `type=video`, `videoDuration=long`, `publishedAfter=<сейчас − 24 ч>`, `maxResults=50`. Сначала `order=relevance` (по доке Google другие порядки вместе с `publishedAfter` могут дать неполную выдачу); в первый день сравнить с `order=date`. Проверить с `videoCategoryId=10` и без: многие музыкальные каналы ставят не ту категорию.
2. `videos.list` (до 50 ID, 1 ед.): длительность 3600–14400 с; убрать стримы и премьеры (`liveBroadcastContent`).
3. `channels.list` (до 50 ID, 1 ед.): подписчики ≥ 1000 (скрытые — пометить), `videoCount`, ID плейлиста загрузок.
4. `playlistItems.list` по плейлисту загрузок до конца (50 за вызов, 1 ед.): самая старая запись = первое доступное видео. Моложе 90 дней → аномалия. Если `videoCount` больше порога (например 300) — пропуск, порог настраивается: такой канал вряд ли новый, а проход стоит ⌈N/50⌉ единиц.
5. SQLite + выдача: RSS/HTML со списком аномалий, сортировка «подписчиков в день с первого видео». Данные API без обновления хранить не дольше 30 дней (правило Google).

Из 10 000 единиц в сутки на шаги 2–4 уйдёт порядка сотен *(оценка)*; узкое место — только поиск.

## 5. Три варианта

Ядро всех трёх — скрипт из раздела 4 на официальном API. Варианты 2 и 3 только добавляют источники кандидатов.

### Вариант 1 — бесплатно ($0)

- **Что:** свой скрипт (Python + SQLite) на Mac по расписанию; официальный API по ключу, без входа в аккаунт.
- **Объём:** 100 страниц в сутки ≈ до 5 000 видео. Режим: 1 проход в сутки, ≈ 20 слов × до 5 страниц.
- **Результат:** каждое утро список аномалий (HTML/RSS) и база в SQLite.
- **Чего ждать:** часть ниши — то, что поиск Google выдаёт по нашим словам. Сколько именно, неизвестно: за 3–7 дней оценим по тому, как часто одни и те же каналы находим повторно.
- **Минусы:** потолок 100 страниц; Google меняет API (в 2026 уже дважды); формальный риск по правилу об агрегации (Вердикт, п. 7).
- **Время:** 1–2 дня.

### Вариант 2 — до $50 в месяц

- **Что:** вариант 1 + второй источник кандидатов — **Algrow Starter $25/мес** ($17.50 при оплате за год): готовая база каналов с фильтрами по подписчикам, средней длине, «возрасту», ключевым словам. Лимит: 1000 запросов/сутки, до 1000 строк на запрос.
- **Как работает:** берём каналы из Algrow → проверяем самое старое видео через бесплатный API → поиск не тратится.
- **Что решит месяц теста:** (1) что значит «возраст» у longform; (2) попадают ли в базу новые каналы 1000+; (3) попадают ли «купленные» каналы. Тест описан в разделе 2.
- **Риски:** ToS Algrow (раздел 2); пробного периода нет.
- **Запасной:** TubeLab Pro $39–49: всего 80 вызовов в месяц ≈ 3 200 строк, сортировка «когда канал начал загружать» — хватит на ленту ≈ 100 каналов в день.
- **Не берём:** Apify за $50 — даёт ≈ 2 800 видео в сутки, вдвое меньше бесплатных 5 000.
- **Время:** +0,5 дня к варианту 1.

### Вариант 3 — полный фарш

- **Что:** вариант 1 (проверка + бесплатные 100 страниц) + заявка на повышение квоты + аренда объёма + две базы:
  1. Apify `grow_media/youtube-search-api` на тарифе Scale ($199/мес, цена Silver $0.50 за 1000 видео): ≈ 400 000 видео в месяц ≈ 13 000 в сутки. Ещё +5 000 в сутки ≈ +$75/мес.
  2. Algrow Professional $45 (Full API, 2000 запросов/сутки) + TubeLab Pro $49: две независимые базы.
  3. SerpApi ($275) — не советую: скрейпит веб-поиск, а там нет сортировки по дате.
- **Итого:** ≈ **$300–450/мес** *(оценка по прайсам; повторы по ключевым словам не учтены)*.
- **Скорость:** можно опрашивать каждые 15–60 минут. Но скорость не нужна (Вердикт, п. 6): деньги идут на охват, не на минуты.
- **Чего ждать:** охват в 3–5 раз больше бесплатного и 2–3 независимых источника. Всё равно не «все видео YouTube».
- **Риски:** актор Apify по README использует чужой токен-сервер и может исчезнуть; цену уже менял (с 7 окт 2025 — $1 вместо $0.40, с 30 марта 2026 — сетка скидок по тарифам); ToS баз; правило Google об агрегации; заявку на квоту под скринер вряд ли одобрят.
- **Время:** 3–5 дней.

## 6. Сложность и риски

**Итого: код простой, охват сложный.** *(Оценки — вывод, не цитаты.)*

| Вариант | Время на MVP | Деньги в месяц | Главный риск |
|---|---|---|---|
| 1. Бесплатный | 1–2 дня | $0 | охват = то, что отдаёт поиск; 100 страниц/сутки |
| 2. До $50 | +0,5 дня | $17.50–50 | неизвестный охват базы Algrow; ToS |
| 3. Полный | 3–5 дней | ≈ $300–450 | чужой токен-сервер Apify; ToS; правила Google |

**Главные риски:**

1. **Охват.** У YouTube нет «потока всех новых видео», как у блокчейна в DEX Screener: видим только то, что отдаёт поиск по нашим словам. Лечится ротацией слов, повторными проходами и вторым источником.
2. **Потолок 100 страниц в сутки.** Обойти можно только деньгами и вторым источником.
3. **«Первое видео» = первое публичное.** Удалённые и скрытые не видно — это и нужно владельцу.
4. **Подписчики округлены** до 3 значащих цифр, у части каналов скрыты.
5. **API меняется:** в 2026 уже перестроили квоты и убрали сортировку поиска по дате. Код держим маленьким.
6. **Правила Google:** одна задача — один проект; без обмена ключами; данные API хранить ≤ 30 дней без обновления; агрегация данных по разным каналам формально запрещена.

## Источники

**Официальные документы Google/YouTube**

1. [Quota Calculator](https://developers.google.com/youtube/v3/determine_quota_cost) — ведро `search.list` 100/сутки, остальное 10 000 ед. (обновлено 2026-09-15)
2. [Revision history](https://developers.google.com/youtube/v3/revision_history) — гранулярные квоты с 2026-06-01; `videos.batchGetStats` 2026-06-03
3. [search.list](https://developers.google.com/youtube/v3/docs/search/list) — `videoDuration`, `order=date` и оговорки про неполноту, `maxResults`
4. [channels](https://developers.google.com/youtube/v3/docs/channels) — `publishedAt`, округление подписчиков, `hiddenSubscriberCount`
5. [playlistItems.list](https://developers.google.com/youtube/v3/docs/playlistItems/list) — 1 ед., до 50 за вызов
6. [Developer Policies](https://developers.google.com/youtube/terms/developer-policies) — запрет скрейпинга, хранение ≤ 30 дней, аудит квоты
7. [YouTube API Services ToS](https://developers.google.com/youtube/terms/api-services-terms-of-service) и [Google APIs ToS](https://developers.google.com/terms) — запрет обхода квот
8. [YouTube ToS](https://www.youtube.com/t/terms) и [robots.txt](https://www.youtube.com/robots.txt) — автоматический доступ; закрыты `/results`, `/feeds/videos.xml`

**Изменения поиска YouTube в 2026**

1. [Digital Information World, 2026-01-10](https://www.digitalinformationworld.com/2026/01/youtube-updates-search-filters-removes.html) — что убрали из фильтров
2. [PennLive, 2026-01-13](https://www.pennlive.com/life/2026/01/youtube-users-react-to-major-changes-really-disappointing.html) — то же, реакция
3. [Hacker News](https://news.ycombinator.com/item?id=46571628) — обсуждение, обход через `sp`
4. [control-panel-for-youtube #186](https://github.com/insin/control-panel-for-youtube/issues/186) — обход через `sp` перестал работать (2026-04-16)
5. [yt-dlp #15898](https://github.com/yt-dlp/yt-dlp/issues/15898) — `ytsearchdate` сломан (2026-02-08)
6. [yt-dlp wiki: Extractors](https://github.com/yt-dlp/yt-dlp/wiki/Extractors) — лимиты гостевой сессии и аккаунта

**MCP-серверы** (README + исходники через `gh api`)

1. [punkpeye/awesome-mcp-servers](https://github.com/punkpeye/awesome-mcp-servers) — исходный список
2. [eat-pray-ai/yutu](https://github.com/eat-pray-ai/yutu) — `cmd/search/list.go`, `pkg/constants.go` (PerPage=20), `pkg/auth/auth.go` (scopes)
3. [kirbah/mcp-youtube](https://github.com/kirbah/mcp-youtube) — `src/tools/video/searchVideos.ts`
4. [node2flow-th/youtube-mcp-community](https://github.com/node2flow-th/youtube-mcp-community), [ZubeidHendricks/youtube-mcp-server](https://github.com/ZubeidHendricks/youtube-mcp-server), [mohamdben-yahia/youtube-mcp](https://github.com/mohamdben-yahia/youtube-mcp), [kevinwatt/yt-dlp-mcp](https://github.com/kevinwatt/yt-dlp-mcp), [TheWhiteWater/tube-bridge](https://github.com/TheWhiteWater/tube-bridge)
5. [serpapi/serpapi-mcp](https://github.com/serpapi/serpapi-mcp) + [YouTube Search API](https://serpapi.com/youtube-search-api), [YouTube Channel API](https://serpapi.com/youtube-channel-api), [pricing](https://serpapi.com/pricing)
6. [apify/actors-mcp-server](https://github.com/apify/actors-mcp-server) + актор [grow_media/youtube-search-api](https://apify.com/grow_media/youtube-search-api) («внешний токен-сервер»), [streamers/youtube-channel-scraper](https://apify.com/streamers/youtube-channel-scraper)
7. [scavio-ai/scavio-mcp](https://github.com/scavio-ai/scavio-mcp) + [pricing](https://scavio.dev/pricing); [HasData/youtube-mcp](https://github.com/HasData/youtube-mcp) + [prices](https://hasdata.com/prices)
8. Прочие проверенные: Klavis-AI/klavis (`mcp_servers/youtube`), AdesiaHQ/bangermap-integrations, artemchuikin/youtube-mcp, TranscriptFetch/mcp-server, SubDownload/subdownload-mcp, MKirovBG/scribefy-mcp, luminati-io/brightdata-mcp, trendsmcp-ai/Trends-MCP, macrocosm-os/macrocosmos-mcp, coyaSONG/youtube-mcp-server, jikime/py-mcp-youtube-toolbox, pandich93/youtube-niche-finder

**Скринеры**

1. TubeLab: [API search-channels](https://tubelab.net/docs/api/reference/search-channels), [API pricing](https://tubelab.net/docs/api/pricing), [ToS](https://tubelab.net/legal/terms-of-service)
2. Algrow: [channel-research API](https://algrow.online/docs/api/channel-research), [credits](https://algrow.online/docs/credits), [pricing](https://algrow.online/pricing), [terms](https://algrow.online/terms)
3. ChannelCrawler: [search filters](https://docs.channelcrawler.com/core-concepts/search-filters), [evaluation/лимиты](https://docs.channelcrawler.com/getting-started/evaluation), [API pricing](https://channelcrawler.com/api)
4. vidIQ: [vidIQ MCP](https://support.vidiq.com/en/articles/15082430-vidiq-mcp); NexLev: [MCP channel search](https://docs.nexlev.io/docs/mcp/channel-search), [pricing](https://www.nexlev.io/pricing)
5. Прочие: [CreatorDB](https://docs.creatordb.app/api-v3/configuring_advanced_search_filters), [Social Blade API](https://socialblade.com/developers/docs), [OutlierKit API](https://outlierkit.com/app/api-docs), [Playboard](https://playboard.co/en/plan), [Modash Discovery API](https://docs.modash.io/products/discovery_api/openapi_doc/discovery/youtube)

**Добавлено 2026-10-07**

1. [Developer Policies Guide](https://developers.google.com/youtube/terms/developer-policies-guide) — запрет нескольких проектов под одну задачу ради квоты; агрегация данных
2. [Apify: актор grow_media/youtube-search-api (API)](https://api.apify.com/v2/acts/grow_media~youtube-search-api) — тарифная сетка за результат с 2026-03-30; [тарифы Apify](https://apify.com/pricing)
3. Algrow: [Channel Research API](https://algrow.online/docs/api/channel-research), [Credits & Limits](https://algrow.online/docs/credits), [Pricing](https://algrow.online/pricing), [Terms](https://algrow.online/terms)
4. [TubeLab API: Channels](https://tubelab.net/docs/api/reference/search-channels) — `recency`, `publishedAtFrom`

## Методология

- Четыре параллельных исследователя (Sonnet): MCP из awesome-списка (самостоятельные), MCP на платных бэкендах, MCP вне списка, скринеры. Лимиты и правила YouTube — проверены вручную по официальным страницам.
- MCP оценивались по исходникам (схемы инструментов), а не по README. Ничего не клонировалось и не запускалось.
- Выборочно перепроверены ключевые утверждения агентов: yutu (PerPage=20, OAuth-scopes), kirbah (схема поиска), Algrow (определение возраста), ChannelCrawler (определения фильтров), Apify `grow_media` («внешний токен-сервер»).
- **Не проверено вживую:** ни один API не вызывался, регистраций не было. Цены и лимиты — по страницам вендоров на 2026-10-06. Охват и свежесть баз скринеров не измерялись.
- Ориентировочно 60+ источников, ~25 прочитаны полностью.
- 2026-10-07: по уточнению владельца дата создания канала убрана из расчёта и из рекомендаций; заново проверены: правила Google про ключи и проекты (Developer Policies Guide), текущая цена актора Apify (API актора), лимиты и условия Algrow, параметры TubeLab. Ошибка первой версии: вывод «фильтр по дате создания = надмножество» был неверен (это подмножество, оно теряет купленные каналы).
