const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const source = fs.readFileSync('taj_core/checklist/page/checklist_user/checklist_user.js', 'utf8');
const context = {
  console,
  frappe: {
    pages: { 'checklist-user': {} },
  },
};
vm.createContext(context);
vm.runInContext(source, context);

const pageHooks = context.frappe.pages['checklist-user'];
assert.strictEqual(typeof pageHooks.on_page_show, 'function', 'checklist-user must process route options every time the cached page is shown');

let calls = 0;
const wrapper = {
  checklist_user_page: {
    on_page_show() {
      calls += 1;
    },
  },
};
pageHooks.on_page_show(wrapper);
assert.strictEqual(calls, 1, 'on_page_show must delegate to the existing ChecklistUserPage instance');

console.log('Checklist User direct-open lifecycle tests: PASS');

async function testCardRequestsAndPendingAnswers() {
  const Page = vm.runInContext('ChecklistUserPage', context);
  const calls = [];
  context.frappe.call = async (options) => {
    calls.push(options);
    return { message: { name: options.args.docname } };
  };
  const page = Object.assign(Object.create(Page.prototype), {
    doc: { name: 'CK-original' },
    pending_changes: { row: { answer: 'Yes' } },
    history_date_control: { get_value: () => '2026-12-13' },
    last_save_promise: Promise.resolve(),
    last_save_failed: false,
    flush_pending_saves: async function () {
      calls.push({ save: this.doc.name, answer: this.pending_changes.row.answer });
      this.pending_changes = {};
    },
    refresh_view_counts() {},
    set_save_state() {},
    set_active_view() {},
    render_doc() {},
    open_drawer() {},
  });

  await page.load_dashboard();
  await page.load_doc('CK-next');
  assert.equal(calls[0].type, 'GET');
  assert.equal(calls[0].method, 'taj_core.checklist.api.get_user_dashboard_data');
  assert.deepStrictEqual(calls[1], { save: 'CK-original', answer: 'Yes' });
  assert.equal(calls[2].type, 'GET');
  assert.equal(calls[2].method, 'taj_core.checklist.api.get_checklist_answer');
  assert.equal(page.doc.name, 'CK-next');

  page.pending_changes = { row: { answer: 'No' } };
  page.flush_pending_saves = async function () { this.last_save_failed = true; };
  await page.load_doc('CK-third');
  assert.equal(calls.length, 3);
  assert.equal(page.doc.name, 'CK-next');
  assert.equal(page.pending_changes.row.answer, 'No');
  assert.equal(page.is_loading_doc, false);
}

async function testSubmitRendersCompletedAnswer() {
  const Page = vm.runInContext('ChecklistUserPage', context);
  const completed = { name: 'CK-approved', status: 'Completed', is_editable: false };
  const requests = [];
  const rendered = [];
  const editable = [];
  context.__ = text => text;
  context.frappe.show_alert = () => {};
  context.frappe.call = async ({ method }) => {
    requests.push(method);
    return { message: { name: completed.name, doc: completed } };
  };
  const page = Object.assign(Object.create(Page.prototype), {
    doc: { name: completed.name, status: 'In Progress', is_editable: true },
    last_save_promise: Promise.resolve(),
    validate_before_submit: () => [],
    flush_pending_saves: async () => {},
    load_dashboard: async () => {},
    set_save_state() {},
    render_doc() { rendered.push(this.doc.status); },
    render_actions() { editable.push(this.doc.is_editable); },
  });

  await page.submit_doc();

  assert.deepStrictEqual(requests, ['taj_core.checklist.api.submit_checklist_answer']);
  assert.strictEqual(page.doc, completed);
  assert.deepStrictEqual(rendered, ['Completed']);
  assert.deepStrictEqual(editable, [true, false]);
  assert.strictEqual(page.is_submitting, false);
}

testCardRequestsAndPendingAnswers().then(testSubmitRendersCompletedAnswer).catch(error => {
  console.error(error);
  process.exitCode = 1;
});
