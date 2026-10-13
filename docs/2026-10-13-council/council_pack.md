# COUNCIL DATA PACK — which niche should a NEW YouTube music channel be launched in? (2026-10-13)

## The owner and the decision
- Owner runs niche_finder: a screener that finds YouTube channels that are young (created < 90 days, or old channels whose first 20+ min video is < 90 days old) and already have 1000+ subscribers, found through ~100 YouTube searches/day of genre phrases for long (20+ min) music videos. "A niche" = a theme where MANY young channels get views and subscribers again and again lately (not one lucky hit).
- Decision: which niche(s) to launch a NEW channel in (for the owner and friends). Then the TOP 10 niches, ranked, with one-line reasons.
- How the channel will be made (owner's decisions): long videos only; one video = ~3 h, ~20 NEW songs made with Suno (paid plan, a human presses Download), played on a loop; new songs in every video; "copy level A" = same genre/BPM/key/mood/palette as what works, but NEW music; NO real artist names, NO reused recordings; AI use disclosed ("altered or synthetic" label). Visual: AI image, maybe a short animated loop (Grok) — decided after this analysis. Upload by hand. Goal: monetization (YPP) plus a real own audience. Target audience (TA): USA > Germany > France. Excluded TA: India, Pakistan, Indonesia, Philippines, Nigeria.
- Known policy risks (from the owner's research doc, 2026-10-12): YouTube "inauthentic/mass-produced/repetitive content" rules (template channels, minimal-variation repeats, slideshows, compilations of different artists); creating new channels to dodge a demonetization can terminate all linked channels (matters for "channels for friends"); keep AI labels; don't impersonate voices or name artists. Suno: commercial use only for properly downloaded songs on a paid plan; outputs may collide between users; no guaranteed copyright.

## Data and method (all numbers are real; n is always shown)
- 119 channels ever found (2026-10-07..10-10 runs, 102 Mac DB + 17 cloud run). Today (2026-10-13) the YouTube Data API was read for all 119 (channels.list + all 9,032 uploads via playlistItems/videos.list = 479 units) and the top comments of the 2 most viewed long videos of 104 TA channels (208 units). No search.list was used.
- Every channel was put in ONE niche by two independent classifiers (agreed on 98/119; 21 resolved by the lead). Each channel got a content type: ai_original (new AI/own songs, no famous names), style_of_artists (new songs but titles name real artists as bait, e.g. "Dean Martin Romantic Oldies"), covers, artist_compilation (real recordings), live_or_docs, unknown.
- Channel metrics: subs now; long videos (>= 20 min); median and top views of long videos; hits = long videos with 10k+ views; breakout = 5x the median of the channel's other long videos; days from first long video to first 10k+ video; recent demand = median views/day of long videos uploaded in the last 30 days; momentum ("Разгон") = subs gained per day since the channel was first seen (Oct 7–10) divided by its lifetime subs/day (1.0 = usual pace; API rounds subs to 3 digits, so small channels read noisy); "*" = top video has fewer views than the channel has subscribers (subscribers likely old/bought); rhythm = long videos per week since the first long video; comment language = stop-word vote on top comments (English ≠ USA: Filipinos and Indians comment in English too).
- Composite = mean of 8 percentile ranks (0–100) among TA niches with 2+ channels: typical-video views, top-video views, number of channels with a 10k+ video (systematic), share of 10k+ videos, subs/day, recent demand, momentum, speed to the first 10k+ video. Small samples are pulled to 50: composite = 50 + (raw − 50) × n/(n+2).
- Ranking A = all channels of the niche (market demand). Ranking B = only channels with new music (ai_original + style_of_artists) = what a new channel can repeat. Ranking C = only ai_original (no real artist names) = the clean path the owner chose.
- Known biases: survivorship (niche_finder only sees winners — we do NOT know how many new channels in each niche failed); each phrase was searched in only 1–2 runs; channels found by phrases the owner chose (country/oldies/instrument phrases were searched more, so those niches have more channels); n is small everywhere.

## Рейтинг A: все каналы ниши (спрос рынка)

| # | Ниша | Итог | n (молодых) | Подп. медиана | Топ-видео медиана | Обычное видео | Каналов с 10k+ | Доля 10k+ | Подп./день | Свежий спрос | Разгон | * | Ритм/нед | Новая музыка, каналов | ЦА в комментах |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Сборники лав-сонгов 70–90-х | 84.1 | 6 (5) | 5 475 | 713 900 | 8 386 | 6 | 0.42 | 97 | 632 | 1.65 | 0 | 6.11 | 1 | 0.97 |
| 2 | Релакс: пиано, природа, сон, эмбиент-инди | 67.1 | 5 (5) | 1 930 | 80 794 | 2 980 | 4 | 0.3 | 67 | 660 | 0.7 | 0.2 | 4.72 | 1 | 0.94 |
| 3 | Рэп-классика 90–2000-х (Southern, Memphis, гангста) | 65 | 6 (6) | 1 290 | 57 388 | 4 729 | 6 | 0.26 | 18.6 | 321 | 0.56 | 0 | 3.19 | 6 | 0.96 |
| 4 | Классик-рок: лайвы, трибьюты, история | 64.5 | 3 (3) | 1 950 | 209 249 | 2 740 | 3 | 0.18 | 42.8 | 289 | 0.85 | 0 | 3.65 | 1 | 0.86 |
| 5 | Фолк, аппалачи, кантри-госпел | 62.6 | 2 (2) | 2 745 | 254 640 | 9 010 | 2 | 0.29 | 57 | 403 | 0.48 | 0 | 6.58 | 1 | 0.97 |
| 6 | Чилл-регги, регги-каверы олдис | 60.9 | 2 (2) | 6 630 | 644 180 | 6 359 | 1 | 0.29 | 102 | 271 | 0.04 | 0.5 | 18 | 1 | 1 |
| 7 | Дарк/аутло кантри-рэп (explicit) | 60 | 10 (10) | 1 940 | 45 052 | 2 333 | 10 | 0.16 | 30.3 | 173 | 0.7 | 0 | 6.44 | 10 | 1 |
| 8 | Винтажный джаз (Синатра, Нэт Кинг Коул) | 59.1 | 2 (2) | 3 345 | 177 006 | 2 670 | 2 | 0.28 | 46.25 | 564 | 1.29 | 0 | 3.1 | 1 | 0.7 |
| 9 | Блюз: дельта, буги, блюз-даб с банджо | 59 | 4 (4) | 1 635 | 115 134 | 3 811 | 4 | 0.16 | 27.35 | 252 | 0.37 | 0 | 4.58 | 3 | 0.85 |
| 10 | Хиты 70–90-х, Motown | 57.6 | 3 (3) | 22 000 | 61 498 | 1 828 | 3 | 0.19 | 253 | 193 | 0.19 | 0 | 4.02 | 0 | 0.85 |
| 11 | Романтические олдис 50–60-х («Golden Era of Love Songs») | 57.2 | 9 (9) | 1 300 | 78 675 | 2 152 | 8 | 0.14 | 28 | 251 | 0.46 | 0 | 4.05 | 6 | 0.8 |
| 12 | Балеарик / Café del Mar чилаут | 56 | 3 (3) | 2 290 | 189 903 | 3 904 | 3 | 0.19 | 36.3 | 160 | 0.24 | 0 | 6.85 | 3 | 0.78 |
| 13 | Сцены-ностальгия: «осень 1959 в городке», старое радио | 55.2 | 5 (5) | 2 800 | 110 185 | 1 854 | 3 | 0.11 | 42.4 | 106 | 0.33 | 0.2 | 6.32 | 5 | 0.95 |
| 14 | Дарк-кантри и вестерн-готика без рэпа (байкер-рок) | 52.1 | 5 (5) | 2 660 | 75 806 | 1 334 | 4 | 0.07 | 31.9 | 75 | 0.58 | 0.2 | 4.61 | 5 | 0.77 |
| 15 | Фламенко-фьюжн | 50.2 | 2 (1) | 4 475 | 92 000 | 2 486 | 2 | 0.17 | 28.7 | 223 | 0.49 | 0 | 29.68 | 2 | 0.22 |
| 16 | Рок-н-ролл/рокабилли/ду-воп 50-х | 49 | 3 (3) | 1 200 | 122 208 | 512 | 3 | 0.04 | 16 | 118 | 0.39 | 0 | 7.09 | 2 | 0.71 |
| 17 | Уютный джаз-эмбиент (кафе, дождь, город) | 46 | 2 (1) | 4 725 | 23 678 | 475 | 1 | 0.06 | 63.1 | 104 | 0.47 | 0.5 | 3.63 | 2 | — |
| 18 | Винтажное кантри/вестерн, инструментал (банджо, педал-стил) | 44.7 | 4 (4) | 2 275 | 97 074 | 412 | 2 | 0.03 | 47.2 | 18.4 | 0.58 | 0.25 | 5.25 | 3 | 0.69 |
| 19 | G-funk / West Coast / лоурайдер | 41.2 | 4 (3) | 6 455 | 36 308 | 276 | 2 | 0.02 | 73.75 | 41.1 | 0.28 | 0.5 | 7.13 | 4 | 0.99 |
| 20 | Психоделия/сёрф/экзотика/десерт-рок | 37.7 | 3 (3) | 1 220 | 12 705 | 986 | 2 | 0.01 | 14.4 | 65.2 | 0.2 | 0 | 4.86 | 3 | 1 |
| 21 | EDM-миксы «в стиле Avicii/Kygo» (сейчас рождественский поп) | 34.8 | 2 (2) | 1 085 | 27 172 | 448 | 1 | 0.03 | 12.2 | 8.4 | 0 | 0 | 4.56 | 0 | 0.86 |
| 22 | Электроника: техно, транс, хаус | 33.6 | 5 (5) | 1 730 | 6 053 | 160 | 2 | 0 | 48.4 | 15.3 | 0.09 | 0.4 | 3.9 | 2 | 0.16 |
| 23 | Дарксинт/киберпанк/чиллвейв | 33.4 | 2 (2) | 3 525 | 322 | 65 | 0 | 0 | 152 | 5.4 | 0 | 1 | 3.85 | 2 | — |
| 24 | Рождественские олдис | 30.6 | 3 (3) | 2 530 | 173 | 144 | 0 | 0 | 68.4 | 22 | 0 | 0.67 | 3.41 | 2 | — |
| 25 | Гитарный инструментал/метал для фокуса | 30.2 | 2 (2) | 1 310 | 3 962 | 49.5 | 0 | 0 | 19.65 | 13.7 | 0.18 | 0 | 3.9 | 0 | 1 |
| 26 | Smooth jazz и соул-R&B инструментал (сакс) | 25.5 | 4 (4) | 1 730 | 354 | 64.5 | 0 | 0 | 53.5 | 5.4 | 0 | 1 | 6.1 | 4 | — |

Ранг по каждой метрике (перцентиль 0–100):

| Ниша | Просмотры обычного видео (медиана медиан) | Потолок: просмотры топ-видео (медиана) | Каналов с видео 10k+ (систематичность) | Доля видео 10k+ (медиана) | Подписчиков в день (медиана) | Свежий спрос: просмотры/день видео за 30 дней | Разгон с первого замера (медиана) | Скорость: дней от первого длинного видео до первого 10k+ (меньше = лучше) |
|---|---|---|---|---|---|---|---|---|
| Сборники лав-сонгов 70–90-х | 96 | 100 | 90 | 100 | 88 | 96 | 100 | 94 |
| Релакс: пиано, природа, сон, эмбиент-инди | 76 | 56 | 80 | 96 | 76 | 100 | 88 | 20 |
| Рэп-классика 90–2000-х (Southern, Memphis, гангста) | 88 | 40 | 90 | 80 | 12 | 84 | 72 | 94 |
| Классик-рок: лайвы, трибьюты, история | 72 | 88 | 64 | 68 | 48 | 80 | 92 | 82 |
| Фолк, аппалачи, кантри-госпел | 100 | 92 | 40 | 92 | 68 | 88 | 64 | 58 |
| Чилл-регги, регги-каверы олдис | 92 | 96 | 20 | 88 | 92 | 76 | 16 | 94 |
| Дарк/аутло кантри-рэп (explicit) | 60 | 36 | 100 | 56 | 32 | 56 | 84 | 72 |
| Винтажный джаз (Синатра, Нэт Кинг Коул) | 68 | 80 | 40 | 84 | 52 | 92 | 96 | 34 |
| Блюз: дельта, буги, блюз-даб с банджо | 80 | 72 | 80 | 60 | 20 | 72 | 48 | 76 |
| Хиты 70–90-х, Motown | 48 | 44 | 64 | 76 | 100 | 60 | 28 | 82 |
| Романтические олдис 50–60-х («Golden Era of Love Songs») | 56 | 52 | 96 | 52 | 24 | 68 | 56 | 66 |
| Балеарик / Café del Mar чилаут | 84 | 84 | 64 | 72 | 40 | 52 | 36 | 48 |
| Сцены-ностальгия: «осень 1959 в городке», старое радио | 52 | 68 | 64 | 48 | 44 | 44 | 44 | 94 |
| Дарк-кантри и вестерн-готика без рэпа (байкер-рок) | 44 | 48 | 80 | 44 | 36 | 36 | 78 | 58 |
| Фламенко-фьюжн | 64 | 60 | 40 | 64 | 28 | 64 | 68 | 16 |
| Рок-н-ролл/рокабилли/ду-воп 50-х | 36 | 76 | 64 | 36 | 8 | 48 | 52 | 66 |
| Уютный джаз-эмбиент (кафе, дождь, город) | 32 | 24 | 20 | 40 | 72 | 40 | 60 | 48 |
| Винтажное кантри/вестерн, инструментал (банджо, педал-стил) | 24 | 64 | 40 | 28 | 56 | 20 | 78 | 26 |
| G-funk / West Coast / лоурайдер | 20 | 32 | 40 | 24 | 84 | 28 | 40 | 26 |
| Психоделия/сёрф/экзотика/десерт-рок | 40 | 20 | 40 | 20 | 4 | 32 | 32 | 48 |
| EDM-миксы «в стиле Avicii/Kygo» (сейчас рождественский поп) | 28 | 28 | 20 | 32 | 0 | 8 | 6 | 34 |
| Электроника: техно, транс, хаус | 16 | 16 | 40 | 8 | 60 | 16 | 20 | 40 |
| Дарксинт/киберпанк/чиллвейв | 8 | 4 | 6 | 8 | 96 | 0 | 6 | 6 |
| Рождественские олдис | 12 | 0 | 6 | 8 | 80 | 24 | 6 | 6 |
| Гитарный инструментал/метал для фокуса | 0 | 12 | 6 | 8 | 16 | 12 | 24 | 6 |
| Smooth jazz и соул-R&B инструментал (сакс) | 4 | 8 | 6 | 8 | 64 | 4 | 6 | 6 |

Не в рейтинге (вне ЦА или 1 канал):

| Ниша | n | ЦА | Подп. медиана | Топ-видео медиана |
|---|---|---|---|---|
| Дарк-трэп, хоррор-рэп | 1 | да | 1 770 | 13 635 |
| Текущие поп-хиты (Billboard) | 1 | да | 1 580 | 348 804 |
| Живой воршип (англ.) | 1 | да | 18 900 | 32 611 |
| Хинди-ретро (вне ЦА) | 5 | нет | 12 100 | 20 995 |
| Испаноязычные (вне ЦА) | 3 | нет | 8 510 | 70 174 |
| OPM, Филиппины (вне ЦА) | 2 | нет | 17 135 | 1 644 516 |
| Корейский трот (вне ЦА) | 2 | нет | 5 990 | 278 867 |
| Детские песни (чёрный список) | 1 | нет | 4 080 | 649 641 |
| Не музыка (влог) | 1 | нет | 1 170 | 8 506 |
| Китайский поп (вне ЦА) | 1 | нет | 1 240 | 4 742 |

## Рейтинг B: только каналы с новой музыкой (своя/ИИ, без записей известных артистов) — то, что можно повторить

| # | Ниша | Итог | n (молодых) | Подп. медиана | Топ-видео медиана | Обычное видео | Каналов с 10k+ | Доля 10k+ | Подп./день | Свежий спрос | Разгон | * | Ритм/нед | Новая музыка, каналов | ЦА в комментах |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Рэп-классика 90–2000-х (Southern, Memphis, гангста) | 72.2 | 6 (6) | 1 290 | 57 388 | 4 729 | 6 | 0.26 | 18.6 | 321 | 0.56 | 0 | 3.19 | 6 | 0.96 |
| 2 | Дарк/аутло кантри-рэп (explicit) | 71.6 | 10 (10) | 1 940 | 45 052 | 2 333 | 10 | 0.16 | 30.3 | 173 | 0.7 | 0 | 6.44 | 10 | 1 |
| 3 | Романтические олдис 50–60-х («Golden Era of Love Songs») | 64.4 | 6 (6) | 1 740 | 90 832 | 2 935 | 6 | 0.15 | 26.1 | 189 | 0.46 | 0 | 5.24 | 6 | 0.76 |
| 4 | Сцены-ностальгия: «осень 1959 в городке», старое радио | 62.5 | 5 (5) | 2 800 | 110 185 | 1 854 | 3 | 0.11 | 42.4 | 106 | 0.33 | 0.2 | 6.32 | 5 | 0.95 |
| 5 | Балеарик / Café del Mar чилаут | 62.2 | 3 (3) | 2 290 | 189 903 | 3 904 | 3 | 0.19 | 36.3 | 160 | 0.24 | 0 | 6.85 | 3 | 0.78 |
| 6 | Дарк-кантри и вестерн-готика без рэпа (байкер-рок) | 60 | 5 (5) | 2 660 | 75 806 | 1 334 | 4 | 0.07 | 31.9 | 75 | 0.58 | 0.2 | 4.61 | 5 | 0.77 |
| 7 | Фламенко-фьюжн | 56.7 | 2 (1) | 4 475 | 92 000 | 2 486 | 2 | 0.17 | 28.7 | 223 | 0.49 | 0 | 29.68 | 2 | 0.22 |
| 8 | Блюз: дельта, буги, блюз-даб с банджо | 55.7 | 3 (3) | 1 290 | 35 342 | 3 254 | 3 | 0.15 | 23.9 | 92.8 | 0.34 | 0 | 6.47 | 3 | 0.71 |
| 9 | Уютный джаз-эмбиент (кафе, дождь, город) | 50 | 2 (1) | 4 725 | 23 678 | 475 | 1 | 0.06 | 63.1 | 104 | 0.47 | 0.5 | 3.63 | 2 | — |
| 10 | Винтажное кантри/вестерн, инструментал (банджо, педал-стил) | 49.9 | 3 (3) | 2 240 | 186 510 | 698 | 2 | 0.06 | 43.1 | 25.9 | 0.29 | 0.33 | 4.62 | 3 | 0.69 |
| 11 | Рок-н-ролл/рокабилли/ду-воп 50-х | 46.1 | 2 (2) | 1 180 | 111 347 | 407 | 2 | 0.03 | 15.35 | 71.5 | 0.37 | 0 | 7.93 | 2 | 0.79 |
| 12 | G-funk / West Coast / лоурайдер | 44 | 4 (3) | 6 455 | 36 308 | 276 | 2 | 0.02 | 73.75 | 41.1 | 0.28 | 0.5 | 7.13 | 4 | 0.99 |
| 13 | Электроника: техно, транс, хаус | 42 | 2 (2) | 9 330 | 4 384 | 242 | 0 | 0 | 259 | 17.65 | 0.68 | 0.5 | 3.25 | 2 | — |
| 14 | Психоделия/сёрф/экзотика/десерт-рок | 39.3 | 3 (3) | 1 220 | 12 705 | 986 | 2 | 0.01 | 14.4 | 65.2 | 0.2 | 0 | 4.86 | 3 | 1 |
| 15 | Рождественские олдис | 35.2 | 2 (2) | 15 965 | 96.5 | 76 | 0 | 0 | 2 484 | 14.95 | 0.01 | 1 | 3.71 | 2 | — |
| 16 | Дарксинт/киберпанк/чиллвейв | 33.1 | 2 (2) | 3 525 | 322 | 65 | 0 | 0 | 152 | 5.4 | 0 | 1 | 3.85 | 2 | — |
| 17 | Smooth jazz и соул-R&B инструментал (сакс) | 26.4 | 4 (4) | 1 730 | 354 | 64.5 | 0 | 0 | 53.5 | 5.4 | 0 | 1 | 6.1 | 4 | — |

Ранг по каждой метрике (перцентиль 0–100):

| Ниша | Просмотры обычного видео (медиана медиан) | Потолок: просмотры топ-видео (медиана) | Каналов с видео 10k+ (систематичность) | Доля видео 10k+ (медиана) | Подписчиков в день (медиана) | Свежий спрос: просмотры/день видео за 30 дней | Разгон с первого замера (медиана) | Скорость: дней от первого длинного видео до первого 10k+ (меньше = лучше) |
|---|---|---|---|---|---|---|---|---|
| Рэп-классика 90–2000-х (Southern, Memphis, гангста) | 100 | 56 | 91 | 100 | 12 | 100 | 81 | 97 |
| Дарк/аутло кантри-рэп (explicit) | 69 | 50 | 100 | 81 | 38 | 81 | 100 | 88 |
| Романтические олдис 50–60-х («Golden Era of Love Songs») | 81 | 69 | 91 | 69 | 25 | 88 | 62 | 69 |
| Сцены-ностальгия: «осень 1959 в городке», старое радио | 62 | 81 | 69 | 62 | 56 | 69 | 44 | 97 |
| Балеарик / Café del Mar чилаут | 94 | 100 | 69 | 94 | 50 | 75 | 25 | 56 |
| Дарк-кантри и вестерн-готика без рэпа (байкер-рок) | 56 | 62 | 81 | 56 | 44 | 50 | 88 | 75 |
| Фламенко-фьюжн | 75 | 75 | 44 | 88 | 31 | 94 | 75 | 25 |
| Блюз: дельта, буги, блюз-даб с банджо | 88 | 38 | 69 | 75 | 19 | 56 | 50 | 81 |
| Уютный джаз-эмбиент (кафе, дождь, город) | 38 | 31 | 25 | 44 | 75 | 62 | 69 | 56 |
| Винтажное кантри/вестерн, инструментал (банджо, педал-стил) | 44 | 94 | 44 | 50 | 62 | 25 | 38 | 41 |
| Рок-н-ролл/рокабилли/ду-воп 50-х | 31 | 88 | 44 | 38 | 6 | 44 | 56 | 31 |
| G-funk / West Coast / лоурайдер | 25 | 44 | 44 | 31 | 81 | 31 | 31 | 41 |
| Электроника: техно, транс, хаус | 19 | 19 | 9 | 9 | 94 | 19 | 94 | 9 |
| Психоделия/сёрф/экзотика/десерт-рок | 50 | 25 | 44 | 25 | 0 | 38 | 19 | 56 |
| Рождественские олдис | 12 | 0 | 9 | 9 | 100 | 12 | 12 | 9 |
| Дарксинт/киберпанк/чиллвейв | 6 | 6 | 9 | 9 | 88 | 0 | 3 | 9 |
| Smooth jazz и соул-R&B инструментал (сакс) | 0 | 12 | 9 | 9 | 69 | 6 | 3 | 9 |

Не в рейтинге (вне ЦА или 1 канал):

| Ниша | n | ЦА | Подп. медиана | Топ-видео медиана |
|---|---|---|---|---|
| Сборники лав-сонгов 70–90-х | 1 | да | 8 410 | 1 385 861 |
| Релакс: пиано, природа, сон, эмбиент-инди | 1 | да | 1 930 | 80 794 |
| Винтажный джаз (Синатра, Нэт Кинг Коул) | 1 | да | 5 030 | 256 186 |
| Классик-рок: лайвы, трибьюты, история | 1 | да | 1 950 | 93 934 |
| Чилл-регги, регги-каверы олдис | 1 | да | 1 760 | 716 |
| Фолк, аппалачи, кантри-госпел | 1 | да | 1 100 | 27 541 |
| Китайский поп (вне ЦА) | 1 | нет | 1 240 | 4 742 |

## Рейтинг C: только ai_original — новая музыка БЕЗ имён реальных артистов в названиях (самый чистый путь)

| # | Ниша | Итог | n (молодых) | Подп. медиана | Топ-видео медиана | Обычное видео | Каналов с 10k+ | Доля 10k+ | Подп./день | Свежий спрос | Разгон | * | Ритм/нед | Новая музыка, каналов | ЦА в комментах |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Дарк/аутло кантри-рэп (explicit) | 72.4 | 10 (10) | 1 940 | 45 052 | 2 333 | 10 | 0.16 | 30.3 | 173 | 0.7 | 0 | 6.44 | 10 | 1 |
| 2 | Сцены-ностальгия: «осень 1959 в городке», старое радио | 64.6 | 5 (5) | 2 800 | 110 185 | 1 854 | 3 | 0.11 | 42.4 | 106 | 0.33 | 0.2 | 6.32 | 5 | 0.95 |
| 3 | Балеарик / Café del Mar чилаут | 63.5 | 3 (3) | 2 290 | 189 903 | 3 904 | 3 | 0.19 | 36.3 | 160 | 0.24 | 0 | 6.85 | 3 | 0.78 |
| 4 | Дарк-кантри и вестерн-готика без рэпа (байкер-рок) | 60.9 | 5 (5) | 2 660 | 75 806 | 1 334 | 4 | 0.07 | 31.9 | 75 | 0.58 | 0.2 | 4.61 | 5 | 0.77 |
| 5 | Романтические олдис 50–60-х («Golden Era of Love Songs») | 58.9 | 2 (2) | 1 600 | 77 651 | 4 304 | 2 | 0.21 | 26.75 | 219 | 0.32 | 0 | 5.07 | 2 | 0.79 |
| 6 | Фламенко-фьюжн | 57.2 | 2 (1) | 4 475 | 92 000 | 2 486 | 2 | 0.17 | 28.7 | 223 | 0.49 | 0 | 29.68 | 2 | 0.22 |
| 7 | Блюз: дельта, буги, блюз-даб с банджо | 57 | 3 (3) | 1 290 | 35 342 | 3 254 | 3 | 0.15 | 23.9 | 92.8 | 0.34 | 0 | 6.47 | 3 | 0.71 |
| 8 | Уютный джаз-эмбиент (кафе, дождь, город) | 51.1 | 2 (1) | 4 725 | 23 678 | 475 | 1 | 0.06 | 63.1 | 104 | 0.47 | 0.5 | 3.63 | 2 | — |
| 9 | Винтажное кантри/вестерн, инструментал (банджо, педал-стил) | 50.1 | 3 (3) | 2 240 | 186 510 | 698 | 2 | 0.06 | 43.1 | 25.9 | 0.29 | 0.33 | 4.62 | 3 | 0.69 |
| 10 | Рок-н-ролл/рокабилли/ду-воп 50-х | 46.5 | 2 (2) | 1 180 | 111 347 | 407 | 2 | 0.03 | 15.35 | 71.5 | 0.37 | 0 | 7.93 | 2 | 0.79 |
| 11 | Электроника: техно, транс, хаус | 41.7 | 2 (2) | 9 330 | 4 384 | 242 | 0 | 0 | 259 | 17.65 | 0.68 | 0.5 | 3.25 | 2 | — |
| 12 | Психоделия/сёрф/экзотика/десерт-рок | 40.4 | 3 (3) | 1 220 | 12 705 | 986 | 2 | 0.01 | 14.4 | 65.2 | 0.2 | 0 | 4.86 | 3 | 1 |
| 13 | G-funk / West Coast / лоурайдер | 36 | 3 (3) | 3 770 | 7 288 | 208 | 1 | 0 | 47.1 | 21.4 | 0 | 0.67 | 7.08 | 3 | 1 |
| 14 | Дарксинт/киберпанк/чиллвейв | 33.2 | 2 (2) | 3 525 | 322 | 65 | 0 | 0 | 152 | 5.4 | 0 | 1 | 3.85 | 2 | — |
| 15 | Smooth jazz и соул-R&B инструментал (сакс) | 27.1 | 4 (4) | 1 730 | 354 | 64.5 | 0 | 0 | 53.5 | 5.4 | 0 | 1 | 6.1 | 4 | — |

Ранг по каждой метрике (перцентиль 0–100):

| Ниша | Просмотры обычного видео (медиана медиан) | Потолок: просмотры топ-видео (медиана) | Каналов с видео 10k+ (систематичность) | Доля видео 10k+ (медиана) | Подписчиков в день (медиана) | Свежий спрос: просмотры/день видео за 30 дней | Разгон с первого замера (медиана) | Скорость: дней от первого длинного видео до первого 10k+ (меньше = лучше) |
|---|---|---|---|---|---|---|---|---|
| Дарк/аутло кантри-рэп (explicit) | 71 | 50 | 100 | 79 | 36 | 86 | 100 | 93 |
| Сцены-ностальгия: «осень 1959 в городке», старое радио | 64 | 79 | 79 | 64 | 57 | 71 | 50 | 100 |
| Балеарик / Café del Mar чилаут | 93 | 100 | 79 | 93 | 50 | 79 | 29 | 57 |
| Дарк-кантри и вестерн-готика без рэпа (байкер-рок) | 57 | 57 | 93 | 57 | 43 | 50 | 86 | 79 |
| Романтические олдис 50–60-х («Golden Era of Love Songs») | 100 | 64 | 50 | 100 | 21 | 93 | 43 | 71 |
| Фламенко-фьюжн | 79 | 71 | 50 | 86 | 29 | 100 | 79 | 21 |
| Блюз: дельта, буги, блюз-даб с банджо | 86 | 43 | 79 | 71 | 14 | 57 | 57 | 86 |
| Уютный джаз-эмбиент (кафе, дождь, город) | 36 | 36 | 25 | 43 | 86 | 64 | 71 | 57 |
| Винтажное кантри/вестерн, инструментал (банджо, педал-стил) | 43 | 93 | 50 | 50 | 64 | 29 | 36 | 36 |
| Рок-н-ролл/рокабилли/ду-воп 50-х | 29 | 86 | 50 | 36 | 7 | 43 | 64 | 29 |
| Электроника: техно, транс, хаус | 21 | 14 | 7 | 11 | 100 | 14 | 93 | 7 |
| Психоделия/сёрф/экзотика/десерт-рок | 50 | 29 | 50 | 29 | 0 | 36 | 21 | 57 |
| G-funk / West Coast / лоурайдер | 14 | 21 | 25 | 11 | 71 | 21 | 7 | 43 |
| Дарксинт/киберпанк/чиллвейв | 7 | 0 | 7 | 11 | 93 | 0 | 7 | 7 |
| Smooth jazz и соул-R&B инструментал (сакс) | 0 | 7 | 7 | 11 | 79 | 7 | 7 | 7 |

Не в рейтинге (вне ЦА или 1 канал):

| Ниша | n | ЦА | Подп. медиана | Топ-видео медиана |
|---|---|---|---|---|
| Сборники лав-сонгов 70–90-х | 1 | да | 8 410 | 1 385 861 |
| Рождественские олдис | 1 | да | 29 400 | 173 |
| Релакс: пиано, природа, сон, эмбиент-инди | 1 | да | 1 930 | 80 794 |
| Рэп-классика 90–2000-х (Southern, Memphis, гангста) | 1 | да | 1 350 | 45 965 |
| Фолк, аппалачи, кантри-госпел | 1 | да | 1 100 | 27 541 |
| Китайский поп (вне ЦА) | 1 | нет | 1 240 | 4 742 |

## Extra facts per niche (ranking-A order)

| niche | n | content types | AI disclosed | med long video min | channels with 5x breakout | above-niche-avg channels | lead channel share of views | phrase searches → anomalies (new) | avg views of videos found by its phrases | comment langs | example channels (subs/top views) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| love_songs_70s90s | 6 | {'unknown': 3, 'ai_original': 1, 'covers': 1, 'artist_compilation': 1} | 0 | 90.5 | 6 | 5 | 0.56 | 4 → 14 (7.0) | 39828 | en:165 tl:8 zh:1 ru:1 es:1 | blossomheartmusic (36100/2546811), alwaysinlove_lil (8410/1385861), vintagelovesongs-o7h (8500/1116452) |
| relax_ambient | 5 | {'unknown': 4, 'ai_original': 1} | 1 | 85 | 4 | 4 | 0.51 | 2 → 0 (0) | 827 | en:90 es:5 zh:3 vi:2 ru:1 | naturalclassical68 (5430/111224), rymed-studio (4710/90068), cozyhauntednights222 (1930/80794) |
| rap_classics_90s00s | 6 | {'style_of_artists': 5, 'ai_original': 1} | 0 | 71.0 | 6 | 6 | 0.29 | 3 → 6 (4.5) | 1109 | en:96 pt:2 ko:2 fr:1 ru:1 | 90smicdynasty (1290/206226), 90s200ship-hoparchive (3820/109918), goldenagerapradio (1210/58114) |
| classic_rock_live | 3 | {'live_or_docs': 2, 'style_of_artists': 1} | 1 | 65 | 3 | 3 | 0.92 | 2 → 1 (0.5) | 1488 | en:99 es:5 de:3 pt:3 ru:2 | thecenturyrock (1840/512471), staticyouthmusic (7640/209249), loststagearchives (1950/93934) |
| folk_oldtime_gospel | 2 | {'covers': 1, 'ai_original': 1} | 1 | 95.5 | 2 | 2 | 0.86 | 0 → 0 (0) |  | en:42 fr:1 ko:1 vi:1 | blackopal-j6d (4390/481738), appalachiangracegospel (1100/27541) |
| reggae_chill | 2 | {'covers': 1, 'style_of_artists': 1} | 1 | 74.0 | 1 | 1 | 0.98 | 0 → 0 (0) |  | en:30 de:1 | goparlapang4387 (11500/1287645), soulboundskank (1760/716) |
| outlaw_country_rap | 10 | {'ai_original': 10} | 5 | 64.0 | 10 | 10 | 0.28 | 6 → 22 (11.5) | 9938 | en:266 fr:2 vi:1 es:1 ko:1 | outlawcountryradio-s8o (4660/338367), outlawusamix (7300/290439), usarapoutlaw (2080/108280) |
| vintage_jazz | 2 | {'style_of_artists': 1, 'covers': 1} | 1 | 71.0 | 2 | 2 | 0.78 | 0 → 0 (0) |  | en:38 es:9 it:4 pt:3 fr:3 | jazzlegends86 (5030/256186), vintagejazzlounge60 (1660/97827) |
| blues | 4 | {'live_or_docs': 1, 'ai_original': 3} | 1 | 76.5 | 4 | 4 | 0.39 | 3 → 2 (2.0) | 1888 | en:81 ru:10 fr:3 es:2 id:1 | rabbitdust-f1v (2460/197463), bluescage-l9p (1980/194926), bayougatordub (1270/35342) |
| oldies_hits_mix | 3 | {'artist_compilation': 3} | 0 | 74 | 3 | 2 | 0.86 | 0 → 0 (0) |  | en:34 pt:5 es:2 fr:1 | vibrasrock (22000/1301756), motownrecords68 (30600/61498), legendshits80s (1820/39171) |
| romantic_oldies_50s60s | 9 | {'style_of_artists': 4, 'unknown': 2, 'covers': 1, 'ai_original': 2} | 3 | 64 | 9 | 8 | 0.27 | 3 → 35 (12.0) | 20789 | en:137 es:10 pt:6 ru:5 ko:4 | velvetroseoldies (5600/278859), vintageromanceradio-u8g (1930/271983), timelessclassicsradio (1300/91093) |
| balearic_chillout | 3 | {'ai_original': 3} | 0 | 120 | 3 | 3 | 0.44 | 2 → 3 (3.0) | 4123 | en:43 ru:15 fr:4 it:1 tl:1 | sunsetlunar-h8i (3980/249371), azurecoastlounge (1460/189903), mareacafedelsol (2290/86670) |
| nostalgia_scenes | 5 | {'ai_original': 5} | 1 | 71 | 4 | 3 | 0.78 | 0 → 0 (0) |  | en:105 ru:5 ko:3 es:2 zh:2 | solavelle1950s (4590/476926), statesofoldamerica (2800/121711), nostalgicmainstreet (2150/110185) |
| dark_country_gothic | 5 | {'ai_original': 5} | 4 | 52 | 4 | 4 | 0.38 | 2 → 0 (0) | 190 | en:80 ru:7 es:4 id:1 tl:1 | ironmileradio (2710/133235), darkcountryhits (1060/108747), hollowcountytales (2660/75806) |
| flamenco_fusion | 2 | {'ai_original': 2} | 0 | 137.0 | 2 | 2 | 0.88 | 2 → 2 (2.0) | 422 | en:13 ru:10 es:5 vi:4 zh:3 | lunadelcanto (7390/140141), solaraflamencomusic (1560/43860) |
| rock_n_roll_50s | 3 | {'unknown': 1, 'ai_original': 2} | 1 | 57 | 3 | 3 | 0.43 | 0 → 0 (0) |  | en:34 es:4 ru:4 fr:1 it:1 | rockabillystation (1200/146626), franksjukebox (1890/122208), rockinmainstreet (1160/76068) |
| cozy_jazz_ambience | 2 | {'ai_original': 2} | 0 | 133.5 | 1 | 1 | 0.98 | 2 → 1 (1.0) | 106 | en:3 | jazzypuppy-v2i (1590/46670), metrojazzjourneys (7860/686) |
| vintage_country_instrumental | 4 | {'ai_original': 3, 'unknown': 1} | 0 | 61.0 | 3 | 3 | 0.52 | 2 → 1 (1.0) | 446 | en:30 ru:5 es:3 pt:3 de:2 | countrylineradio (2240/279921), countrybriarvale (1980/186510), harmonymiles-hm (5680/7639) |
| g_funk_lowrider | 4 | {'ai_original': 3, 'style_of_artists': 1} | 1 | 37.5 | 3 | 3 | 0.8 | 2 → 6 (5.0) | 1480 | en:47 fr:4 it:1 | moonlitlowrider (9140/456580), goldenwestbeats (1190/65329), boulevard-riders (22400/7288) |
| psych_surf_exotica | 3 | {'ai_original': 3} | 1 | 64 | 3 | 3 | 0.53 | 4 → 2 (2.0) | 1517 | en:32 es:2 | retrovibeodyssey (1020/43695), channel62archive (1220/12705), cumbiamutante (1310/5681) |
| edm_style_mixes | 2 | {'covers': 2} | 0 | 175.5 | 2 | 2 | 0.92 | 0 → 0 (0) |  | en:8 de:1 it:1 | christmasnightsinseoul (1140/49674), memechristmas (1030/4669) |
| electronic_dance | 5 | {'ai_original': 2, 'unknown': 2, 'artist_compilation': 1} | 1 | 50 | 4 | 2 | 0.87 | 6 → 4 (4.0) | 3033 | es:14 en:4 ar:1 pt:1 fr:1 | vilarave (2660/210160), projectmoodmusic (1660/18424), gogetitfm (1460/6053) |
| synth_cyberpunk | 2 | {'ai_original': 2} | 1 | 92.5 | 0 | 2 | 0.98 | 2 → 1 (1.0) | 653 |  | in.mellow (1950/475), blackout.district (5100/170) |
| christmas_oldies | 3 | {'ai_original': 1, 'style_of_artists': 1, 'mixed': 1} | 0 | 77 | 1 | 1 | 1.0 | 0 → 0 (0) |  | es:1 ko:1 | christmasmemoriesmelodies (1060/5317), heart_breaker-p9j (29400/173), christmasnostalgia11 (2530/20) |
| guitar_instrumental_metal | 2 | {'covers': 2} | 2 | 53.0 | 2 | 2 | 0.71 | 2 → 2 (2.0) | 364 | en:18 | wijayastudioroom (1470/6471), wijayastudioroomproject (1150/1452) |
| smooth_jazz_sax | 4 | {'ai_original': 4} | 0 | 73.0 | 0 | 4 | 1.0 | 2 → 4 (4.0) | 10801 | en:2 | duskwell-i8o (13800/1514), cloudninesax (2320/371), boldloungesmooth (1130/336) |
| dark_trap_horror | 1 | {'unknown': 1} | 0 | 38 | 1 | 1 | 1.0 | 0 → 0 (0) |  | en:8 ru:1 | darktrap-i6i (1770/13635) |
| other_pop_hits | 1 | {'covers': 1} | 0 | 73 | 1 | 1 | 1.0 | 0 → 0 (0) |  | en:10 vi:2 | trendinghits_daily (1580/348804) |
| other_worship_live | 1 | {'live_or_docs': 1} | 0 | 27 | 0 | 1 | 1.0 | 0 → 0 (0) |  | en:20 es:1 | blueprintworship (18900/32611) |
| out_of_ta_hindi | 5 | {'artist_compilation': 5} | 0 | 47 | 4 | 2 | 0.72 | 0 → 0 (0) |  |  | 90sloverspoint (16400/5622741), goldeneranonstop (4830/274098), sonic2aura (203000/20995) |
| out_of_ta_spanish | 3 | {'artist_compilation': 1, 'unknown': 2} | 0 | 59 | 3 | 3 | 0.72 | 0 → 0 (0) |  |  | heavenworshipgod6868 (17700/448087), grandesblox (2110/70174), corosdeadoracion-v3q (8510/33990) |
| out_of_ta_filipino | 2 | {'unknown': 1, 'artist_compilation': 1} | 0 | 79.0 | 2 | 2 | 0.88 | 0 → 0 (0) |  |  | opmnostalgiamedley (29500/2580479), opmmemorylane (4770/708554) |
| out_of_ta_korean | 2 | {'artist_compilation': 2} | 0 | 76.5 | 2 | 2 | 0.89 | 0 → 0 (0) |  |  | ktrotmelody-r9r (9710/521605), 추억의트로트이야기 (2270/36129) |
| out_of_ta_kids | 1 | {'unknown': 1} | 0 | 32 | 1 | 1 | 1.0 | 0 → 0 (0) |  |  | gagatimerhymes (4080/649641) |
| other_nonmusic | 1 | {'unknown': 1} | 0 | 27 | 1 | 1 | 1.0 | 2 → 1 (1.0) | 2470 |  | hammondnoir (1170/8506) |
| out_of_ta_chinese | 1 | {'ai_original': 1} | 1 | 64 | 1 | 1 | 1.0 | 0 → 0 (0) |  |  | exclusiveplaylists (1240/4742) |

## Tags shared by 2+ channels of a niche (candidate search phrases; [channels, views of videos carrying the tag])

== outlaw_country_rap (10 ch): country rap [5ch 2076k]; outlaw rap [5ch 2069k]; dark country rap [5ch 1973k]; darkcountryplaylist [5ch 347k]; southern rap [4ch 1760k]; dark country music [4ch 1760k]; outlaw country music [4ch 1760k]; explicitlyrics [4ch 1169k]; outlawcountry [4ch 1169k]; darkcountry [4ch 1168k]; grittycountry [4ch 1104k]; whiskeyandsmoke [4ch 1100k]; countryrap [4ch 1020k]; darkcountryrap [4ch 998k]; southernrap [4ch 997k]; backroadmusic [4ch 946k]; outlawrap [4ch 915k]; darkwestern [4ch 869k]; dark outlaw country [4ch 838k]; southerngothic [4ch 756k]; outlawmusic [4ch 702k]; southernrock [4ch 697k]; badasscountry [4ch 642k]; outlaw country playlist [4ch 635k]; outlaw music [4ch 634k]; rebelmusic [4ch 619k]; noapologies [4ch 610k]; outlawmusic2026 [4ch 580k]; darkoutlawcountry [4ch 563k]; rebelsoul [4ch 555k]
== rap_classics_90s00s (6 ch): old school rap [5ch 1497k]; 90s rap [5ch 1164k]; 90s hip hop [5ch 1087k]; gangsta rap [5ch 1032k]; classic hip hop [4ch 1079k]; west coast rap [4ch 973k]; nate dogg [4ch 972k]; golden era hip hop [4ch 963k]; rap legends [4ch 942k]; three 6 mafia [4ch 728k]; scarface [4ch 552k]; ugk [4ch 547k]; old school rap mix [4ch 461k]; hip hop classics [4ch 457k]; 90s hip hop mix [4ch 301k]; 8ball & mjg [4ch 248k]; too short [4ch 247k]; g funk mix [4ch 242k]; west coast hip hop [4ch 180k]; juvenile [4ch 172k]; snoop dogg [3ch 1047k]; southern hip hop [3ch 921k]; 2000s hip hop [3ch 849k]; classic rap mix [3ch 730k]; street rap [3ch 721k]; 90s rap classics [3ch 709k]; hip hop mix [3ch 655k]; east coast rap [3ch 549k]; hip hop legends [3ch 498k]; 50 cent [3ch 479k]
== romantic_oldies_50s60s (9 ch): oldies music [7ch 1359k]; classic love songs [7ch 1251k]; vintage music [7ch 1159k]; retro music [5ch 1128k]; oldies but goodies [5ch 212k]; nostalgic music [5ch 101k]; classic hits [4ch 698k]; 60s music [4ch 465k]; timeless love songs [4ch 439k]; 50s music [4ch 356k]; 1950s love songs [4ch 294k]; timeless songs [3ch 826k]; golden era music [3ch 802k]; nostalgic songs [3ch 771k]; classic oldies [3ch 612k]; oldies love songs [3ch 515k]; love songs playlist [3ch 470k]; elvis presley [3ch 410k]; 1950s music [3ch 389k]; 70s music [3ch 387k]; oldies playlist [3ch 298k]; oldies songs [3ch 112k]; 50s 60s 70s music [3ch 104k]; oldies [3ch 41k]; vintage romantic music [3ch 22k]; nostalgic love songs [3ch 16k]; easy listening [2ch 1278k]; 50s love songs [2ch 1106k]; connie francis [2ch 1053k]; nostalgic oldies [2ch 986k]
== nostalgia_scenes (5 ch): relaxing instrumental music [2ch 377k]; coffee shop ambience [2ch 5k]; cozy cafe music [2ch 4k]; café music [2ch 3k]; relaxing music [2ch 2k]
== balearic_chillout (3 ch): cafe del mar [3ch 2057k]; sunset chillout [3ch 1951k]; tropical chillout [3ch 1522k]; lounge music [3ch 1418k]; ibiza sunset [3ch 1245k]; chillout music [3ch 1224k]; beach lounge music [3ch 1191k]; ibiza chillout [3ch 1003k]; summer vibes [3ch 910k]; ibiza chillout music [3ch 849k]; relaxing lounge music [3ch 731k]; relaxing beach music [3ch 728k]; ocean vibes [3ch 705k]; cafe del mar ibiza [3ch 703k]; cafe del mar chillout [3ch 665k]; coastal chillout [3ch 655k]; balearic lounge [3ch 654k]; mediterranean lounge [3ch 628k]; ocean lounge [3ch 621k]; balearic beats [3ch 612k]; beach vibes [3ch 573k]; summer chillout [3ch 571k]; ambient lounge [3ch 571k]; relaxing music [3ch 517k]; beach chillout [3ch 508k]; luxury lounge [3ch 487k]; ibiza lounge music [3ch 425k]; balearic chillout [3ch 414k]; mediterranean chillout [3ch 244k]; tropical lounge music [3ch 131k]
== dark_country_gothic (5 ch): dark country music [3ch 1075k]; dark americana [3ch 663k]; dark blues music [2ch 1069k]; outlaw rock [2ch 663k]; southern rock playlist [2ch 608k]; outlaw country music [2ch 464k]; southern gothic music [2ch 463k]; southern gothic [2ch 56k]; dark western [2ch 55k]; gothic country [2ch 43k]; dark country songs [2ch 1k]; acoustic dark country [2ch 0k]
== blues (4 ch): slide guitar blues [2ch 540k]; vintage blues [2ch 486k]; relaxing blues [2ch 474k]; mississippi delta blues [2ch 469k]; chill blues [2ch 272k]; slide guitar [2ch 258k]; roots rock [2ch 212k]; soul blues [2ch 101k]; texas blues [2ch 72k]; folk blues [2ch 53k]; relaxing music [2ch 45k]; soulful blues [2ch 44k]; background music [2ch 43k]; classic blues [2ch 41k]; swamp blues [2ch 39k]; study music [2ch 28k]; blues instrumental [2ch 24k]; blues music [2ch 18k]; raw blues [2ch 17k]; southern blues guitar [2ch 8k]; dark blues [2ch 2k]; roots blues music [2ch 2k]
== flamenco_fusion (2 ch): 
== vintage_country_instrumental (4 ch): country music [3ch 527k]; classic country [2ch 527k]; country songs [2ch 527k]; country playlist [2ch 527k]; country hits [2ch 527k]; cowboy music [2ch 26k]; western music [2ch 26k]
== cozy_jazz_ambience (2 ch): cozy jazz [2ch 97k]; piano jazz [2ch 95k]; study jazz [2ch 95k]; morning jazz [2ch 94k]; coffee jazz [2ch 94k]; chill jazz [2ch 94k]; work music [2ch 47k]
== rock_n_roll_50s (3 ch): 1950s music [2ch 179k]; classic rock and roll [2ch 179k]; retro music [2ch 179k]; rockabilly [2ch 179k]; rockabilly music [2ch 179k]; 1950s rock and roll [2ch 178k]; 50s rock and roll [2ch 178k]; 50s music [2ch 178k]; rock and roll playlist [2ch 178k]; oldies music [2ch 178k]; route 66 music [2ch 175k]
== love_songs_70s90s (6 ch): classic love songs [4ch 14603k]; timeless love songs [4ch 14425k]; greatest love songs [4ch 13958k]; 90s love songs [4ch 13468k]; 70s love songs [4ch 13351k]; 80s love songs [4ch 13290k]; love songs [3ch 13508k]; best love songs [3ch 13368k]; romantic ballads [3ch 12472k]; retro love songs [3ch 10669k]; romantic love songs [3ch 5611k]; beautiful love songs [3ch 4895k]; relaxing love songs [3ch 4806k]; nostalgic music [3ch 4107k]; nostalgic love songs [3ch 3404k]; classic hits [3ch 3005k]; oldies but goodies [2ch 11996k]; romantic songs [2ch 11742k]; soft rock ballads [2ch 10478k]; easy listening [2ch 10204k]; 70s 80s 90s love songs [2ch 9920k]; romantic playlist [2ch 9902k]; love songs playlist [2ch 3992k]; classic romantic songs [2ch 3368k]; relaxing music [2ch 2677k]; oldies love songs [2ch 2601k]; love songs collection [2ch 2590k]; soft rock love songs [2ch 1603k]; love songs 70s 80s 90s [2ch 1155k]; soft rock classics [2ch 1124k]
