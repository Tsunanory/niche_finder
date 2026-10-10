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
// gets the pushed values, a new one is added at the bottom, and no row is ever removed; the column "Обновлено" of
// the anomaly tabs and «Подсказки» says on which day a push last brought the row, and "Дата добавления" keeps the
// earliest day any push gave the channel, phrase or tag. A computer with a fresh or older database,
// or an older or newer finder, therefore only adds to the tab. Before, every push cleared the tab and
// wrote it again from the pushing computer's database, which on 2026-10-10 wiped the history.
const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const SPREADSHEET_ID = 'PASTE_THE_SPREADSHEET_ID';  // the long part of the sheet's URL, between /d/ and /edit

// The columns that name a row of a tab, by tab key; a push may name them itself ("keys"), these serve older finders,
// and a push without either is matched by the first set of KEY_SETS its titles hold.
const LINK = 'Ссылка на канал';
const ROW_KEYS = {
  anomalies_1: [LINK], anomalies_2: [LINK], anomalies_3: [LINK], anomalies_4: [LINK],
  phrases: ['Дата поиска', 'Фраза'], suggest: ['Подсказка'],
};
const KEY_SETS = [[LINK], ['Дата поиска', 'Фраза'], ['Подсказка']];
const ANOMALY_KEYS = ['anomalies_1', 'anomalies_2', 'anomalies_3', 'anomalies_4'];
const FIRST_SEEN = ['Дата добавления'];  // the earliest day known for the channel, phrase or tag: the day it first came
const STAND_IN = 'Найдено видео';  // a «Фразы» row with this cell empty stands in for a phrase the run did not search
// The script stamps every row a push brings into these tabs with the push's day, so a row no push has brought for a
// while (a channel that left the tab, a suggestion taken into the phrases) shows as old instead of current.
const UPDATED = 'Обновлено';
const STAMPED = ['anomalies_1', 'anomalies_2', 'anomalies_3', 'anomalies_4', 'suggest'];
const LOCK_MS = 2 * 60 * 1000;  // two computers pushing at once take turns; the finder waits 5 minutes in all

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
//   under, `keys` the titles of the columns that name a row (else ROW_KEYS), `clear` the titles whose empty pushed
//   cell does erase (a flag the finder knows to be off). Mode "keep" never touches the content, only the place; every
//   other mode ("replace" and "once" of older finders included) merges the rows into the tab (mergeTab). Answers
//   "ok <tabs written>", or "error <reason>" when the script fails (the tabs merged before it stay merged).
// {probe: true}: answers "merge 1 <the newest 'Дата поиска' in «Фразы», if any>", so a finder can tell this script
//   from one that clears a tab on every push, and knows from which run on the Sheet lacks its data.
// A wrong token answers "forbidden".
function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (d.token !== TOKEN) return ContentService.createTextOutput('forbidden');
  if (d.probe) return ContentService.createTextOutput(('merge 1 ' + newestRun()).trim());
  const lock = LockService.getScriptLock();
  try {
    lock.waitLock(LOCK_MS);
    const ss = SpreadsheetApp.openById(SPREADSHEET_ID);
    if (d.lists) {
      const answer = readLists(ss, d.lists);
      return ContentService.createTextOutput(answer === 'layout' ? answer : JSON.stringify(answer));
    }
    const sheets = d.sheets || [];
    const seen = sheets.some(s => ANOMALY_KEYS.includes(s.key)) ? earliestDays(ss) : null;
    let written = 0;
    sheets.forEach(s => {
      if (s.mode === 'keep' || !Array.isArray(s.rows) || !s.rows.length) return;
      const key = s.key || s.name;
      if (mergeTab(tabFor(ss, key, s.name), s, key, ANOMALY_KEYS.includes(key) ? seen : null)) written++;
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
  } catch (err) {  // the finder logs this answer; Apps Script's own error page would lose the reason
    return ContentService.createTextOutput('error ' + (err && err.message ? err.message : err));
  } finally {
    lock.releaseLock();
  }
}

// Merges a pushed tab `s` ({rows: [head, ...], widths, keys?, clear?}) into the sheet `sh`; true when anything was
// written. `seen` holds the earliest FIRST_SEEN day the other anomaly tabs give each channel (earliestDays). An empty
// sheet gets the rows as they are. Otherwise nothing is cleared, moved or removed:
// - a pushed column goes to the column of the same title in row 1; a title the sheet lacks becomes a new column at
//   its right end (bold, with the pushed width); the sheet's other columns and their widths and formats stay;
// - a pushed row whose key cells (keysOf) match a row of the sheet updates only the cells that differ: an empty pushed
//   cell erases nothing unless its title is in `clear`; any other pushed row is added below the last row that holds
//   data (a formula people filled down their own column does not count), its cells written into the pushed columns
//   only;
// - FIRST_SEEN is the earliest day known for the row's entity (its last key column: the channel, the phrase, the
//   tag), here, in the push and in `seen`, so a later day from a fresh database never wins;
// - in a STAMPED tab every row the push brings gets the day of the push in the column UPDATED;
// - a «Фразы» row whose STAND_IN cell is empty (a phrase the run did not search) is not taken;
// - a push whose titles hold no key, or hold a title twice, changes nothing.
// The changed rows are written in blocks (a run of neighbouring rows by a run of neighbouring pushed columns), so the
// work stays small for tabs of thousands of rows; a cell of such a block that does not change is written back as it
// was: its formula, or its value, text behind an apostrophe so the sheet keeps it text (bare in a Plain text cell).
function mergeTab(sh, s, key, seen) {
  const tz = sh.getParent().getSpreadsheetTimeZone();
  let head = s.rows[0].map(title => String(title == null ? '' : title).trim());
  let lines = s.rows.slice(1);
  let widths = (s.widths || []).slice();
  const named = head.filter(Boolean);
  if (new Set(named).size !== named.length) return false;
  if (STAMPED.includes(key) && !head.includes(UPDATED)) {
    const stamp = Utilities.formatDate(new Date(), tz, 'yyyy-MM-dd');
    head = [...head, UPDATED];
    lines = lines.map(line => [...line, stamp]);
    widths = [...widths, 12];
  }
  const keyTitles = keysOf(s, key, head);
  if (!keyTitles) return false;
  const standIn = head.indexOf(STAND_IN);
  if (keyTitles.includes('Фраза') && standIn >= 0) lines = lines.filter(line => line[standIn] !== '' && line[standIn] != null);
  const clear = Array.isArray(s.clear) ? s.clear : [];
  const keyFrom = keyTitles.map(title => head.indexOf(title));
  const entityFrom = keyFrom[keyFrom.length - 1];
  const firstFrom = head.findIndex(title => FIRST_SEEN.includes(title));
  const earliest = new Map(seen || []);  // entity -> earliest day
  const note = (entity, day) => {
    if (entity && day && (!earliest.has(entity) || day < earliest.get(entity))) earliest.set(entity, day);
  };
  if (firstFrom >= 0) lines.forEach(line => note(entityKey(line[entityFrom]), dayOf(line[firstFrom], tz)));

  const lastRow = sh.getLastRow();
  if (lastRow === 0) {
    const rows = [head, ...lines.map(line => head.map((_, j) => {
      const value = line[j] == null ? '' : line[j];
      return j === firstFrom ? earliestOf(value, earliest.get(entityKey(line[entityFrom])), tz) : value;
    }))];
    grow(sh, rows.length, head.length);
    sh.getRange(1, 1, rows.length, head.length).setValues(rows);
    widths.forEach((w, c) => { if (w) sh.setColumnWidth(c + 1, w * 7); });  // widths are in Excel characters
    sh.getRange(1, 1, 1, head.length).setFontWeight('bold');
    sh.setFrozenRows(1);
    return true;
  }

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
  grow(sh, lastRow, width);
  added.forEach(j => {
    sh.getRange(1, target[j]).setValue(head[j]).setFontWeight('bold');
    if (widths[j]) sh.setColumnWidth(target[j], widths[j] * 7);
  });

  const body = lastRow > 1 ? sh.getRange(2, 1, lastRow - 1, lastCol) : null;
  const old = body ? body.getValues() : [];
  const formulas = body ? body.getFormulas() : [];
  const formats = body ? body.getNumberFormats() : [];
  const shown = body ? body.getDisplayValues() : [];
  const keyAt = keyFrom.map(j => target[j]);
  const pushedAt = new Set(target.filter(c => c && c <= lastCol));
  const rowOf = new Map();  // row key -> sheet row of its first occurrence
  let lastUsed = 1;          // the last sheet row with data: in a pushed column, or typed into any other
  shown.forEach((cells, i) => {
    if (cells.some((v, c) => v !== '' && (pushedAt.has(c + 1) || !formulas[i][c]))) lastUsed = i + 2;
    const k = rowKey(keyAt.map(c => (c <= lastCol ? cells[c - 1] : '')));
    if (k && !rowOf.has(k)) rowOf.set(k, i + 2);
    const firstAt = firstFrom >= 0 ? target[firstFrom] : 0;
    if (firstAt && firstAt <= lastCol) note(entityKey(cells[target[entityFrom] - 1]), dayOf(old[i][firstAt - 1], tz));
  });
  const was = (row, c) => (row <= lastRow && c <= lastCol ? old[row - 2][c - 1] : '');
  const asWas = (row, c) => {  // the cell as it is, in a form that writes it back unchanged
    if (row > lastRow || c > lastCol) return '';
    const formula = formulas[row - 2][c - 1];
    if (formula) return formula;
    const value = old[row - 2][c - 1];
    if (typeof value !== 'string' || value === '' || formats[row - 2][c - 1] === '@') return value;
    return "'" + value;
  };

  const changed = new Map();  // sheet row -> its `next` (sheet column -> value to write, undefined = leave)
  const fresh = [];
  const freshOf = new Map();  // row key -> index in fresh, so a push that repeats a row adds it once
  lines.forEach(line => {
    const k = rowKey(keyFrom.map(j => line[j]));
    const first = earliest.get(entityKey(line[entityFrom]));
    const at = k ? rowOf.get(k) : undefined;
    if (at) {
      const next = changed.get(at) || new Array(width + 1).fill(undefined);
      let differs = false;
      head.forEach((title, j) => {
        const c = target[j];
        if (!c) return;
        let value = line[j] == null ? '' : line[j];
        const before = was(at, c);
        const filled = before !== '' && before != null;
        if (j === firstFrom) {
          value = earliestOf(value, first, tz);
          if (filled && !earlier(value, before, tz)) return;
        }
        if (value === '') {
          if (!filled || !clear.includes(title)) return;
        } else if (filled && sameCell(before, value, tz)) {
          return;
        }
        next[c] = value;
        differs = true;
      });
      if (differs) changed.set(at, next);
      return;
    }
    const cells = new Array(width + 1).fill(undefined);
    head.forEach((_, j) => {
      if (!target[j]) return;
      const value = line[j] == null ? '' : line[j];
      cells[target[j]] = j === firstFrom ? earliestOf(value, first, tz) : value;
    });
    if (k && freshOf.has(k)) {  // a row the push repeats: its later non-empty cells win
      const row = fresh[freshOf.get(k)];
      cells.forEach((value, c) => { if (value !== undefined && value !== '' && titles[c - 1] !== FIRST_SEEN[0]) row[c] = value; });
      return;
    }
    if (k) freshOf.set(k, fresh.length);
    fresh.push(cells);
  });

  const columns = [...new Set(target.filter(Boolean))].sort((a, b) => a - b);
  if (fresh.length) {  // new rows first: whatever happens to the updates after, the run's new rows are in
    grow(sh, lastUsed + fresh.length, width);
    runs(columns).forEach(([c1, c2]) => {
      const block = fresh.map(cells => cells.slice(c1, c2 + 1).map(v => (v === undefined ? '' : v)));
      sh.getRange(lastUsed + 1, c1, block.length, c2 - c1 + 1).setValues(block);
    });
  }
  const rows = [...changed.keys()].sort((a, b) => a - b);
  runs(columns).forEach(([c1, c2]) => runs(rows).forEach(([r1, r2]) => {
    const block = [];
    let any = false;
    for (let r = r1; r <= r2; r++) {
      const next = changed.get(r);
      const line = [];
      for (let c = c1; c <= c2; c++) {
        if (next[c] !== undefined) any = true;
        line.push(next[c] !== undefined ? next[c] : asWas(r, c));
      }
      block.push(line);
    }
    if (any) sh.getRange(r1, c1, block.length, c2 - c1 + 1).setValues(block);
  }));
  return added.length > 0 || fresh.length > 0 || rows.length > 0;
}

// The newest run label ("yyyy-MM-dd HH.mm") in the column 'Дата поиска' of «Фразы»; '' when there is none or the
// sheet cannot be read (the push that follows then reports the failure).
function newestRun() {
  try {
    const sh = findTab(SpreadsheetApp.openById(SPREADSHEET_ID), 'phrases', 'Фразы');
    if (!sh || sh.getLastRow() < 2) return '';
    const titles = sh.getRange(1, 1, 1, Math.max(sh.getLastColumn(), 1)).getDisplayValues()[0].map(t => String(t).trim());
    const at = titles.indexOf('Дата поиска');
    if (at < 0) return '';
    return sh.getRange(2, at + 1, sh.getLastRow() - 1, 1).getDisplayValues()
      .map(([text]) => String(text).trim()).filter(text => /^\d{4}-\d{2}-\d{2} \d{2}\.\d{2}$/.test(text))
      .reduce((a, b) => (b > a ? b : a), '');
  } catch (err) {
    return '';
  }
}

// The earliest FIRST_SEEN day the anomaly tabs give each channel, so a channel that moves to another tab keeps it.
function earliestDays(ss) {
  const tz = ss.getSpreadsheetTimeZone();
  const days = new Map();
  ANOMALY_KEYS.forEach((key, i) => {
    const sh = findTab(ss, key, 'Аномалии ' + (i + 1));
    if (!sh || sh.getLastRow() < 2) return;
    const lastCol = Math.max(sh.getLastColumn(), 1);
    const titles = sh.getRange(1, 1, 1, lastCol).getDisplayValues()[0].map(t => String(t).trim());
    const link = titles.indexOf(LINK);
    const first = titles.findIndex(title => FIRST_SEEN.includes(title));
    if (link < 0 || first < 0) return;
    const rows = sh.getLastRow() - 1;
    const links = sh.getRange(2, link + 1, rows, 1).getDisplayValues();
    const dates = sh.getRange(2, first + 1, rows, 1).getValues();
    links.forEach(([text], r) => {
      const entity = entityKey(text);
      const day = dayOf(dates[r][0], tz);
      if (entity && day && (!days.has(entity) || day < days.get(entity))) days.set(entity, day);
    });
  });
  return days;
}

// The titles of the columns that name a row of the push: its own `keys`, else ROW_KEYS of its tab key, else the
// first KEY_SETS entry its titles hold; null when none fits (the rows of such a push could not be matched).
function keysOf(s, key, head) {
  const has = keys => Array.isArray(keys) && keys.length > 0 && keys.every(title => head.includes(title));
  if (has(s.keys)) return s.keys;
  if (has(ROW_KEYS[key])) return ROW_KEYS[key];
  return KEY_SETS.find(has) || null;
}

// Makes the grid of `sh` at least `rows` by `cols`: a range past it cannot be written.
function grow(sh, rows, cols) {
  if (cols > sh.getMaxColumns()) sh.insertColumnsAfter(sh.getMaxColumns(), cols - sh.getMaxColumns());
  if (rows > sh.getMaxRows()) sh.insertRowsAfter(sh.getMaxRows(), rows - sh.getMaxRows());
}

// The runs of consecutive numbers in the sorted list `list`, as [first, last] pairs.
function runs(list) {
  const out = [];
  list.forEach(n => {
    if (out.length && out[out.length - 1][1] === n - 1) out[out.length - 1][1] = n;
    else out.push([n, n]);
  });
  return out;
}

// One text for a row's key cells ('' when all are empty), see entityKey.
function rowKey(cells) {
  const parts = cells.map(entityKey);
  return parts.some(Boolean) ? parts.join('\u0001') : '';
}

// A key cell as one text, the same whether pushed or read back from the sheet: a link formula =HYPERLINK("url")
// reads as its url (the way the sheet shows it), a leading apostrophe (text kept from running as a formula) is
// dropped, true and false in any case are one (the sheet shows a pushed "true" as TRUE), and plain digits read as
// their number (the sheet keeps a pushed "007" as 7). Any other text keeps its case: "Lofi" and "lofi" are two rows.
function entityKey(value) {
  const text = keyText(value);
  if (/^(true|false)$/i.test(text)) return text.toLowerCase();
  return /^\d+(?:\.\d+)?$/.test(text) ? String(Number(text)) : text;
}

function keyText(value) {
  let text = String(value == null ? '' : value).trim();
  const link = text.match(/^=HYPERLINK\("((?:[^"]|"")*)"/i);
  if (link) text = link[1].replace(/""/g, '"');
  else if (text.startsWith("'")) text = text.slice(1);
  return text;
}

