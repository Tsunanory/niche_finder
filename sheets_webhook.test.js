const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const FIXED_NOW = '2026-10-08T18:30:00.000Z';
const source = fs.readFileSync(__dirname + '/sheets_webhook.gs', 'utf8');

function makeSheet(name, id, rows = [], maxRows = 100, maxCols = 26) {
  // cellFormats: "row,col" -> pattern; notes: "row,col" -> text; events: what was done, in order. clear() and
  // clearFormat() keep the number formats, as Sheets does (that is how a date format outlived a layout).
  const sheet = {name, id, rows: rows.map(r => r.slice()), maxRows, maxCols, validations: {}, widths: {}, formats: {},
    cellFormats: {}, notes: {}, events: [], reads: [], writes: []};
  Object.assign(sheet, {
    getName() { return this.name; }, setName(name) {
      if (this.ss.getSheetByName(name) && this.ss.getSheetByName(name) !== this) throw Error('duplicate sheet name');
      this.name = name; return this;
    }, getSheetId() { return this.id; },
    getIndex() { return this.ss.sheets.indexOf(this) + 1; }, getMaxRows() { return this.maxRows; },
    getMaxColumns() { return this.maxCols; },
    insertRowsAfter(row, n) { this.events.push('insertRows'); this.maxRows += n; },
    insertColumnsAfter(col, n) { this.events.push('insertColumns'); this.maxCols += n; },
    getLastRow() { return this.rows.reduce((n, r, i) => r.some(v => v !== '' && v != null) ? i + 1 : n, 0); },
    getRange(row, col, rows = 1, cols = 1) { return makeRange(this, row, col, rows, cols); },
    getDataRange() {  // as Sheets: from A1 to the last row and column with content, at least A1
      const cols = this.rows.reduce((n, r) => Math.max(n, r.reduce((m, v, c) => v !== '' && v != null ? c + 1 : m, 0)), 0);
      return makeRange(this, 1, 1, Math.max(this.getLastRow(), 1), Math.max(cols, 1));
    },
    setColumnWidth(col, width) { this.widths[col] = width; }, setFrozenRows(rows) { this.frozenRows = rows; },
    clear() { this.events.push('clear'); this.rows = []; this.validations = {}; },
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
      return Array.from({length: rows}, (_, r) => Array.from({length: cols}, (_, c) => sheet.rows[row + r - 1]?.[col + c - 1] ?? ''));
    },
    getDisplayValues() { return this.getValues().map(line => line.map(v => String(v))); },
    setValues(values) {
      sheet.events.push('values');
      sheet.writes.push({row, col, rows: values.length, cols: values[0]?.length || 0});
      values.forEach((line, r) => { sheet.rows[row + r - 1] ||= []; line.forEach((value, c) => { sheet.rows[row + r - 1][col + c - 1] = value; }); });
      return this;
    },
    setDataValidation(value) {
      for (let r = row; r < row + rows; r++) for (let c = col; c < col + cols; c++) sheet.validations[`${r},${c}`] = value;
      return this;
    },
    setNumberFormat(value) {
      sheet.events.push('format');
      for (let c = col; c < col + cols; c++) sheet.formats[c] = value;
      eachCell(row, col, rows, cols, key => { sheet.cellFormats[key] = value; });
      return this;
    },
    clearFormat() { sheet.events.push('clearFormat'); return this; },
    clearNote() { eachCell(row, col, rows, cols, key => { delete sheet.notes[key]; }); return this; },
    setNotes(grid) {
      grid.forEach((line, r) => line.forEach((note, c) => { sheet.notes[`${row + r},${col + c}`] = note; }));
      return this;
    },
    setWrap(value) { sheet.wrapped = {row, col, rows, cols, value}; return this; }, setVerticalAlignment() { return this; },
    setFontWeight() { return this; }, setFontColor() { return this; }
  });
}

