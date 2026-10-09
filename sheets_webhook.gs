// Google Apps Script web app that mirrors finder.py's workbook into one Google Sheet and serves it the lists that
// people edit in the "Списки" tab.
// Set up once: create the sheet, Extensions > Apps Script, paste this file, fill in the two constants below, then
// Deploy > New deployment > Web app > Execute as "Me", Who has access "Anyone". Put the /exec URL and the token in
// finder's .env as SHEETS_WEBHOOK_URL and SHEETS_WEBHOOK_TOKEN. After editing this file deploy a NEW VERSION of the
// same deployment (Manage deployments > edit), or the URL keeps running the old code. «Списки» now puts a date column
// after each list. Before migrating the old A:E layout, the script keeps a copy named «Списки (до дат, yyyy-MM-dd)».
// Tabs are found by a permanent key, not by their name: the first push with this version looks each tab up by the
// name finder gives it (Аномалии 1 to Аномалии 4, Списки, Фразы) and remembers its id (gid) in Script Properties as
// "tab:<key>". After that the tabs can be renamed freely, and the script never renames them. Deleting a tab makes the
// script create it again under its default name.
const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const SPREADSHEET_ID = 'PASTE_THE_SPREADSHEET_ID';  // the long part of the sheet's URL, between /d/ and /edit

const LISTS_TAB = 'Списки';
const LISTS_KEYS = ['keywords', 'blacklist', 'ta', 'white', 'channels'];  // item columns A, C, E, G, I
const LISTS_HEAD = ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА',
  'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться'];
const LISTS_OLD_HEAD = ['Ключи', 'Чёрный список ключей', 'Чёрный список ЦА', 'Белый список ЦА', 'Чёрный список каналов'];
// The old layout has its hints in F; this list is used only for a tab created before the layout migration.
const LISTS_OLD_HINT = [  // column F
  'Как пользоваться',
  'Одна запись в ячейке, пустые ячейки пропускаются. Строка, начинающаяся с #, — комментарий.',
  'Ключи и чёрный список ключей — обычные слова и фразы.',
  'Чёрный и белый списки ЦА — названия тегов, их можно выбрать из списка в ячейке (Индия, США...). Что скрыто за тегом: страны, языки, слова — описано в файлах tags_ta.txt и tags_white.txt на компьютере, таблицу этим засорять не нужно.',
  'Тег, которого нет в списке, подсвечивается и не действует, пока его не разобрали в файле тегов: попросите Claude.',
  'Скрипт читает вкладку при каждом запуске. Если таблица недоступна, он берёт списки последнего удачного чтения.',
  'Чёрный список ЦА действует: канал убирается, если его видео, теги или язык попадают под тег.',
  'Белый список ЦА — приоритет: каналы с признаками этих стран обходятся первыми и стоят выше в таблице. Верхний тег — самый главный.',
  'Чёрный список каналов — ссылка на канал (https://www.youtube.com/@имя или …/channel/UC…), @имя или ID канала. Такой канал никогда не попадает в аномалии и не обходится.',
  '«*» рядом со Score: у канала подписчиков больше, чем просмотров у его лучшего видео — подписчики, скорее всего, старые, а не от новых видео.',
];
const LISTS_HINT = [...LISTS_OLD_HINT.slice(0, 2),
  'Дата добавления — день, когда скрипт впервые увидел запись (первый запуск после того, как её вписали). Скрипт ставит её сам, править не нужно.',
  ...LISTS_OLD_HINT.slice(2)];  // column K