// The day (yyyy-MM-dd) a cell holds: a date the sheet made of pushed text, or text that starts with one; '' else.
function dayOf(value, tz) {
  if (Object.prototype.toString.call(value) === '[object Date]') return Utilities.formatDate(value, tz, 'yyyy-MM-dd');
  const day = String(value == null ? '' : value).match(/^\d{4}-\d{2}-\d{2}/);
  return day ? day[0] : '';
}

// The pushed first-seen `value`, or the `known` day (yyyy-MM-dd) when that is earlier.
function earliestOf(value, known, tz) {
  const day = dayOf(value, tz);
  return known && (!day || known < day) ? known : value;
}

// True when the pushed `value` names an earlier day than the sheet's `was`.
function earlier(value, was, tz) {
  const pushed = dayOf(value, tz);
  const held = dayOf(was, tz);
  return Boolean(pushed && held && pushed < held);
}

// True when the sheet's cell `was` already shows the pushed `value`: the same number, the same date (a pushed date is
// text like 2026-10-10 that the sheet turned into a date), or the same text (a link formula compared by its url).
function sameCell(was, value, tz) {
  if (typeof value === 'number') return typeof was === 'number' && was === value;
  if (Object.prototype.toString.call(was) === '[object Date]') {
    const text = String(value);
    return Utilities.formatDate(was, tz, text.length > 10 ? 'yyyy-MM-dd HH:mm' : 'yyyy-MM-dd') === text;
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
