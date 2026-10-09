const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const TOKEN = 'PASTE_THE_VALUE_OF_SHEETS_WEBHOOK_TOKEN';
const source = fs.readFileSync(__dirname + '/sheets_webhook.gs', 'utf8');

function makeSheet(name, id, rows = [], maxRows = 100) {
  const sheet = {name, id, rows: rows.map(r => r.slice()), maxRows, validations: {}, widths: {}, formats: {}};
  Object.assign(sheet, {
    getName() { return this.name; }, setName(name) { this.name = name; return this; }, getSheetId() { return this.id; },
    getIndex() { return this.ss.sheets.indexOf(this) + 1; }, getMaxRows() { return this.maxRows; },
    getLastRow() { return this.rows.reduce((n, r, i) => r.some(v => v !== '' && v != null) ? i + 1 : n, 0); },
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
    getValues() { return Array.from({length: rows}, (_, r) => Array.from({length: cols}, (_, c) => sheet.rows[row + r - 1]?.[col + c - 1] ?? '')); },
    setValues(values) {
      values.forEach((line, r) => { sheet.rows[row + r - 1] ||= []; line.forEach((value, c) => { sheet.rows[row + r - 1][col + c - 1] = value; }); });
      return this;
    },
    setDataValidation(value) {
      for (let r = row; r < row + rows; r++) for (let c = col; c < col + cols; c++) sheet.validations[`${r},${c}`] = value;
      return this;
    },
    setNumberFormat(value) { for (let c = col; c < col + cols; c++) sheet.formats[c] = value; return this; },
    setFontWeight() { return this; }, setFontColor() { return this; }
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

function post(ss, body) {
  const properties = new Map();
  const context = vm.createContext({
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

console.log(`ok ${count}`);