// Two kinds of body, both with the token.
// {lists: [{key, lines, choices?}]}: answers {keywords: [...], blacklist: [...], ta: [...], white: [...],
//   channels: [...]}, the non-empty cells of the five columns of the "Списки" tab. A missing tab is created and
//   filled from `lines`; an existing tab keeps what people wrote. `choices` are the values the column offers in a
//   dropdown; anything else in it is flagged.
// {sheets: [{key, name, mode, widths, rows}]}: the tabs in their final order (first = leftmost). `key` is the tab's
//   permanent id (anomalies_1 to anomalies_4, lists, phrases), `name` the one a missing tab is created under. mode
//   "replace" rewrites the tab every time, "once" writes it only when missing or incomplete (so a push that failed or
//   ran twice is repaired by the next one), "keep" never touches the content, only the place. Answers
//   "ok <tabs written>".
// A wrong token answers "forbidden".
function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (d.token !== TOKEN) return ContentService.createTextOutput('forbidden');
  const ss = SpreadsheetApp.openById(SPREADSHEET_ID);
  if (d.lists) {
    const answer = readLists(ss, d.lists);
    return ContentService.createTextOutput(answer === 'layout' ? answer : JSON.stringify(answer));
  }
  let written = 0;
  d.sheets.forEach(s => {
    if (s.mode === 'keep') return;
    const key = s.key || s.name;
    const found = findTab(ss, key, s.name);
    if (found && s.mode !== 'replace' && found.getLastRow() === s.rows.length) return;
    const sh = found || tabFor(ss, key, s.name);
    sh.clear();
    const cols = s.rows[0].length;
    sh.getRange(1, 1, s.rows.length, cols).setValues(s.rows);
    s.widths.forEach((w, c) => sh.setColumnWidth(c + 1, w * 7));  // widths are in Excel characters
    sh.getRange(1, 1, 1, cols).setFontWeight('bold');
    sh.setFrozenRows(1);
    written++;
  });
  let place = 0;
  d.sheets.forEach(s => {  // the order of the body is the order of the tabs; a missing "keep" tab is skipped
    const sh = findTab(ss, s.key || s.name, s.name);
    if (!sh) return;
    place++;
    if (sh.getIndex() !== place) { ss.setActiveSheet(sh); ss.moveActiveSheet(place); }
  });
  ss.getSheets()  // the empty tab a new sheet starts with
    .filter(sh => /^(Лист|Sheet)1$/.test(sh.getName()) && sh.getLastRow() === 0 && ss.getSheets().length > 1)
    .forEach(sh => ss.deleteSheet(sh));
  return ContentService.createTextOutput('ok ' + written);
}

// The tab with this permanent key: the sheet whose gid is stored under "tab:<key>" in Script Properties if it still
// exists, else the sheet named `name` (the first push of this version, or a tab deleted and made again by hand); its
// gid is stored. null when there is no such tab. Never creates or renames anything.
function findTab(ss, key, name) {
  const props = PropertiesService.getScriptProperties();
  const gid = props.getProperty('tab:' + key);
  const sh = (gid && ss.getSheets().filter(t => String(t.getSheetId()) === gid)[0]) || ss.getSheetByName(name);
  if (sh) props.setProperty('tab:' + key, String(sh.getSheetId()));
  return sh;
}

// findTab, and a new sheet named `name` when there is none (`onNew(sheet)` runs on a sheet made just now).
function tabFor(ss, key, name, onNew) {
  let sh = findTab(ss, key, name);
  if (!sh) {
    sh = ss.insertSheet(name);
    PropertiesService.getScriptProperties().setProperty('tab:' + key, String(sh.getSheetId()));
    if (onNew) onNew(sh);
  }
  return sh;
}

