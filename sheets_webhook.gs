// Google Apps Script web app that mirrors finder.py's workbook into one Google Sheet and serves it the lists that
// people edit in the "Списки" tab.
// Set up once: create the sheet, Extensions > Apps Script, paste this file, fill in the two constants below, then
// Deploy > New deployment > Web app > Execute as "Me", Who has access "Anyone". Put the /exec URL and the token in
// finder's .env as SHEETS_WEBHOOK_URL and SHEETS_WEBHOOK_TOKEN. After editing this file deploy a NEW VERSION of the
// same deployment (Manage deployments > edit), or the URL keeps running the old code. «Списки» now puts a date column
// after each list. Before migrating the old A:E layout, the script keeps a copy named «Списки (до дат, yyyy-MM-dd)»;
// if that name already exists, it adds «(2)», «(3)», and so on.
// Tabs are found by a permanent key, not by their name: the first push with this version looks each tab up by the
// name finder gives it (Аномалии 1 to Аномалии 4, Списки, Фразы) and remembers its id (gid) in Script Properties as
// "tab:<key>". After that the tabs can be renamed freely, and the script never renames them. Deleting a tab makes the
// script create it again under its default name.
// A push never clears a tab (since 2026-10-11): it is merged into what the tab holds. Columns are matched by their
// title in row 1, so they never move; a column the tab lacks is added at its right end, and columns the push lacks
// (older ones, or ones people added) are left alone. Rows are matched by their key columns (ROW_KEYS): a known row
// gets the pushed values, a new one is added at the bottom, and no row is ever removed. A computer with a fresh or
// older database, or an older or newer finder, therefore only adds to the tab. Before, every push cleared the tab and
// wrote it again from the pushing computer's database, which on 2026-10-10 wiped the history.
const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const SPREADSHEET_ID = 'PASTE_THE_SPREADSHEET_ID';  // the long part of the sheet's URL, between /d/ and /edit

// The columns that name a row of a tab, by tab key; a push may name them itself ("keys"), these serve older finders.
const LINK = 'Ссылка на канал';
const ROW_KEYS = {
  anomalies_1: [LINK], anomalies_2: [LINK], anomalies_3: [LINK], anomalies_4: [LINK],
  phrases: ['Дата поиска', 'Фраза'], suggest: ['Подсказка'],
};
const FIRST_SEEN = ['Дата добавления'];  // a filled cell of these columns keeps its value: the day the row first came
const LOCK_MS = 5 * 60 * 1000;  // two computers pushing at once take turns

const LISTS_TAB = 'Списки';
const LISTS_KEYS = ['keywords', 'blacklist', 'ta', 'white', 'channels'];  // item columns A, C, E, G, I
const LISTS_HEAD = ['Ключи', 'Чёрный список ключей', 'Чёрный список ЦА', 'Белый список ЦА', 'Чёрный список каналов'];
const LISTS_DATED_HEAD = [...LISTS_HEAD.flatMap(title => [title, 'Дата добавления']), 'Как пользоваться'];
const LISTS_HINT = [  // column K
  'Как пользоваться',
  'Одна запись в ячейке, пустые ячейки пропускаются. Строка, начинающаяся с #, — комментарий.',
  'Дата добавления — день, когда скрипт впервые увидел запись (первый запуск после того, как её вписали). Скрипт ставит её сам, править не нужно.',
  'Ключи и чёрный список ключей — обычные слова и фразы.',
  'Чёрный и белый списки ЦА — названия тегов, их можно выбрать из списка в ячейке (Индия, США...). Что скрыто за тегом: страны, языки, слова — описано в файлах tags_ta.txt и tags_white.txt на компьютере, таблицу этим засорять не нужно.',
  'Тег, которого нет в списке, подсвечивается и не действует, пока его не разобрали в файле тегов: попросите Claude.',
  'Скрипт читает вкладку при каждом запуске. Если таблица недоступна, он берёт списки последнего удачного чтения.',
  'Чёрный список ЦА действует: канал убирается, если его видео, теги или язык попадают под тег.',
  'Белый список ЦА — приоритет: каналы с признаками этих стран обходятся первыми и стоят выше в таблице. Верхний тег — самый главный.',
  'Чёрный список каналов — ссылка на канал (https://www.youtube.com/@имя или …/channel/UC…), @имя или ID канала. Такой канал никогда не попадает в аномалии и не обходится.',
  '«*» рядом со Score: у канала подписчиков больше, чем просмотров у его лучшего видео — подписчики, скорее всего, старые, а не от новых видео.',
];

