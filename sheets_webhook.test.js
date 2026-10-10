const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const FIXED_NOW = '2026-10-08T18:30:00.000Z';
const source = fs.readFileSync(__dirname + '/sheets_webhook.gs', 'utf8');

// A cell as the sheet computes it: a link formula =HYPERLINK("url") shows its url, as in Google Sheets.
// Text written with a leading apostrophe is kept as text (a String object here), never as a formula or a number.
function shown(value) {
  if (value instanceof String) return value.toString();
  const link = typeof value === 'string' && value.match(/^=HYPERLINK\("((?:[^"]|"")*)"\)$/i);
  return link ? link[1].replace(/""/g, '"') : value;
}

function makeSheet(name, id, rows = [], maxRows = 100, maxCols = 26) {
  const sheet = {name, id, rows: rows.map(r => r.slice()), maxRows, maxCols, validations: {}, widths: {}, formats: {}, bold: [], reads: [], writes: []};
  Object.assign(sheet, {
    getName() { return this.name; }, setName(name) {
      if (this.ss.getSheetByName(name) && this.ss.getSheetByName(name) !== this) throw Error('duplicate sheet name');
      this.name = name; return this;
    }, getSheetId() { return this.id; },
    getIndex() { return this.ss.sheets.indexOf(this) + 1; }, getMaxRows() { return this.maxRows; },
    getLastRow() { return this.rows.reduce((n, r, i) => r && r.some(v => v !== '' && v != null) ? i + 1 : n, 0); },
    getLastColumn() { return this.rows.reduce((n, r) => Math.max(n, (r || []).reduce((m, v, c) => v !== '' && v != null ? c + 1 : m, 0)), 0); },
    getMaxColumns() { return this.maxCols; }, getParent() { return this.ss; },
    insertColumnsAfter(col, count) { this.maxCols += count; },
    insertRowsAfter(row, count) { this.maxRows += count; },
    getRange(row, col, rows = 1, cols = 1) { return makeRange(this, row, col, rows, cols); },
    setColumnWidth(col, width) { this.widths[col] = width; }, setFrozenRows(rows) { this.frozenRows = rows; },
    clear() { this.rows = []; this.validations = {}; },
    insertColumnAfter(col) {
      for (let r = 0; r < this.maxRows; r++) { this.rows[r] ||= []; this.rows[r].splice(col, 0, ''); }
      const next = {};
      for (const [key, value] of Object.entries(this.validations)) {
        const [r, c] = key.split(',').map(Number);
        next[`${r},${c > col ? c + 1 : c}`] = value;
        if (c === col) next[`${r},${col + 1}`] = value;
      }
      this.validations = next;
    },
    copyTo(ss) {
      const copy = makeSheet('Copy of ' + this.name, ss.nextId++, this.rows, this.maxRows);
      copy.validations = {...this.validations};
      return ss.add(copy);
    }
  });
  return sheet;
}

function makeRange(sheet, row, col, rows, cols) {
  const range = {sheet, row, col, rows, cols};
  return Object.assign(range, {
    getValues() {
      sheet.reads.push({row, col, rows, cols});
      return Array.from({length: rows}, (_, r) => Array.from({length: cols}, (_, c) => shown(sheet.rows[row + r - 1]?.[col + c - 1] ?? '')));
    },
    getDisplayValues() {
      return this.getValues().map(line => line.map(v => Object.prototype.toString.call(v) === '[object Date]'
        ? v.toISOString().slice(0, 10) : typeof v === 'boolean' ? String(v).toUpperCase() : String(v)));
    },
    getNumberFormats() {
      return Array.from({length: rows}, (_, r) => Array.from({length: cols}, (_, c) => sheet.formats[col + c] || 'General'));
    },
    getFormulas() {
      return Array.from({length: rows}, (_, r) => Array.from({length: cols}, (_, c) => {
        const value = sheet.rows[row + r - 1]?.[col + c - 1];
        return typeof value === 'string' && value.startsWith('=') ? value : '';
      }));
    },
    setValue(value) { return this.setValues([[value]]); },
    setValues(values) {
      assert.ok(row + values.length - 1 <= sheet.maxRows, 'a write below the last row of the grid');
      assert.ok(col + (values[0]?.length || 0) - 1 <= sheet.maxCols, 'a write right of the last column of the grid');
      assert.ok(values.every(line => line.length === values[0].length), 'ragged rows');
      sheet.writes.push({row, col, rows: values.length, cols: values[0]?.length || 0});
      values.forEach((line, r) => {
        sheet.rows[row + r - 1] ||= [];
        line.forEach((value, c) => {
          const text = sheet.formats[col + c] === '@';  // a Plain text cell keeps what is typed, apostrophe included
          sheet.rows[row + r - 1][col + c - 1] = typeof value === 'string' && value.startsWith("'") && !text ? new String(value.slice(1)) : value;
        });
      });
      return this;
    },
    setDataValidation(value) {
      for (let r = row; r < row + rows; r++) for (let c = col; c < col + cols; c++) sheet.validations[`${r},${c}`] = value;
      return this;
    },
    setNumberFormat(value) { for (let c = col; c < col + cols; c++) sheet.formats[c] = value; return this; },
    setFontWeight() { for (let c = col; c < col + cols; c++) sheet.bold.push(`${row},${c}`); return this; },
    setFontColor() { return this; }
  });
}

function makeSpreadsheet(sheets, timezone = 'Asia/Tokyo') {
  const ss = {sheets, timezone, nextId: 100};
  Object.assign(ss, {
    add(sheet) { sheet.ss = this; this.sheets.push(sheet); return sheet; }, getSheets() { return this.sheets; },
    getSheetByName(name) { return this.sheets.find(s => s.name === name) || null; },
    insertSheet(name) { return this.add(makeSheet(name, this.nextId++)); },
    getSpreadsheetTimeZone() { return this.timezone; }, setActiveSheet(sheet) { this.active = sheet; },
    moveActiveSheet(index) { this.sheets.splice(index - 1, 0, this.sheets.splice(this.sheets.indexOf(this.active), 1)[0]); },
    deleteSheet(sheet) { this.sheets.splice(this.sheets.indexOf(sheet), 1); }
  });
  sheets.forEach(s => { s.ss = ss; });
  return ss;
}

