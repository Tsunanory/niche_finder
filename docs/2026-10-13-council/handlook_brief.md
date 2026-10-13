# Brief: describe how the best channels of a niche "feel" (read-only)

Input: /private/tmp/claude-501/-Users-tsunanory-Desktop-niche-finder/b425fd0d-a84e-4101-a4b5-6313c4b792cf/scratchpad/handlook_input.json
(list of channels; each has metadata, its 4 most viewed + 3 latest long videos with title, views, date, minutes, tags,
description, top comments, and `thumb_files` = local JPG thumbnails named `<top|latest>-<views>-<videoId>.jpg`).
Work ONLY on the channels of the niches named in your task. LOOK at every thumbnail file of those channels with the Read
tool (it shows images). Do not open any website, do not download anything.

For each channel write (Russian, simple short sentences, facts first; mark guesses as [НЕ ПРОВЕРЕНО]):
1. Картинка превью: что на ней (персонаж/пейзаж/предмет), стиль (фото, ИИ-арт, аниме, винтажная фотка), цвета (2–4 главных),
   текст на превью (сколько слов, каким шрифтом, что написано), повторяется ли шаблон от видео к видео.
2. Формула названия: шаблон с переменными, пример. Длина названия, эмодзи, капс, «|», годы/десятилетия, слова-триггеры.
3. Длина видео и структура: минуты, есть ли таймкоды/треклист, сколько треков, интро, повтор песен (если видно из описания).
4. Музыка: жанр, эпоха, настроение, темп/BPM если упомянут, инструменты, вокал (мужской/женский/нет), язык, explicit или нет.
   Опирайся на теги, описание и треклист.
5. Что взлетело и как часто: сравни топ-видео и последние (просмотры, дата, тема). Чем топ отличается от провалов.
6. Что пишут зрители (по топ-комментариям): возраст/откуда/зачем слушают (работа, дорога, сон, ностальгия), язык.
7. ИИ: раскрыт ли ИИ в описании; есть ли имена реальных артистов в названиях/тегах (риск).

Then per niche: «Как переиграть» — recipe for a NEW channel with NEW music (no real artist names, no reused recordings):
жанр, эпоха, BPM-диапазон, настроение, палитра, тип картинки, длина, формула названия (с примером), ритм загрузок, чего избегать.
Write the result to the output file named in your task (Markdown). Reply with one line: the path.