// Two kinds of body, both with the token.
// {lists: [{key, lines, choices?}]}: answers {keywords: [...], blacklist: [...], ta: [...], white: [...],
//   channels: [...]}, the non-empty cells of the five columns of the "Списки" tab. A missing tab is created and
//   filled from `lines`; an existing tab keeps what people wrote. `choices` are the values the column offers in a
//   dropdown; anything else in it is flagged.
// {sheets: [{key, name, mode, widths, rows, keys?}]}: the tabs in their final order (first = leftmost). `key` is the
//   tab's permanent id (anomalies_1 to anomalies_4, lists, phrases, suggest), `name` the one a missing tab is created
//   under, `keys` the titles of the columns that name a row (else ROW_KEYS). Mode "keep" never touches the content,
//   only the place; every other mode ("replace" and "once" of older finders included) merges the rows into the tab
//   (mergeTab). Answers "ok <tabs written>".
// {probe: true}: answers "merge 1", so a finder can tell this script from one that clears a tab on every push.
// A wrong token answers "forbidden".
function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (d.token !== TOKEN) return ContentService.createTextOutput('forbidden');
  if (d.probe) return ContentService.createTextOutput('merge 1');
  const lock = LockService.getScriptLock();
  lock.waitLock(LOCK_MS);
  try {
    const ss = SpreadsheetApp.openById(SPREADSHEET_ID);
    if (d.lists) {
      const answer = readLists(ss, d.lists);
      return ContentService.createTextOutput(answer === 'layout' ? answer : JSON.stringify(answer));
    }
    const sheets = d.sheets || [];
    let written = 0;
    sheets.forEach(s => {
      if (s.mode === 'keep' || !Array.isArray(s.rows) || !s.rows.length) return;
      const key = s.key || s.name;
      if (mergeTab(tabFor(ss, key, s.name), s, key)) written++;
    });
    let place = 0;
    sheets.forEach(s => {  // the order of the body is the order of the tabs; a missing "keep" tab is skipped
      const sh = findTab(ss, s.key || s.name, s.name);
      if (!sh) return;
      place++;
      if (sh.getIndex() !== place) { ss.setActiveSheet(sh); ss.moveActiveSheet(place); }
    });
    ss.getSheets()  // the empty tab a new sheet starts with
      .filter(sh => /^(Лист|Sheet)1$/.test(sh.getName()) && sh.getLastRow() === 0 && ss.getSheets().length > 1)
      .forEach(sh => ss.deleteSheet(sh));
    return ContentService.createTextOutput('ok ' + written);
  } finally {
    lock.releaseLock();
  }
}