function post(ss, body, properties = new Map()) {
  ss.locks = ss.locks || [];
  const FixedDate = function (...args) { return new Date(...(args.length ? args : [FIXED_NOW])); };
  FixedDate.now = () => Date.parse(FIXED_NOW);
  FixedDate.parse = Date.parse;
  FixedDate.UTC = Date.UTC;
  FixedDate.prototype = Date.prototype;
  const context = vm.createContext({
    Date: FixedDate,
    SpreadsheetApp: {openById: () => ss, newDataValidation: () => {
      const rule = {};
      return {requireValueInList(v) { rule.values = v; return this; }, setAllowInvalid() { return this; }, setHelpText() { return this; }, build() { return rule; }};
    }},
    PropertiesService: {getScriptProperties: () => ({getProperty: k => properties.get(k) || null, setProperty: (k, v) => properties.set(k, v)})},
    LockService: {getScriptLock: () => ({waitLock: ms => { ss.locks.push('wait ' + ms); }, releaseLock: () => { ss.locks.push('release'); }})},
    Utilities: {formatDate: (date, timezone, format) => {
      assert.equal(timezone, ss.timezone);
      assert.ok(['yyyy-MM-dd', 'yyyy-MM-dd HH:mm'].includes(format), format);
      assert.equal(Object.prototype.toString.call(date), '[object Date]');
      const parts = Object.fromEntries(new Intl.DateTimeFormat('en', {timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23'}).formatToParts(date).map(p => [p.type, p.value]));
      const day = `${parts.year}-${parts.month}-${parts.day}`;
      return format === 'yyyy-MM-dd' ? day : `${day} ${parts.hour}:${parts.minute}`;
    }},
    ContentService: {createTextOutput: content => ({getContent: () => String(content)})}
  });
  vm.runInContext(source, context);
  return context.doPost({postData: {contents: JSON.stringify({token: TOKEN, ...body})}}).getContent();
}

let count = 0;
function test(name, fn) { fn(); count++; }

test('the lists response preserves item-only JSON including comments', () => {
  const head = ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА', 'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться'];
  const lists = makeSheet('Списки', 1, [head, ['# phrase comment', '2024-01-02', '# blacklist comment', '2024-01-03', 'TA', '2024-01-04', '# white comment', '2024-01-05', 'UC123', '2024-01-06', '']]);
  const answer = post(makeSpreadsheet([lists]), {lists: []});

  assert.equal(answer, '{"keywords":["# phrase comment"],"blacklist":["# blacklist comment"],"ta":["TA"],"white":["# white comment"],"channels":["UC123"]}');
  assert.deepEqual([lists.rows[1][1], lists.rows[1][3], lists.rows[1][5], lists.rows[1][7], lists.rows[1][9]], ['2024-01-02', '2024-01-03', '2024-01-04', '2024-01-05', '2024-01-06']);
});

test('new and unknown list layouts are detected at the web-app boundary', () => {
  const head = ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА', 'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться'];
  const fresh = makeSheet('Списки', 1, [head, ['ambient', '', '# keep comment', '', 'TA', '', 'white', '', 'UC123', '', 'hint']]);
  const result = JSON.parse(post(makeSpreadsheet([fresh]), {lists: []}));
  assert.deepEqual(result, {keywords: ['ambient'], blacklist: ['# keep comment'], ta: ['TA'], white: ['white'], channels: ['UC123']});

  const unknown = makeSheet('Списки', 2, [['Other', 'headers'], ['keep', 'as-is']]);
  const before = unknown.rows.map(row => row.slice());
  assert.equal(post(makeSpreadsheet([unknown]), {lists: []}), 'layout');
  assert.deepEqual(unknown.rows, before);
});

test('old list layout is backed up before its columns are interleaved', () => {
  const oldHead = ['Ключи', 'Чёрный список ключей', 'Чёрный список ЦА', 'Белый список ЦА', 'Чёрный список каналов', 'Как пользоваться'];
  const rows = Array.from({length: 77}, () => Array(6).fill(''));
  rows[0] = oldHead.slice();
  for (let row = 2; row <= 77; row++) rows[row - 1][0] = row === 2 ? '# group' : `phrase-${row}`;
  for (let row = 2; row <= 6; row++) rows[row - 1][2] = `ta-${row}`;
  for (let row = 2; row <= 4; row++) rows[row - 1][3] = `white-${row}`;
  rows[1][4] = 'UC123';
  rows[1][5] = 'old hint';
  const lists = makeSheet('Списки', 1, rows);
  const ss = makeSpreadsheet([lists], 'Asia/Tokyo');

  post(ss, {lists: []});

  const backup = ss.getSheetByName('Списки (до дат, 2026-10-09)');
  assert.ok(backup);
  assert.notStrictEqual(backup, lists);
  assert.deepEqual(backup.rows, rows);
  assert.deepEqual(backup.rows[0], oldHead);
  assert.equal(backup.rows[1][0], '# group');
  assert.deepEqual(lists.rows[0], ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА', 'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться']);
  assert.ok(lists.rows.some(row => String(row[10] || '').includes('Дата добавления — день')));
  for (let row = 2; row <= 77; row++) {
    const old = rows[row - 1];
    const migrated = lists.rows[row - 1];
    for (const [from, to] of [[0, 0], [1, 2], [2, 4], [3, 6], [4, 8]]) assert.equal(migrated[to], old[from]);
  }
  assert.deepEqual([1, 3, 5, 7, 9].map(c => lists.rows[0][c]), Array(5).fill('Дата добавления'));
  assert.equal(lists.rows[0][10], 'Как пользоваться');
  assert.deepEqual([1, 3, 5, 7, 9].map(c => lists.widths[c]), Array(5).fill(210));
  assert.deepEqual([2, 4, 6, 8, 10].map(c => lists.widths[c]), Array(5).fill(98));
  assert.equal(lists.widths[11], 630);
  const migrated = lists.rows.map(row => row.slice());
  post(ss, {lists: []});
  assert.equal(ss.getSheets().filter(sheet => sheet.getName().startsWith('Списки (до дат,')).length, 1);
  assert.deepEqual(lists.rows, migrated);
});

test('old-list migration can be retried after rollback without replacing either backup', () => {
  const oldHead = ['Ключи', 'Чёрный список ключей', 'Чёрный список ЦА', 'Белый список ЦА', 'Чёрный список каналов', 'Как пользоваться'];
  const firstRows = [oldHead, ['first phrase', 'first blocked', 'TA one', 'white one', 'UC111', 'first hint']];
  const secondRows = [oldHead, ['second phrase', 'second blocked', 'TA two', 'white two', 'UC222', 'second hint']];
  const lists = makeSheet('Списки', 1, firstRows);
  const ss = makeSpreadsheet([lists], 'Asia/Tokyo');
  const backupName = 'Списки (до дат, 2026-10-09)';

  post(ss, {lists: []});
  assert.deepEqual(ss.getSheetByName(backupName).rows, firstRows);

  // Simulate restoring the old-layout tab while keeping its migration backup.
  lists.rows = secondRows.map(row => row.slice());
  let answer;
  assert.doesNotThrow(() => { answer = JSON.parse(post(ss, {lists: []})); });

  assert.deepEqual(answer, {
    keywords: ['second phrase'], blacklist: ['second blocked'], ta: ['TA two'], white: ['white two'], channels: ['UC222']
  });
  assert.deepEqual(ss.getSheetByName(backupName).rows, firstRows);
  assert.deepEqual(ss.getSheetByName(`${backupName} (2)`).rows, secondRows);
  const migrated = lists.rows.map(row => row.slice());

  post(ss, {lists: []});
  assert.deepEqual(lists.rows, migrated);
  assert.equal(ss.getSheets().filter(sheet => sheet.getName().startsWith('Списки (до дат,')).length, 2);
});

test('list dates are added once as local text without rewriting item cells', () => {
  const head = ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА', 'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться'];
  const rows = [
    head,
    ['# phrase comment', '2021-01-01', '# blacklist comment', '', 'tag', '', '# white comment', '', 'UC123', '', ''],
    ['phrase', '', 'blocked', '', '# ta comment', '', 'white', '', '', '', ''],
    ['kept', '2024-02-03', '', '', '', '', '', '', '', '', ''],
    ['', '2020-01-01', '', '', '', '', '', '', '', '', ''],
    ['=FORMULA()', '', '', '', '', '', '', '', '', '', ''],
    ['zero date', 0, '', '', '', '', '', '', '', '', '']
  ];
  const lists = makeSheet('Списки', 1, rows, 20);
  const ss = makeSpreadsheet([lists], 'Asia/Tokyo');

  const answer = JSON.parse(post(ss, {lists: []}));

  assert.equal(lists.rows[1][1], '2021-01-01');
  assert.equal(lists.rows[2][1], '2026-10-09');
  assert.equal(lists.rows[3][1], '2024-02-03');
  assert.equal(lists.rows[4][1], '');
  assert.equal(lists.rows[5][1], '2026-10-09');
  assert.equal(lists.rows[6][1], 0);
  assert.equal(lists.rows[1][3], '');
  assert.equal(lists.rows[2][5], '');
  assert.equal(lists.rows[1][7], '');
  for (const [row, dateCol] of [[3, 3], [2, 5], [3, 7], [2, 9]]) assert.equal(lists.rows[row - 1][dateCol], '2026-10-09');
  assert.equal(lists.rows[5][0], '=FORMULA()');
  assert.deepEqual([2, 4, 6, 8, 10].map(c => lists.formats[c]), Array(5).fill('@'));
  assert.deepEqual(answer, {
    keywords: ['# phrase comment', 'phrase', 'kept', '=FORMULA()', 'zero date'],
    blacklist: ['# blacklist comment', 'blocked'], ta: ['tag', '# ta comment'],
    white: ['# white comment', 'white'], channels: ['UC123']
  });
  const pairReads = lists.reads.filter(r => r.row === 2 && r.cols === 2 && [1, 3, 5, 7, 9].includes(r.col));
  assert.deepEqual(pairReads.map(r => r.col), [1, 3, 5, 7, 9]);
  const itemWrites = lists.writes.filter(w => w.row >= 2 && [1, 3, 5, 7, 9].includes(w.col));
  assert.deepEqual(itemWrites, []);
  const dateWrites = lists.writes.filter(w => w.row === 2 && [2, 4, 6, 8, 10].includes(w.col));
  assert.deepEqual(dateWrites, [2, 4, 6, 8, 10].map(col => ({row: 2, col, rows: 6, cols: 1})));
  const snapshot = lists.rows.map(row => row.slice());
  lists.reads = [];
  lists.writes = [];
  post(ss, {lists: []});
  assert.deepEqual(lists.rows, snapshot);
  assert.deepEqual(lists.writes, []);
});

test('date columns have no inherited dropdowns and TA choices stay on item columns', () => {
  const oldHead = ['Ключи', 'Чёрный список ключей', 'Чёрный список ЦА', 'Белый список ЦА', 'Чёрный список каналов', 'Как пользоваться'];
  const lists = makeSheet('Списки', 1, [oldHead, ['phrase', '', 'tag', 'US', '', '']]);
  for (let row = 1; row <= lists.maxRows; row++) {
    lists.validations[`${row},3`] = {values: ['old TA']};
    lists.validations[`${row},4`] = {values: ['old white']};
  }
  const ss = makeSpreadsheet([lists]);

  post(ss, {lists: [{key: 'ta', choices: ['India', 'Pakistan']}, {key: 'white', choices: ['US']}]});

  for (const col of [2, 4, 6, 8, 10]) for (let row = 1; row <= lists.maxRows; row++) {
    assert.equal(lists.validations[`${row},${col}`] ?? null, null);
  }
  assert.deepEqual(Array.from(lists.validations['2,5'].values), ['India', 'Pakistan']);
  assert.deepEqual(Array.from(lists.validations['2,7'].values), ['US']);
  for (const col of [1, 3, 9]) assert.equal(lists.validations[`2,${col}`] ?? null, null);
});

test('a missing lists tab starts in the dated layout and receives lines', () => {
  const ss = makeSpreadsheet([]);
  const answer = JSON.parse(post(ss, {lists: [
    {key: 'keywords', lines: ['ambient', '# keyword comment']},
    {key: 'blacklist', lines: ['spam']},
    {key: 'ta', lines: ['India'], choices: ['India']},
    {key: 'white', lines: ['US'], choices: ['US']},
    {key: 'channels', lines: ['UC123']}
  ]}));
  const lists = ss.getSheetByName('Списки');

  assert.equal(ss.getSheets().length, 1);
  assert.deepEqual(lists.rows[0], ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА', 'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться']);
  assert.deepEqual([lists.rows[1][0], lists.rows[1][2], lists.rows[1][4], lists.rows[1][6], lists.rows[1][8]], ['ambient', 'spam', 'India', 'US', 'UC123']);
  assert.deepEqual([lists.rows[1][1], lists.rows[1][3], lists.rows[1][5], lists.rows[1][7], lists.rows[1][9]], Array(5).fill('2026-10-09'));
  assert.equal(lists.rows[2][0], '# keyword comment');
  assert.equal(lists.rows[2][1], '');
  assert.equal(lists.rows[0][10], 'Как пользоваться');
  assert.ok(lists.rows.some(row => String(row[10] || '').includes('Дата добавления — день')));
  assert.deepEqual([1, 3, 5, 7, 9].map(c => lists.widths[c]), Array(5).fill(210));
  assert.deepEqual([2, 4, 6, 8, 10].map(c => lists.widths[c]), Array(5).fill(98));
  assert.equal(lists.widths[11], 630);
  assert.equal(lists.frozenRows, 1);
  assert.deepEqual([2, 4, 6, 8, 10].map(c => lists.formats[c]), Array(5).fill('@'));
  assert.deepEqual(answer.keywords, ['ambient', '# keyword comment']);
});

const OLD_HEAD = ['Score', '*', 'Ссылка на канал', 'Подписчики', 'Возраст (дни)', 'Всего видео', 'Просмотры топ-видео',
  'Название топ-видео', 'Дата топ-видео', 'Белый список ЦА', 'Найден через', 'Дата добавления'];
const NEW_HEAD = ['Score', '*', 'Heat', 'Разгон', 'Охват', 'Просмотры за сутки', 'Стабильность', 'Ссылка на канал', 'Подписчики',
  'Возраст (дни)', 'Всего видео', 'Просмотры топ-видео', 'Название топ-видео', 'Дата топ-видео', 'Белый список ЦА', 'Найден через',
  'Дата добавления', 'Найден фразами', 'Score по просмотрам', 'Лайков на 1000 просмотров'];
const NEW_WIDTHS = [9, 3, 8, 9, 9, 12, 12, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50, 14, 14];
const STAMP = '2026-10-09';  // the day of FIXED_NOW in the default Asia/Tokyo sheet
const link = handle => `=HYPERLINK("https://www.youtube.com/@${handle}")`;
const anomalyPush = (rows, extra = {}) => ({key: 'anomalies_1', name: 'Аномалии 1', mode: 'merge', widths: NEW_WIDTHS,
  keys: ['Ссылка на канал'], clear: ['*', 'Белый список ЦА'], rows: [NEW_HEAD, ...rows], ...extra});
const newRow = (handle, score, subs, added, extra = {}) => NEW_HEAD.map(title => ({
  'Score': score, '*': '', 'Heat': 1.5, 'Разгон': '', 'Охват': 20, 'Просмотры за сутки': '', 'Стабильность': 0.1,
  'Ссылка на канал': link(handle), 'Подписчики': subs, 'Возраст (дни)': 40, 'Всего видео': 6, 'Просмотры топ-видео': 90071,
  'Название топ-видео': `${handle} mix`, 'Дата топ-видео': '2026-09-24', 'Белый список ЦА': 'США', 'Найден через': 'поиск',
  'Дата добавления': added, 'Найден фразами': 'slowcore', 'Score по просмотрам': 1046.6, 'Лайков на 1000 просмотров': 0.5,
  ...extra}[title]));
const cellsOf = (sheet, row) => sheet.rows[row - 1].map(shown);

function oldAnomalies() {  // the tab as an older finder left it, with a column people added at its right end
  return makeSheet('Аномалии 1', 10, [
    [...OLD_HEAD, 'Заметки'],
    [12, '', link('kept'), 3000, 50, 5, 1200, 'kept mix', '2026-09-01', 'США', 'поиск', '2026-09-20', 'смотрю'],
    [9, '*', link('both'), 1000, 30, 4, 800, 'both mix', '2026-09-10', '', 'поиск', '2026-09-25', ''],
    [7, '', link('third'), 2000, 70, 9, 500, 'third mix', '2026-08-30', 'Германия', link('parent'), '2026-09-28', 'позвонить'],
  ]);
}

test('a push merges into the tab: columns by title, rows by link, nothing removed', () => {
  const lists = makeSheet('Списки', 11, [['Ключи', 'Дата добавления'], ['typed', '2026-10-09']]);
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([lists, anomaly]);
  const keepBefore = lists.rows.map(row => row.slice());
  const before = anomaly.rows.map(row => row.slice());

  const answer = post(ss, {sheets: [
    anomalyPush([newRow('both', 47, 4720, '2026-10-10', {'*': '*'}), newRow('fresh', 18.1, 2500, '2026-10-10')]),
    {key: 'lists', name: 'Списки', mode: 'keep', widths: [], rows: []}
  ]});

  assert.equal(answer, 'ok 1');
  const head = anomaly.rows[0].map(shown);
  assert.deepEqual(head.slice(0, 13), [...OLD_HEAD, 'Заметки']);  // the old columns and the people's column stay put
  assert.deepEqual(head.slice(13), ['Heat', 'Разгон', 'Охват', 'Просмотры за сутки', 'Стабильность', 'Найден фразами',
    'Score по просмотрам', 'Лайков на 1000 просмотров', 'Обновлено']);  // the new ones come after them
  const col = title => head.indexOf(title);
  assert.deepEqual(anomaly.rows[1], before[1]);  // a channel the push lacks keeps its row untouched
  assert.deepEqual(cellsOf(anomaly, 4).slice(0, 13), before[3].map(shown));
  const both = cellsOf(anomaly, 3);
  assert.equal(both[col('Score')], 47);
  assert.equal(both[col('Подписчики')], 4720);
  assert.equal(anomaly.rows[2][col('Ссылка на канал')], link('both'));  // the link formula is written back as a formula
  assert.equal(both[col('Дата добавления')], '2026-09-25');  // the earlier first-seen day stays
  assert.equal(both[col('*')], '*');
  assert.equal(both[col('Белый список ЦА')], 'США');
  assert.equal(both[col('Heat')], 1.5);
  assert.equal(both[col('Разгон')] ?? '', '');
  assert.equal(both[col('Обновлено')], STAMP);
  assert.equal(both[col('Заметки')], '');
  const fresh = cellsOf(anomaly, 5);
  assert.equal(anomaly.rows[4][col('Ссылка на канал')], link('fresh'));
  assert.equal(fresh[col('Дата добавления')], '2026-10-10');
  assert.equal(fresh[col('Заметки')] ?? '', '');  // a new row leaves the people's column alone
  assert.equal(fresh[col('Обновлено')], STAMP);
  assert.equal(cellsOf(anomaly, 2)[col('Обновлено')] ?? '', '');  // a row the push did not bring shows no new stamp
  assert.equal(anomaly.rows.length, 5);
  assert.deepEqual(lists.rows, keepBefore);
  assert.deepEqual(ss.getSheets().map(sheet => sheet.getName()), ['Аномалии 1', 'Списки']);
  assert.equal(anomaly.widths[col('Heat') + 1], 56);  // only the new columns get widths
  assert.equal(anomaly.widths[col('Score') + 1], undefined);
  assert.ok(anomaly.bold.includes(`1,${col('Heat') + 1}`));
  assert.ok(!anomaly.writes.some(w => w.row > 1 && w.row <= 4 && w.col <= col('Заметки') + 1 && col('Заметки') + 1 < w.col + w.cols),
    'the people\'s column of a row the sheet had is never written');
  assert.deepEqual(ss.locks, ['wait 120000', 'release']);
});

test('a fresh database adds its channels and leaves the history whole', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  const before = anomaly.rows.map(row => row.slice());
  const older = {key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [], rows: [OLD_HEAD,  // an older finder: "replace", no keys
    [5, '', link('fresh'), 1500, 10, 2, 300, 'fresh mix', '2026-10-01', '', 'поиск', '2026-10-10']]};
  assert.equal(post(ss, {sheets: [older]}), 'ok 1');
  assert.equal(anomaly.rows.length, 5);
  before.slice(1).forEach((row, i) => assert.deepEqual(anomaly.rows[i + 1].slice(0, row.length), row));
  assert.equal(anomaly.rows[4][2], link('fresh'));
});

test('a first-seen day only moves earlier, and a flag the finder knows to be off is cleared', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  post(ss, {sheets: [anomalyPush([
    newRow('both', 9, 1000, '2026-09-15', {'Белый список ЦА': ''}),  // known earlier by this computer; no star, no tag now
    newRow('kept', 12, 3000, '2026-10-10')])]});                      // a later day never overwrites
  const head = anomaly.rows[0].map(shown);
  const both = cellsOf(anomaly, 3);
  assert.equal(both[head.indexOf('Дата добавления')], '2026-09-15');
  assert.equal(both[head.indexOf('*')], '');
  assert.equal(both[head.indexOf('Белый список ЦА')], '');
  assert.equal(cellsOf(anomaly, 2)[head.indexOf('Дата добавления')], '2026-09-20');
  assert.equal(cellsOf(anomaly, 2)[head.indexOf('Заметки')], 'смотрю');
  // an older finder sends no "clear": its empty cells erase nothing
  post(ss, {sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [], rows: [OLD_HEAD,
    [9, '', link('third'), 2000, 70, 9, 500, 'third mix', '2026-08-30', '', link('parent'), '2026-09-28']]}]});
  assert.equal(cellsOf(anomaly, 4)[head.indexOf('Белый список ЦА')], 'Германия');
});

test('the same push twice changes nothing the second time', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  const body = {sheets: [anomalyPush([newRow('both', 47, 4720, '2026-10-10'), newRow('fresh', 18.1, 2500, '2026-10-10')])]};
  post(ss, body);
  const once = anomaly.rows.map(row => row.map(shown));
  anomaly.writes = [];
  assert.equal(post(ss, body), 'ok 0');
  assert.deepEqual(anomaly.rows.map(row => row.map(shown)), once);
  assert.deepEqual(anomaly.writes, []);
});

