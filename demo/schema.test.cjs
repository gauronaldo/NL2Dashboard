const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const html = readFileSync(join(__dirname, 'index.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

function demo(stored = {}) {
  const elements = new Map();
  const storage = new Map([['luma-ui-demo-v1', JSON.stringify(stored)]]);
  const document = {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, {
        classList: { toggle() {}, add() {}, remove() {} },
        style: { setProperty() {} }, setAttribute() {}, innerHTML: '',
      });
      return elements.get(id);
    },
    querySelectorAll: () => [],
    querySelector: selector => selector === '.divider' ? document.getElementById('divider') : null,
    addEventListener() {},
  };
  const context = vm.createContext({
    document, innerWidth: 1440, setTimeout, clearTimeout,
    localStorage: { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) },
  });
  vm.runInContext(script, context);
  vm.runInContext("state.connection={host:'demo',port:'5432',database:'sample'};state.view='schema';state.schemaEdit=true;", context);
  return {
    run: code => vm.runInContext(code, context),
    request: text => vm.runInContext(`send(${JSON.stringify(text)},'schema')`, context),
    snapshot: () => JSON.parse(vm.runInContext('JSON.stringify(state)', context)),
    stored: () => JSON.parse(storage.get('luma-ui-demo-v1')),
    markup: () => elements.get('workspace').innerHTML,
  };
}

test('renames update the graph, metric, version and persisted schema', () => {
  const app = demo();
  app.request('Đổi tên trường gross_amount thành revenue trong bảng orders');
  const state = app.snapshot();
  assert.equal(state.schema.metric, 'SUM(orders.revenue)');
  assert.equal(state.schema.version, 2);
  assert.match(app.markup(), /title="revenue"/);
  assert.doesNotMatch(app.markup(), /title="gross_amount"/);
  assert.equal(app.stored().schema.metric, 'SUM(orders.revenue)');
  const reloaded = demo(app.stored());
  reloaded.run('render()');
  assert.match(reloaded.markup(), /title="revenue"/);
});

test('adding, changing type and removing fields works across turns', () => {
  const app = demo();
  app.request('Bổ sung trường email kiểu varchar(255) vào bảng customers');
  assert.match(app.markup(), /title="email"/);
  assert.match(app.markup(), /varchar\(255\)/);
  app.request('Đổi kiểu dữ liệu customers.email thành text');
  assert.equal(app.snapshot().schema.tables[0].cols.at(-1).type, 'text');
  app.request('Xóa trường email khỏi bảng customers');
  assert.doesNotMatch(app.markup(), /title="email"/);
  assert.equal(app.snapshot().schema.version, 4);
});

test('compound requests resolve renamed fields and use stable metric references', () => {
  const app = demo();
  app.request('Đổi tên orders.gross_amount thành revenue và đổi tên orders.discount_amount thành rebate; Doanh thu phải trừ chiết khấu');
  assert.equal(app.snapshot().schema.metric, 'SUM(orders.revenue - orders.rebate)');
  assert.equal(app.snapshot().schema.version, 2);
  app.request('Đổi tên trường rebate trong bảng orders thành discount');
  assert.equal(app.snapshot().schema.metric, 'SUM(orders.revenue - orders.discount)');
  app.request('Doanh thu trước chiết khấu');
  assert.equal(app.snapshot().schema.metric, 'SUM(orders.revenue)');
});

test('renaming a foreign key keeps lineage and relationship counts correct', () => {
  const app = demo();
  app.request('Đổi tên orders.customer_id thành buyer_id');
  assert.match(app.markup(), /customers\.customer_id một-nhiều orders\.buyer_id/);
  assert.equal(app.snapshot().schema.relations.length, 2);
});

test('ambiguous, duplicate, unknown and unsafe edits leave approval and schema intact', () => {
  const app = demo();
  app.run('state.approved=true');
  const before = app.snapshot().schema;
  for (const text of [
    'Đổi tên customer_id thành id',
    'Đổi tên orders.gross_amount thành discount_amount',
    'Thêm trường email vào bảng missing',
    'Xóa trường orders.customer_id',
    'Xóa trường orders.gross_amount',
    'Đổi kiểu orders.gross_amount thành text',
    'Đổi tên orders.gross_amount thành <img onerror=alert(1)>',
    'Tự tạo mọi bảng từ database thật',
    'Doanh thu theo khu vực trước đây',
  ]) {
    app.request(text);
    assert.deepEqual(app.snapshot().schema, before, text);
    assert.equal(app.snapshot().approved, true, text);
    assert.match(app.run('schemaMessages.at(-1).text'), /Schema chưa thay đổi/);
  }
});

test('compound requests are atomic when a later edit fails', () => {
  const app = demo();
  const before = app.snapshot().schema;
  app.request('Thêm trường email vào bảng customers; Xóa trường orders.customer_id');
  assert.deepEqual(app.snapshot().schema, before);
});

test('legacy browser state migrates without losing metric definitions or notes', () => {
  const app = demo({ schema: { metric: 'SUM(orders.gross_amount - orders.discount_amount)', version: 8, notes: ['Giữ định nghĩa'] } });
  app.request('Đổi tên orders.gross_amount thành total');
  assert.equal(app.snapshot().schema.metric, 'SUM(orders.total - orders.discount_amount)');
  assert.deepEqual(app.snapshot().schema.notes, ['Giữ định nghĩa']);
  assert.equal(app.snapshot().schema.version, 9);
});

test('schema changes require approval and refresh affected dashboard previews only', () => {
  const app = demo();
  app.run("state.approved=true;state.sessions=[{db:dbKey(),dashboard:{net:false,approved:true,version:1}},{db:'other',dashboard:{net:false,approved:true,version:1}}]");
  app.request('Doanh thu phải trừ chiết khấu');
  const state = app.snapshot();
  assert.equal(state.approved, false);
  assert.deepEqual(state.sessions[0].dashboard, { net: true, approved: false, version: 2 });
  assert.deepEqual(state.sessions[1].dashboard, { net: false, approved: true, version: 1 });
});

test('notes remain explicit and Unicode field names render safely in SQL and the graph', () => {
  const app = demo();
  app.request('Thêm ghi chú: Chỉ tính đơn đã thanh toán');
  assert.deepEqual(app.snapshot().schema.notes, ['Chỉ tính đơn đã thanh toán']);
  app.request('Đổi tên orders.gross_amount thành “Doanh thu”');
  assert.equal(app.snapshot().schema.metric, 'SUM(orders."Doanh thu")');
  assert.match(app.markup(), /SUM\(orders\.&quot;Doanh thu&quot;\)/);
});

test('graph height grows with added fields', () => {
  const app = demo();
  for (let i = 0; i < 10; i++) app.request(`Thêm trường extra_${i} kiểu numeric vào bảng orders`);
  assert.equal(app.snapshot().schema.tables[1].cols.length, 15);
  assert.match(app.run('schemaMap()'), /height:717px/);
});