// Merges a pushed tab `s` ({rows: [head, ...], widths, keys?}) into the sheet `sh`; true when anything was written.
// An empty sheet gets the rows as they are. Otherwise nothing is cleared, moved or removed:
// - a pushed column goes to the column of the same title in row 1; a title the sheet lacks becomes a new column at
//   its right end (bold, with the pushed width); the sheet's other columns and their widths and formats stay;
// - a pushed row whose key cells (the `keys` titles, else ROW_KEYS[key], else the first column) match a row of the
//   sheet updates that row, cell by cell: an empty pushed cell never erases a filled one, a filled FIRST_SEEN cell
//   keeps its date, and only cells that change are written; any other pushed row is added at the bottom;
// - a push that lacks a key column changes nothing (its rows could not be matched, only piled up).
function mergeTab(sh, s, key) {
  const head = s.rows[0].map(title => String(title == null ? '' : title).trim());
  const widths = s.widths || [];
  const lastRow = sh.getLastRow();
  if (lastRow === 0) {
    sh.getRange(1, 1, s.rows.length, head.length).setValues(s.rows);
    widths.forEach((w, c) => sh.setColumnWidth(c + 1, w * 7));  // widths are in Excel characters
    sh.getRange(1, 1, 1, head.length).setFontWeight('bold');
    sh.setFrozenRows(1);
    return true;
  }
  const keyTitles = Array.isArray(s.keys) && s.keys.length ? s.keys : ROW_KEYS[key] || [head[0]];
  const keyFrom = keyTitles.map(title => head.indexOf(title));
  if (keyFrom.some(j => j < 0)) return false;

  const lastCol = Math.max(sh.getLastColumn(), 1);
  const titles = sh.getRange(1, 1, 1, lastCol).getDisplayValues()[0].map(t => String(t).trim());
  const target = [];  // pushed column j -> sheet column (1-based); 0 for a column without a title
  const added = [];   // pushed columns that become new sheet columns
  head.forEach((title, j) => {
    if (!title) { target.push(0); return; }
    let at = titles.indexOf(title);
    if (at < 0) { titles.push(title); at = titles.length - 1; added.push(j); }
    target.push(at + 1);
  });
  const width = titles.length;
  if (width > sh.getMaxColumns()) sh.insertColumnsAfter(sh.getMaxColumns(), width - sh.getMaxColumns());
  added.forEach(j => {
    sh.getRange(1, target[j]).setValue(head[j]).setFontWeight('bold');
    if (widths[j]) sh.setColumnWidth(target[j], widths[j] * 7);
  });

  const body = lastRow > 1 ? sh.getRange(2, 1, lastRow - 1, lastCol) : null;
  const old = body ? body.getValues() : [];
  const shown = body ? body.getDisplayValues() : [];
  const keyAt = keyFrom.map(j => target[j]);
  const rowOf = new Map();  // row key -> sheet row of its first occurrence
  shown.forEach((cells, i) => {
    const k = rowKey(keyAt.map(c => (c <= lastCol ? cells[c - 1] : '')));
    if (k && !rowOf.has(k)) rowOf.set(k, i + 2);
  });

  const tz = sh.getParent().getSpreadsheetTimeZone();
  const fresh = [];
  const freshOf = new Map();  // row key -> index in fresh, so a push that repeats a row does not add it twice
  let wrote = added.length > 0;
  s.rows.slice(1).forEach(line => {
    const k = rowKey(keyFrom.map(j => line[j]));
    const at = k ? rowOf.get(k) : undefined;
    if (at) {
      const before = old[at - 2];
      const next = new Array(width + 1).fill(undefined);  // sheet column -> value to write
      let changed = false;
      head.forEach((title, j) => {
        const c = target[j];
        const value = line[j];
        if (!c || value === '' || value == null) return;
        const was = c <= lastCol ? before[c - 1] : '';
        const filled = was !== '' && was != null;
        if (filled && FIRST_SEEN.includes(title)) return;
        next[c] = value;
        if (!filled || !sameCell(was, value, tz)) changed = true;
      });
      if (changed) { writeRuns(sh, at, next); wrote = true; }
      return;
    }
    const cells = new Array(width).fill('');
    head.forEach((_, j) => { if (target[j]) cells[target[j] - 1] = line[j] == null ? '' : line[j]; });
    if (k && freshOf.has(k)) {
      const row = fresh[freshOf.get(k)];
      cells.forEach((value, c) => { if (value !== '' && !(FIRST_SEEN.includes(titles[c]) && row[c] !== '')) row[c] = value; });
      return;
    }
    if (k) freshOf.set(k, fresh.length);
    fresh.push(cells);
  });
  if (fresh.length) {
    const first = lastRow + 1;
    const need = first + fresh.length - 1 - sh.getMaxRows();
    if (need > 0) sh.insertRowsAfter(sh.getMaxRows(), need);
    sh.getRange(first, 1, fresh.length, width).setValues(fresh);
    wrote = true;
  }
  return wrote;
}