test('changed rows are written in blocks, and cells a block keeps are written back as they were', () => {
  const head = ['Ссылка на канал', 'Score', 'Название топ-видео', 'Найден через'];
  const rows = [head];
  for (let i = 0; i < 300; i++) rows.push([link('c' + i), i, i === 7 ? new String('=1+1 mix') : '007 title', link('parent' + i)]);
  const anomaly = makeSheet('Аномалии 2', 12, rows, 400);
  const ss = makeSpreadsheet([anomaly]);
  const push = rows.slice(1).map((r, i) => [link('c' + i), i + 1000, '', '']);  // new scores; titles and sources unknown
  assert.equal(post(ss, {sheets: [{key: 'anomalies_2', name: 'Аномалии 2', mode: 'merge', widths: [], keys: ['Ссылка на канал'], rows: [head, ...push]}]}), 'ok 1');
  assert.ok(anomaly.writes.length <= 4, `${anomaly.writes.length} writes`);
  assert.equal(shown(anomaly.rows[8][1]), 1007);
  assert.ok(anomaly.rows[8][2] instanceof String && anomaly.rows[8][2].toString() === '=1+1 mix');  // text stays text
  assert.ok(anomaly.rows[1][2] instanceof String && anomaly.rows[1][2].toString() === '007 title');
  assert.equal(anomaly.rows[1][3], link('parent0'));  // a formula stays a formula
});