function eachCell(row, col, rows, cols, fn) {
  for (let r = row; r < row + rows; r++) for (let c = col; c < col + cols; c++) fn(`${r},${c}`);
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

function post(ss, body) {
  const properties = new Map();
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
    Utilities: {formatDate: (date, timezone, format) => {
      assert.equal(timezone, ss.timezone);
      assert.equal(format, 'yyyy-MM-dd');
      const parts = Object.fromEntries(new Intl.DateTimeFormat('en', {timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit'}).formatToParts(date).map(p => [p.type, p.value]));
      return `${parts.year}-${parts.month}-${parts.day}`;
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

test('sheet pushes replace one tab and keep the lists tab unchanged', () => {
  const lists = makeSheet('Списки', 11, [['Ключи', 'Дата добавления'], ['typed', '2026-10-09']]);
  const anomaly = makeSheet('Аномалии 1', 10, [['old'], ['old row']]);
  const ss = makeSpreadsheet([lists, anomaly]);
  const keepBefore = lists.rows.map(row => row.slice());

  const answer = post(ss, {sheets: [
    {key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [10, 20], rows: [['Date', 'Channel'], ['today', 'new']]},
    {key: 'lists', name: 'Списки', mode: 'keep', widths: [], rows: []}
  ]});

  assert.equal(answer, 'ok 1');
  assert.deepEqual(anomaly.rows, [['Date', 'Channel'], ['today', 'new']]);
  assert.deepEqual(lists.rows, keepBefore);
  assert.deepEqual(ss.getSheets().map(sheet => sheet.getName()), ['Аномалии 1', 'Списки']);
  assert.deepEqual([anomaly.widths[1], anomaly.widths[2]], [70, 140]);
});

const HEAD11 = ['Ключи', 'Дата добавления', 'Чёрный список ключей', 'Дата добавления', 'Чёрный список ЦА', 'Дата добавления', 'Белый список ЦА', 'Дата добавления', 'Чёрный список каналов', 'Дата добавления', 'Как пользоваться'];

test('the fake clearFormat keeps the number formats, as Sheets does', () => {
  const sheet = makeSheet('Аномалии 1', 10, [['old']], 5, 3);
  sheet.cellFormats['2,2'] = 'yyyy-mm-dd';
  sheet.getRange(1, 1, 5, 3).clearFormat();
  assert.equal(sheet.cellFormats['2,2'], 'yyyy-mm-dd');
});

test('formats replace an older layout\'s formats, every cell of the grid, before the values go in', () => {
  // an earlier layout: dates in all 5 columns (rows 2 to 15, and the header); the new one has 3 columns and 3 data rows
  const old = makeSheet('Аномалии 1', 10, [['old']], 30, 5);
  for (let r = 1; r <= 15; r++) for (let c = 1; c <= 5; c++) old.cellFormats[`${r},${c}`] = 'yyyy-mm-dd';
  const ss = makeSpreadsheet([old]);
  const rows = [['Score', 'Подписчики', 'Ссылка'], [1.5, 4720, '=HYPERLINK("https://x.y")'], [2.5, 90071, 'поиск'], [3.5, 5, 'поиск']];

  const answer = post(ss, {sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [10, 10, 10], rows,
    formats: ['0.0', '#,##0', 'General'], notes: ['n1', 'n2', 'n3']}]});

  assert.equal(answer, 'ok 1');
  assert.deepEqual(old.rows, rows);
  assert.deepEqual([1, 2, 3].map(c => old.cellFormats[`1,${c}`]), ['@', '@', '@']);  // the header is text
  for (const r of [2, 3, 4, 15, 30]) {  // data rows, and below the data down to the end of the grid
    assert.equal(old.cellFormats[`${r},1`], '0.0');
    assert.equal(old.cellFormats[`${r},2`], '#,##0');
    assert.equal(old.cellFormats[`${r},3`], 'General');  // set by hand: clearFormat does not take the old date format away
  }
  for (const r of [1, 2, 15, 30]) for (const c of [4, 5]) assert.equal(old.cellFormats[`${r},${c}`], 'General');  // beyond the columns
  for (let r = 1; r <= 30; r++) for (let c = 1; c <= 5; c++) assert.notEqual(old.cellFormats[`${r},${c}`], 'yyyy-mm-dd');
  assert.ok(old.events.indexOf('clearFormat') < old.events.indexOf('format'));
  assert.ok(old.events.lastIndexOf('format') < old.events.indexOf('values'), 'the formats are set before the values');
  assert.deepEqual([1, 2, 3].map(c => old.notes[`1,${c}`]), ['n1', 'n2', 'n3']);
  assert.equal(old.notes['2,1'], undefined);
});

test('a column\'s format follows its pattern in the body, whatever its place', () => {
  const sheet = makeSheet('Фразы', 10, [], 10, 4);
  const ss = makeSpreadsheet([sheet]);
  post(ss, {sheets: [{key: 'phrases', name: 'Фразы', mode: 'replace', widths: [5, 5, 5], rows: [['a', 'b', 'c'], [1, 2, 3]],
    formats: ['0%', '@', '0.00']}]});
  assert.deepEqual([1, 2, 3].map(c => sheet.cellFormats[`2,${c}`]), ['0%', '@', '0.00']);
  post(ss, {sheets: [{key: 'phrases', name: 'Фразы', mode: 'replace', widths: [5, 5, 5], rows: [['b', 'c', 'a'], [2, 3, 1]],
    formats: ['@', '0.00', '0%']}]});
  assert.deepEqual([1, 2, 3].map(c => sheet.cellFormats[`2,${c}`]), ['@', '0.00', '0%']);
});

test('the grid is widened when the write does not fit', () => {
  const sheet = makeSheet('Фразы', 10, [], 3, 2);
  const ss = makeSpreadsheet([sheet]);
  const rows = [['a', 'b', 'c', 'd'], [1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4]];
  post(ss, {sheets: [{key: 'phrases', name: 'Фразы', mode: 'replace', widths: [5, 5, 5, 5], rows, formats: ['0', '0', '0', '0'], notes: ['', '', '', '']}]});
  assert.deepEqual([sheet.maxRows, sheet.maxCols], [5, 4]);
  assert.deepEqual(sheet.rows, rows);
  assert.equal(sheet.cellFormats['5,4'], '0');
});

test('a body without formats and notes is written as before: no format is touched', () => {
  const sheet = makeSheet('Аномалии 1', 10, [['old']], 10, 5);
  sheet.cellFormats['2,2'] = 'yyyy-mm-dd';
  const ss = makeSpreadsheet([sheet]);
  assert.equal(post(ss, {sheets: [{key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [5, 5], rows: [['h1', 'h2'], [1, 2]]}]}), 'ok 1');
  assert.deepEqual(sheet.rows, [['h1', 'h2'], [1, 2]]);
  assert.equal(sheet.cellFormats['2,2'], 'yyyy-mm-dd');
  assert.ok(!sheet.events.includes('clearFormat') && !sheet.events.includes('format'));
  assert.deepEqual(sheet.notes, {});
});

test('formats or notes that do not match the columns are refused before anything is touched', () => {
  const sheet = makeSheet('Аномалии 1', 10, [['old'], ['old row']]);
  const other = makeSheet('Фразы', 11, [['old']]);
  const ss = makeSpreadsheet([sheet, other]);
  const answer = post(ss, {sheets: [
    {key: 'phrases', name: 'Фразы', mode: 'replace', widths: [5], rows: [['h'], [1]], formats: ['0']},
    {key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [5, 5], rows: [['h1', 'h2'], [1, 2]], formats: ['0']},
    {key: 'suggest', name: 'Подсказки', mode: 'replace', widths: [5, 5], rows: [['h1', 'h2'], [1, 2]], notes: ['a']}]});
  assert.equal(answer, 'columns anomalies_1,suggest');
  assert.deepEqual(sheet.rows, [['old'], ['old row']]);
  assert.deepEqual(other.rows, [['old']]);  // the good tab waits too: the push is all or nothing
  assert.deepEqual([sheet.events, other.events, ss.getSheets().length], [[], [], 2]);
});

test('the lists tab gets notes on its header row and nothing else changes', () => {
  const rows = [HEAD11, ['# comment', '2024-01-02', 'x', '', '', '', '', '', '', '', 'hint']];
  const lists = makeSheet('Списки', 1, rows);
  const anomaly = makeSheet('Аномалии 1', 2, [['old']]);
  const ss = makeSpreadsheet([lists, anomaly]);
  const before = lists.rows.map(row => row.slice());
  const notes = HEAD11.map((_, i) => 'note ' + i);

  assert.equal(post(ss, {sheets: [
    {key: 'anomalies_1', name: 'Аномалии 1', mode: 'replace', widths: [5], rows: [['h'], [1]], formats: ['0'], notes: ['n']},
    {key: 'lists', name: 'Списки', mode: 'keep', notes}]}), 'ok 1');

  assert.deepEqual(lists.rows, before);
  assert.deepEqual(lists.events, []);  // not cleared, not written
  assert.deepEqual(HEAD11.map((_, i) => lists.notes[`1,${i + 1}`]), notes);
  assert.equal(lists.notes['2,1'], undefined);
  assert.deepEqual(ss.getSheets().map(s => s.getName()), ['Аномалии 1', 'Списки']);
});

test('notes on a lists tab of another layout, or of the wrong count, are skipped', () => {
  const unknown = makeSheet('Списки', 1, [['Other', 'headers'], ['keep', 'as-is']]);
  const ss = makeSpreadsheet([unknown]);
  post(ss, {sheets: [{key: 'lists', name: 'Списки', mode: 'keep', notes: HEAD11.map(() => 'n')}]});
  assert.deepEqual(unknown.notes, {});
  const dated = makeSheet('Списки', 2, [HEAD11]);
  post(makeSpreadsheet([dated]), {sheets: [{key: 'lists', name: 'Списки', mode: 'keep', notes: ['only one']}]});
  assert.deepEqual(dated.notes, {});
  const none = makeSpreadsheet([makeSheet('Аномалии 1', 3)]);  // no lists tab: nothing is made
  post(none, {sheets: [{key: 'lists', name: 'Списки', mode: 'keep', notes: HEAD11.map(() => 'n')}]});
  assert.deepEqual(none.getSheets().map(s => s.getName()), ['Аномалии 1']);
});

test('a help tab is wrapped', () => {
  const ss = makeSpreadsheet([]);
  post(ss, {sheets: [{key: 'help', name: 'Справка', mode: 'replace', widths: [5, 5], rows: [['a', 'b'], ['long text', 'more']], formats: ['@', '@'], notes: ['', ''], wrap: true}]});
  const help = ss.getSheetByName('Справка');
  assert.deepEqual(help.wrapped, {row: 1, col: 1, rows: 2, cols: 2, value: true});
  assert.equal(help.cellFormats['2,1'], '@');
});

test('read answers the shown text of every row of the tabs asked for, leaves out a missing tab, and writes nothing', () => {
  const all = makeSheet('Все каналы', 7, [['Score', 'Ссылка на канал'], [12.5, '=HYPERLINK("x")'], ['', '']]);
  const anomalies = makeSheet('Аномалии 2', 8, [['Score', 'Ссылка на канал'], [3, 'https://www.youtube.com/@a']]);
  const empty = makeSheet('Фразы', 9, []);
  const ss = makeSpreadsheet([all, anomalies, empty]);
  const answer = JSON.parse(post(ss, {read: [{key: 'all', name: 'Все каналы'}, {key: 'anomalies_2', name: 'Аномалии 2'},
    {key: 'phrases', name: 'Фразы'}, {key: 'help', name: 'Справка'}]}));
  assert.deepEqual(answer, {all: [['Score', 'Ссылка на канал'], ['12.5', '=HYPERLINK("x")']],
    anomalies_2: [['Score', 'Ссылка на канал'], ['3', 'https://www.youtube.com/@a']], phrases: [['']]});
  assert.deepEqual(ss.getSheets().map(s => s.getName()), ['Все каналы', 'Аномалии 2', 'Фразы']);  // no tab made
  assert.deepEqual([all, anomalies, empty].map(s => s.writes.length + s.events.length), [0, 0, 0]);
});

console.log(`ok ${count}`);