function readLists(ss, lists) {
  const given = {};
  lists.forEach(l => { given[l.key] = l; });
  const sh = tabFor(ss, 'lists', LISTS_TAB, fresh => {  // a missing tab is made and filled from the lines sent
    fresh.getRange(1, 1, 1, LISTS_OLD_HEAD.length).setValues([LISTS_OLD_HEAD]).setFontWeight('bold');
    fresh.getRange(1, 6, LISTS_OLD_HINT.length, 1).setValues(LISTS_OLD_HINT.map(t => [t])).setFontColor('#666666');
    fresh.getRange(1, 6).setFontWeight('bold');
    [30, 30, 30, 30, 30, 90].forEach((w, c) => fresh.setColumnWidth(c + 1, w * 7));
    fresh.setFrozenRows(1);
    LISTS_KEYS.forEach((key, c) => {
      const lines = (given[key] || {}).lines || [];
      if (lines.length) fresh.getRange(2, c + 1, lines.length, 1).setValues(lines.map(v => [v]));
    });
  });
  let layout = listsLayout(sh);
  if (!layout) return 'layout';
  if (layout === 'old') {
    migrateLists(ss, sh);
    layout = 'new';
  }
  const itemColumns = layout === 'new' ? LISTS_KEYS.map((_, i) => 2 * i + 1) : LISTS_KEYS.map((_, i) => i + 1);
  const today = Utilities.formatDate(new Date(), ss.getSpreadsheetTimeZone(), 'yyyy-MM-dd');
  const rowCount = Math.max(0, sh.getLastRow() - 1);
  const out = {};
  LISTS_KEYS.forEach((key, i) => {
    const choices = (given[key] || {}).choices || [];
    const itemColumn = itemColumns[i];
    const dateColumn = itemColumn + 1;
    const pairs = rowCount ? sh.getRange(2, itemColumn, rowCount, 2).getValues() : [];
    const dateRange = sh.getRange(1, dateColumn, sh.getMaxRows(), 1);
    dateRange.setNumberFormat('@');
    dateRange.setDataValidation(null);
    // ponytail: a date belongs to its row; track items by value if rows get reordered often
    let changed = false;
    const dates = pairs.map(([item, date]) => {
      const text = item == null ? '' : String(item).trim();
      let next = date;
      if (text && !text.startsWith('#') && (date === '' || date === null)) next = today;
      else if (!text && date !== '' && date !== null) next = '';
      if (!Object.is(next, date)) changed = true;
      return [next];
    });
    if (changed) sh.getRange(2, dateColumn, rowCount, 1).setValues(dates);
    sh.getRange(2, itemColumn, sh.getMaxRows() - 1, 1).setDataValidation(choices.length ? SpreadsheetApp.newDataValidation()
      .requireValueInList(choices, true).setAllowInvalid(true)
      .setHelpText('Выберите тег из списка. Другого тега скрипт не знает: его нужно разобрать в файле тегов (tags_ta.txt или tags_white.txt).').build() : null);
    out[key] = pairs.map(r => String(r[0]).trim()).filter(Boolean);
  });
  return out;
}

function listsLayout(sh) {
  const h = sh.getRange(1, 1, 1, 6).getValues()[0];
  if (h[1] === 'Дата добавления' && h[2] === 'Чёрный список ключей') return 'new';
  if (LISTS_OLD_HEAD.every((title, i) => h[i] === title) && h[5] === LISTS_OLD_HINT[0]) return 'old';
  return null;
}

function migrateLists(ss, sh) {
  const today = Utilities.formatDate(new Date(), ss.getSpreadsheetTimeZone(), 'yyyy-MM-dd');
  sh.copyTo(ss).setName(`Списки (до дат, ${today})`);
  for (let col = 5; col >= 1; col--) {
    sh.insertColumnAfter(col);
    sh.getRange(1, col + 1).setValues([['Дата добавления']]);
  }
  sh.getRange(1, 1, 1, LISTS_HEAD.length).setValues([LISTS_HEAD]).setFontWeight('bold');
  sh.getRange(1, 11, LISTS_HINT.length, 1).setValues(LISTS_HINT.map(t => [t])).setFontColor('#666666');
  sh.getRange(1, 11).setFontWeight('bold');
  [30, 14, 30, 14, 30, 14, 30, 14, 30, 14, 90].forEach((w, c) => sh.setColumnWidth(c + 1, w * 7));
  sh.setFrozenRows(1);
}