test('phrases merge by run and phrase; a row the push repeats is added once', () => {
  const head = ['Дата поиска', 'Фраза', 'Дата добавления', 'Найдено видео'];
  const phrases = makeSheet('Фразы', 20, [head, ['2026-10-09 22.46', 'lofi', '2026-10-01', 40], ['2026-10-09 22.46', 'jazz', '2026-10-02', 30]]);
  const ss = makeSpreadsheet([phrases]);
  post(ss, {sheets: [{key: 'phrases', name: 'Фразы', mode: 'replace', widths: [17, 25, 14, 15], rows: [head,
    ['2026-10-10 17.29', 'lofi', '2026-10-10', 41], ['2026-10-10 17.29', 'lofi', '2026-10-10', 41],
    ['2026-10-09 22.46', 'jazz', '2026-10-10', 31]]}]});  // no "keys": an older finder; ROW_KEYS names them
  assert.deepEqual(phrases.rows.map(row => row.map(shown)), [head, ['2026-10-09 22.46', 'lofi', '2026-10-01', 40],
    ['2026-10-09 22.46', 'jazz', '2026-10-02', 31], ['2026-10-10 17.29', 'lofi', '2026-10-01', 41]]);  // the phrase's earliest day
});

test('a push named only by its tab name is matched by the key columns its titles hold, never by its first column', () => {
  const head = ['Дата поиска', 'Фраза', 'Найдено видео'];
  const phrases = makeSheet('Фразы', 20, [head, ['2026-10-08 10.00', 'lofi', 40], ['2026-10-08 10.00', 'jazz', 30]]);
  const single = makeSheet('Аномалии', 21, [['Score', 'Ссылка на канал'], [12.5, link('alpha')]]);
  const ss = makeSpreadsheet([phrases, single]);
  post(ss, {sheets: [
    {name: 'Фразы', mode: 'replace', widths: [], rows: [head, ['2026-10-08 10.00', 'lofi', 41], ['2026-10-08 18.00', 'lofi', 5]]},
    {name: 'Аномалии', mode: 'replace', widths: [], rows: [['Score', 'Ссылка на канал'], [12.5, link('gamma')]]}]});
  assert.deepEqual(phrases.rows.map(row => row.map(shown)), [head, ['2026-10-08 10.00', 'lofi', 41], ['2026-10-08 10.00', 'jazz', 30],
    ['2026-10-08 18.00', 'lofi', 5]]);
  assert.deepEqual(single.rows.map(row => row.map(shown)), [['Score', 'Ссылка на канал'], [12.5, 'https://www.youtube.com/@alpha'],
    [12.5, 'https://www.youtube.com/@gamma']]);
});

