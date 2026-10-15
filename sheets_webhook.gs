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
const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const SPREADSHEET_ID = 'PASTE_THE_SPREADSHEET_ID';  // the long part of the sheet's URL, between /d/ and /edit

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
// {sheets: [{key, name, mode, widths, rows, formats?, notes?, wrap?}]}: the tabs in their final order (first = leftmost).
//   `key` is the tab's permanent id (anomalies_1 to anomalies_4, lists, phrases, suggest, help), `name` the one a missing
//   tab is created under. mode "replace" rewrites the tab every time, "once" writes it only when missing or incomplete
//   (so a push that failed or ran twice is repaired by the next one), "keep" never touches the content, only the
//   place. `formats`: one Sheets number-format pattern per column ("@" text, "General" = automatic), set by hand on
//   every cell below the header, and "General" beyond the columns, before the values go in; `notes`: one note per column, on the header cell; `wrap`: wrap the
//   text of the tab. A body without them is written as before. A "keep" tab gets its `notes` only (when its layout is
//   the dated one): its content is the people's. Answers "ok <tabs written>", or "columns <keys>" (nothing touched)
//   when the formats or the notes of a tab do not match its columns.
// {read: [{key, name}]}: answers {"<key>": [[cell, ...], ...]}, every row of each tab found (by key, else by name) as the
//   Sheet shows it; a tab not found is left out, nothing is written. The sync reads the Sheet this way: a cloud machine
//   may not reach docs.google.com (its xlsx export), but it reaches this script.
// A wrong token answers "forbidden".
function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (d.token !== TOKEN) return ContentService.createTextOutput('forbidden');
  const ss = SpreadsheetApp.openById(SPREADSHEET_ID);
  if (d.read) return ContentService.createTextOutput(JSON.stringify(readTabs(ss, d.read)));
  if (d.lists) {
    const answer = readLists(ss, d.lists);
    return ContentService.createTextOutput(answer === 'layout' ? answer : JSON.stringify(answer));
  }
  const wrong = d.sheets.filter(s => s.mode !== 'keep' && ['formats', 'notes'].some(k => s[k] && s[k].length !== s.rows[0].length));
  if (wrong.length) return ContentService.createTextOutput('columns ' + wrong.map(s => s.key || s.name).join(','));
  let written = 0;
  d.sheets.forEach(s => {
    if (s.mode === 'keep') {
      if (s.notes && s.notes.length === LISTS_DATED_HEAD.length) noteLists(ss, s);
      return;
    }
    const key = s.key || s.name;
    const found = findTab(ss, key, s.name);
    if (found && s.mode !== 'replace' && found.getLastRow() === s.rows.length) return;
    const sh = found || tabFor(ss, key, s.name);
    sh.clear();
    const cols = s.rows[0].length;
    if (s.formats || s.notes) resetGrid(sh, s.rows.length, cols);
    if (s.formats) setFormats(sh, s.formats);  // before the values: Sheets reads every written value under the format its cell has
    sh.getRange(1, 1, s.rows.length, cols).setValues(s.rows);
    if (s.notes) sh.getRange(1, 1, 1, cols).setNotes([s.notes]);
    s.widths.forEach((w, c) => sh.setColumnWidth(c + 1, w * 7));  // widths are in Excel characters
    sh.getRange(1, 1, 1, cols).setFontWeight('bold');
    if (s.wrap) sh.getRange(1, 1, s.rows.length, cols).setWrap(true).setVerticalAlignment('top');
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

// Sheet.clear() leaves the number formats of an earlier layout (a date format kept in a column that now holds
// subscribers showed 4720 as 1912-12-02), and Sheets reads every written value under the format its cell already has.
// Range.clearFormat() does not help: it clears the look of the cells, not their number formats. So a tab that comes
// with formats or notes is first made ready: the grid is widened if the write does not fit, and the look and every note
// of the whole grid are cleared; setFormats then sets the number format of every cell by hand.
function resetGrid(sh, rowCount, colCount) {
  if (sh.getMaxRows() < rowCount) sh.insertRowsAfter(sh.getMaxRows(), rowCount - sh.getMaxRows());
  if (sh.getMaxColumns() < colCount) sh.insertColumnsAfter(sh.getMaxColumns(), colCount - sh.getMaxColumns());
  sh.getRange(1, 1, sh.getMaxRows(), sh.getMaxColumns()).clearFormat().clearNote();
}

// The number format of every cell of the grid, set by hand, "General" too: the header row as text, each column below the
// header (below the data too, so the next push finds it set) as its pattern, and the columns beyond the data as
// "General", so no format of an older layout survives anywhere.
function setFormats(sh, formats) {
  const rows = sh.getMaxRows();
  const extra = sh.getMaxColumns() - formats.length;
  sh.getRange(1, 1, 1, formats.length).setNumberFormat('@');
  if (extra > 0) sh.getRange(1, formats.length + 1, rows, extra).setNumberFormat('General');
  formats.forEach((pattern, c) => {
    if (rows > 1) sh.getRange(2, c + 1, rows - 1, 1).setNumberFormat(pattern);
  });
}

// Notes on the header cells of «Списки», one per column: only when the layout is the dated one; nothing else is touched.
function noteLists(ss, s) {
  const sh = findTab(ss, s.key || s.name, s.name);
  if (sh && listsLayout(sh) === 'new') sh.getRange(1, 1, 1, s.notes.length).setNotes([s.notes]);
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

function readTabs(ss, tabs) {
  const answer = {};
  tabs.forEach(t => {
    const sh = findTab(ss, t.key, t.name);
    if (sh) answer[t.key] = sh.getDataRange().getDisplayValues();
  });
  return answer;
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