// Writes the cells of `next` (sheet column -> value, undefined = leave the cell) into sheet row `row`, one range per
// run of neighbouring columns, so a cell the push does not set is never rewritten.
function writeRuns(sh, row, next) {
  let start = 0;
  for (let c = 1; c <= next.length; c++) {
    const set = c < next.length && next[c] !== undefined;
    if (set && !start) start = c;
    if (!set && start) {
      sh.getRange(row, start, 1, c - start).setValues([next.slice(start, c)]);
      start = 0;
    }
  }
}

// One text for a row's key cells ('' when all are empty): a pushed link formula =HYPERLINK("url") reads as its url,
// the way the sheet shows it, and a leading apostrophe (text that would run as a formula) is dropped.
function rowKey(cells) {
  const parts = cells.map(keyText);
  return parts.some(Boolean) ? parts.join('\u0001') : '';
}

function keyText(value) {
  let text = String(value == null ? '' : value).trim();
  const link = text.match(/^=HYPERLINK\("((?:[^"]|"")*)"/i);
  if (link) text = link[1].replace(/""/g, '"');
  else if (text.startsWith("'")) text = text.slice(1);
  return text;
}

// True when the sheet's cell `was` already shows the pushed `value`: the same number, the same date (a pushed date is
// text like 2026-10-10 that the sheet turned into a date), or the same text (a link formula compared by its url).
function sameCell(was, value, tz) {
  if (typeof value === 'number') return typeof was === 'number' && was === value;
  if (Object.prototype.toString.call(was) === '[object Date]') {
    return Utilities.formatDate(was, tz, 'yyyy-MM-dd') === String(value);
  }
  return keyText(was) === keyText(value);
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
    fresh.getRange(1, 1, 1, LISTS_DATED_HEAD.length).setValues([LISTS_DATED_HEAD]).setFontWeight('bold');
    fresh.getRange(1, 11, LISTS_HINT.length, 1).setValues(LISTS_HINT.map(t => [t])).setFontColor('#666666');
    fresh.getRange(1, 11).setFontWeight('bold');
    [30, 14, 30, 14, 30, 14, 30, 14, 30, 14, 90].forEach((w, c) => fresh.setColumnWidth(c + 1, w * 7));
    fresh.setFrozenRows(1);
    LISTS_KEYS.forEach((key, i) => {
      const lines = (given[key] || {}).lines || [];
      if (lines.length) fresh.getRange(2, 2 * i + 1, lines.length, 1).setValues(lines.map(v => [v]));
    });
  });
  const layout = listsLayout(sh);
  if (!layout) return 'layout';
  if (layout === 'old') migrateLists(ss, sh);
  const itemColumns = LISTS_KEYS.map((_, i) => 2 * i + 1);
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
  if (LISTS_HEAD.every((title, i) => h[i] === title) && h[5] === 'Как пользоваться') return 'old';
  return null;
}

function migrateLists(ss, sh) {
  const today = Utilities.formatDate(new Date(), ss.getSpreadsheetTimeZone(), 'yyyy-MM-dd');
  const backupBase = `Списки (до дат, ${today})`;
  let backupName = backupBase;
  for (let suffix = 2; ss.getSheetByName(backupName); suffix++) backupName = `${backupBase} (${suffix})`;
  sh.copyTo(ss).setName(backupName);
  for (let col = 5; col >= 1; col--) {
    sh.insertColumnAfter(col);
    sh.getRange(1, col + 1).setValues([['Дата добавления']]);
  }
  sh.getRange(1, 1, 1, LISTS_DATED_HEAD.length).setValues([LISTS_DATED_HEAD]).setFontWeight('bold');
  sh.getRange(1, 11, LISTS_HINT.length, 1).setValues(LISTS_HINT.map(t => [t])).setFontColor('#666666');
  sh.getRange(1, 11).setFontWeight('bold');
  [30, 14, 30, 14, 30, 14, 30, 14, 30, 14, 90].forEach((w, c) => sh.setColumnWidth(c + 1, w * 7));
  sh.setFrozenRows(1);
}