test('a push without key columns, or with a title twice, changes nothing', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  const before = anomaly.rows.map(row => row.slice());
  assert.equal(post(ss, {sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [10, 20],
    rows: [['Date', 'Channel'], ['today', 'new']]}]}), 'ok 0');
  assert.equal(post(ss, {sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'merge', widths: [], keys: ['Ссылка на канал'],
    rows: [['Ссылка на канал', 'Score', 'Score'], [link('both'), 7, 8]]}]}), 'ok 0');
  assert.deepEqual(anomaly.rows, before);
});

test('an empty or missing tab gets the push as it is, the grid grown to hold it', () => {
  const blank = makeSheet('Подсказки', 30, []);
  const ss = makeSpreadsheet([blank]);
  const rows = [['Подсказка', 'Дата добавления'], ['outlawmusic', '2026-10-10']];
  const phraseHead = Array.from({length: 31}, (_, i) => (i === 0 ? 'Дата поиска' : i === 1 ? 'Фраза' : 'c' + i));
  const phraseRows = Array.from({length: 1200}, (_, r) => phraseHead.map((_, i) => (i === 1 ? 'p' + r : i === 0 ? '2026-10-10 17.29' : r)));
  assert.equal(post(ss, {sheets: [
    {key: 'suggest', name: 'Подсказки', mode: 'merge', widths: [32, 14], keys: ['Подсказка'], rows},
    {key: 'anomalies_2', name: 'Аномалии 2', mode: 'merge', widths: NEW_WIDTHS, keys: ['Ссылка на канал'],
      rows: [NEW_HEAD, newRow('fresh', 18.1, 2500, '2026-10-10')]},
    {key: 'phrases', name: 'Фразы', mode: 'merge', widths: [], keys: ['Дата поиска', 'Фраза'], rows: [phraseHead, ...phraseRows]}]}), 'ok 3');
  assert.deepEqual(blank.rows, [[...rows[0], 'Обновлено'], [...rows[1], STAMP]]);
  assert.equal(blank.frozenRows, 1);
  assert.deepEqual(ss.getSheetByName('Аномалии 2').rows, [[...NEW_HEAD, 'Обновлено'], [...newRow('fresh', 18.1, 2500, '2026-10-10'), STAMP]]);
  const phrases = ss.getSheetByName('Фразы');
  assert.equal(phrases.rows.length, 1201);
  assert.ok(phrases.maxCols >= 31 && phrases.maxRows >= 1201);
});

test('a tab grows to hold new columns and rows', () => {
  const anomaly = makeSheet('Аномалии 1', 10, [OLD_HEAD, [12, '', link('kept'), 3000, 50, 5, 1200, 'kept mix', '2026-09-01', 'США', 'поиск', '2026-09-20']], 2, 12);
  const ss = makeSpreadsheet([anomaly]);
  post(ss, {sheets: [anomalyPush([newRow('a', 1, 1000, '2026-10-10'), newRow('b', 2, 1000, '2026-10-10')])]});
  assert.equal(anomaly.maxCols, 21);
  assert.equal(anomaly.maxRows, 4);
  assert.equal(anomaly.rows.length, 4);
});

test('a date the sheet turned into a date counts as unchanged, so an unchanged row is not written', () => {
  const anomaly = oldAnomalies();
  anomaly.rows[2][8] = new Date('2026-09-24T00:00:00Z');  // "Дата топ-видео" of @both as the sheet holds it
  const ss = makeSpreadsheet([anomaly], 'UTC');
  const same = [9, '*', link('both'), 1000, 30, 4, 800, 'both mix', '2026-09-24', '', 'поиск', '2026-10-10'];  // as an older finder pushes it
  const body = () => ({sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [], rows: [OLD_HEAD, same]}]});
  post(ss, body());  // the first push adds the column "Обновлено"
  anomaly.writes = [];
  assert.equal(post(ss, body()), 'ok 0');
  assert.deepEqual(anomaly.writes, []);
  same[3] = 1100;
  assert.equal(post(ss, body()), 'ok 1');
  assert.equal(shown(anomaly.rows[2][3]), 1100);
  assert.equal(shown(anomaly.rows[2][11]), '2026-09-25');
});

test('a failure is answered as text with its reason, and the lock is released', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  anomaly.getLastColumn = () => { throw new Error('Service Spreadsheets timed out'); };
  assert.equal(post(ss, {sheets: [anomalyPush([newRow('fresh', 1, 1000, '2026-10-10')])]}), 'error Service Spreadsheets timed out');
  assert.deepEqual(ss.locks, ['wait 120000', 'release']);
});

test('the probe answers merge 1 and touches nothing; a wrong token is refused', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  const before = anomaly.rows.map(row => row.slice());
  assert.equal(post(ss, {probe: true}), 'merge 1');
  assert.deepEqual(anomaly.rows, before);
  assert.equal(ss.locks.length, 0);
  const vm2 = vm.createContext({ContentService: {createTextOutput: content => ({getContent: () => String(content)})}});
  vm.runInContext(source, vm2);
  assert.equal(vm2.doPost({postData: {contents: JSON.stringify({token: 'wrong', probe: true})}}).getContent(), 'forbidden');
});

test('a key the sheet turned into another type still matches its row', () => {
  const head = ['Подсказка', 'Дата добавления', 'Аномальных каналов'];
  const suggest = makeSheet('Подсказки', 40, [[...head, 'Обновлено'], [true, '2026-10-01', 3, '2026-10-01 10:00']]);  // the tag "true" as Sheets keeps it
  const ss = makeSpreadsheet([suggest]);
  post(ss, {sheets: [{key: 'suggest', name: 'Подсказки', mode: 'merge', widths: [], keys: ['Подсказка'], rows: [head, ['true', '2026-10-10', 5]]}]});
  assert.equal(suggest.rows.length, 2);
  assert.deepEqual(suggest.rows[1].map(shown).map(v => (typeof v === 'boolean' ? String(v) : v)), ['true', '2026-10-01', 5, STAMP]);
});

test('a Plain text cell a push leaves alone keeps its text, with no apostrophe added', () => {
  const anomaly = oldAnomalies();
  anomaly.formats[12] = '@';  // people set Plain text on "Дата добавления"
  anomaly.formats[11] = '@';  // and on "Найден через"
  const ss = makeSpreadsheet([anomaly]);
  for (let day = 1; day <= 3; day++) {
    post(ss, {sheets: [anomalyPush([newRow('both', 40 + day, 1000 + day, '2026-10-10', {'Найден через': ''})])]});
  }
  const head = anomaly.rows[0].map(shown);
  assert.equal(shown(anomaly.rows[2][head.indexOf('Дата добавления')]), '2026-09-25');
  assert.equal(shown(anomaly.rows[2][head.indexOf('Найден через')]), 'поиск');
  assert.equal(shown(anomaly.rows[2][head.indexOf('Score')]), 43);
});

test('a cell that already shows the pushed value is not written again, so text people fixed stays text', () => {
  const anomaly = oldAnomalies();
  anomaly.rows[2][7] = new String('1/2');  // a title people kept as text ('1/2)
  const ss = makeSpreadsheet([anomaly]);
  post(ss, {sheets: [anomalyPush([newRow('both', 47, 4720, '2026-10-10', {'Название топ-видео': '1/2'})])]});
  assert.ok(anomaly.rows[2][7] instanceof String && anomaly.rows[2][7].toString() === '1/2');
  assert.equal(shown(anomaly.rows[2][0]), 47);
});

test('stand-in rows of phrases a run did not search are not taken into «Фразы»', () => {
  const head = ['Дата поиска', 'Фраза', 'Дата добавления', 'Найдено видео', 'Поисков в запуске'];
  const phrases = makeSheet('Фразы', 20, [head, ['2026-10-09 22.46', 'lofi', '2026-10-01', 40, 1]]);
  const ss = makeSpreadsheet([phrases]);
  post(ss, {sheets: [{name: 'Фразы', mode: 'replace', widths: [], rows: [head,  // an older finder pushes its stand-ins too
    ['2026-10-10 17.29', 'lofi', '2026-10-01', 41, 1], ['2026-10-10 17.29', 'jazz', '2026-10-02', '', 0]]}]});
  assert.deepEqual(phrases.rows.map(row => row.map(shown)), [head, ['2026-10-09 22.46', 'lofi', '2026-10-01', 40, 1],
    ['2026-10-10 17.29', 'lofi', '2026-10-01', 41, 1]]);
});

test('a channel that moves to another tab keeps the earliest first-seen day of all the anomaly tabs', () => {
  const young = makeSheet('Аномалии 1', 10, [OLD_HEAD, [12, '', link('mover'), 3000, 85, 5, 1200, 'mix', '2026-09-01', '', 'поиск', '2026-10-02']]);
  const old = makeSheet('Аномалии 3', 12, []);
  const ss = makeSpreadsheet([young, old]);
  post(ss, {sheets: [{key: 'anomalies_3', name: 'Аномалии 3', mode: 'merge', widths: NEW_WIDTHS, keys: ['Ссылка на канал'],
    rows: [NEW_HEAD, newRow('mover', 4, 3100, '2026-10-10')]}]});
  assert.equal(shown(old.rows[1][NEW_HEAD.indexOf('Дата добавления')]), '2026-10-02');
});

test('a key the sheet keeps as a number still matches the pushed text', () => {
  const head = ['Подсказка', 'Дата добавления', 'Аномальных каналов'];
  const suggest = makeSheet('Подсказки', 40, [[...head, 'Обновлено'], [7, '2026-10-01', 3, '2026-10-01']]);  // the tag "007"
  const ss = makeSpreadsheet([suggest]);
  post(ss, {sheets: [{key: 'suggest', name: 'Подсказки', mode: 'merge', widths: [], keys: ['Подсказка'], rows: [head, ['007', '2026-10-10', 5]]}]});
  assert.equal(suggest.rows.length, 2);
  assert.equal(shown(suggest.rows[1][2]), 5);
});

test('new rows go right below the data, not below a formula people filled down their own column', () => {
  const rows = [[...OLD_HEAD, 'Подп. на видео'], [12, '', link('kept'), 3000, 50, 5, 1200, 'kept mix', '2026-09-01', 'США', 'поиск', '2026-09-20', '=D2/F2']];
  for (let r = 3; r <= 60; r++) rows.push([...Array(12).fill(''), `=IF(C${r}="","",D${r}/F${r})`]);
  const anomaly = makeSheet('Аномалии 1', 10, rows);
  const ss = makeSpreadsheet([anomaly]);
  post(ss, {sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [], rows: [OLD_HEAD,
    [5, '', link('fresh'), 1500, 10, 2, 300, 'fresh mix', '2026-10-01', '', 'поиск', '2026-10-10']]}]});
  assert.equal(anomaly.rows[2][2], link('fresh'));
  assert.equal(anomaly.rows[2][12], '=IF(C3="","",D3/F3)');  // people's formula stays and now counts the new channel
});

test('a row holding only people\'s note is not taken for a new channel', () => {
  const anomaly = oldAnomalies();
  anomaly.rows.push([...Array(12).fill(''), 'НЕ БРАТЬ: накрутка']);  // row 5: a note under the table
  const ss = makeSpreadsheet([anomaly]);
  post(ss, {sheets: [anomalyPush([newRow('fresh', 18.1, 2500, '2026-10-10')])]});
  assert.equal(shown(anomaly.rows[4][12]), 'НЕ БРАТЬ: накрутка');
  assert.equal(anomaly.rows[4][2] ?? '', '');
  assert.equal(anomaly.rows[5][2], link('fresh'));
});

test('keys that differ in case, sign or decimal comma stay two rows', () => {
  const head = ['Дата поиска', 'Фраза', 'Дата добавления', 'Найдено видео'];
  const phrases = makeSheet('Фразы', 20, [head, ['2026-10-09 22.46', 'Lofi', '2026-10-01', 40], ['2026-10-09 22.46', new String('+7'), '2026-10-01', 9]]);
  const ss = makeSpreadsheet([phrases]);
  post(ss, {sheets: [{key: 'phrases', name: 'Фразы', mode: 'merge', widths: [], keys: ['Дата поиска', 'Фраза'], rows: [head,
    ['2026-10-09 22.46', 'lofi', '2026-10-05', 41], ['2026-10-09 22.46', 7, '2026-10-05', 3], ['2026-10-09 22.46', "'+7", '2026-10-01', 10],
    ['2026-10-09 22.46', '1,5', '2026-10-05', 1], ['2026-10-09 22.46', '1.5', '2026-10-05', 2]]}]});
  assert.deepEqual(phrases.rows.map(row => row.map(shown)), [head, ['2026-10-09 22.46', 'Lofi', '2026-10-01', 40],
    ['2026-10-09 22.46', '+7', '2026-10-01', 10], ['2026-10-09 22.46', 'lofi', '2026-10-05', 41],
    ['2026-10-09 22.46', 7, '2026-10-05', 3], ['2026-10-09 22.46', '1,5', '2026-10-05', 1], ['2026-10-09 22.46', '1.5', '2026-10-05', 2]]);
});

test('the probe names the newest run «Фразы» holds', () => {
  const head = ['Дата поиска', 'Фраза', 'Найдено видео'];
  const phrases = makeSheet('Фразы', 20, [head, ['2026-10-09 22.46', 'lofi', 40], ['2026-10-10 17.29', 'jazz', 3], ['', 'note', '']]);
  assert.equal(post(makeSpreadsheet([phrases]), {probe: true}), 'merge 1 2026-10-10 17.29');
  assert.equal(post(makeSpreadsheet([makeSheet('Фразы', 20, [head])]), {probe: true}), 'merge 1');
});

test('a renamed tab is still found by its key and merged', () => {
  const anomaly = oldAnomalies();
  const ss = makeSpreadsheet([anomaly]);
  const properties = new Map([['tab:anomalies_1', '10']]);
  anomaly.name = 'Мои аномалии';
  post(ss, {sheets: [anomalyPush([newRow('fresh', 18.1, 2500, '2026-10-10')])]}, properties);
  assert.equal(ss.getSheets().length, 1);
  assert.equal(anomaly.rows[4][2], link('fresh'));
});

console.log(`ok ${count}`);
