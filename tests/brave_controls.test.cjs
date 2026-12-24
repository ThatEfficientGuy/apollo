// Run with node --test tests/brave_controls.test.cjs. No browser or network needed.
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");
const worker = fs.readFileSync(path.join(__dirname, "../clients/brave/worker.js"), "utf8");

function fixture() {
    class Field {
        constructor() {
            this.type = "text";
            this.value = "";
            this.maxLength = -1;
            this.autocomplete = "";
            this.isConnected = true;
            this.name = "City";
            this.clicks = 0;
        }
        set value(v) { this.text = v; }
        get value() { return this.text; }
        getAttribute() { return this.name; }
        getBoundingClientRect() { return {x: 0, y: 0, width: 10, height: 10}; }
        checkVisibility() { return true; }
        matches() { return false; }
        closest() { return null; }
        contains(e) { return e === this; }
        hasAttribute() { return false; }
        dispatchEvent() {}
        click() { this.clicks++; }
    }
    const el = new Field();
    el.tagName = "INPUT";
    const document = {
        visibilityState: "visible", querySelectorAll: () => [el], elementFromPoint: () => el,
    };
    const href = "https://example.org/";
    const chrome = {action: {onClicked: {addListener() {}}}};
    const context = {chrome, URL, document, HTMLInputElement: Field, location: {href},
        InputEvent: class {}, Event: class {}, getComputedStyle: () => ({webkitTextSecurity: "none"}),
        setTimeout: cb => cb()};
    vm.runInNewContext(worker, context);
    const act = (kind="fill") => context.performControl({kind, label: el.name, text: kind==="fill"?"Oslo":""},href);
    return {context, document, el, act};
}

test("empty text fields are verified and never appended twice", async () => {
    const {el, act} = fixture();
    assert.equal(await act(), true);
    assert.equal(await act(), false);
    assert.equal(el.value, "Oslo");
});
test("protected, duplicate, disabled, covered and stale fields are refused", async () => {
    for (const change of [
        ({el})=>el.type="password", ({el})=>el.autocomplete="one-time-code",
        ({el})=>el.name="Security code", ({el})=>el.form={querySelector:()=>true},
        ({el})=>el.matches=()=>true, ({document})=>document.visibilityState="hidden",
        ({el,document})=>document.querySelectorAll=()=>[el, el],
        ({document})=>document.elementFromPoint=()=>null,
        ({context})=>context.location.href="https://example.org/different",
    ]) {
        const f=fixture();
        change(f);
        assert.equal(await f.act(), false);
        assert.equal(f.el.value, "");
    }
});
test("only ordinary non-submit buttons can be pressed", async () => {
    const {el,act}=fixture();
    el.tagName="BUTTON";
    el.type="submit";
    assert.equal(await act("press"),false);
    el.type="button";
    el.name="Delete account";
    assert.equal(await act("press"),false);
    el.name="Preview";
    assert.equal(await act("press"),true);
    assert.equal(el.clicks,1);
});
test("another active tab or window never receives page commands", async () => {
    const {context} = fixture();
    const frame={url:"https://example.org/",documentId:"one"};
    for (const current of [{active:false,windowId:1},{active:true,windowId:2}]) {
        context.chrome.tabs={get:()=>({...current,url:frame.url})};
        assert.equal(await context.control({id:7,windowId:1},frame,{}),false);
    }
});
test("form access requires a user gesture and no permanent site grants", () => {
    const manifest=JSON.parse(fs.readFileSync(path.join(__dirname,"../clients/brave/manifest.json")));
    assert.ok(manifest.permissions.includes("activeTab"));
    assert.equal(manifest.host_permissions,undefined);
    assert.equal(manifest.content_scripts,undefined);
});

test("only the currently connected extension answers a health check", async () => {
    const {context} = fixture();
    let receive;
    const replies = [];
    const port = {
        onMessage: {addListener(listener) { receive = listener; }},
        onDisconnect: {addListener() {}},
        disconnect() {},
        postMessage(message) { replies.push(message.verified); },
    };
    context.chrome.runtime = {connectNative: () => port};
    context.chrome.webNavigation = {getFrame: () => ({documentId: "page"})};
    context.chrome.action.setBadgeText = () => {};
    const tab = {id: 1, windowId: 2};
    await context.pair(tab);
    await receive({kind: "ping"});
    assert.deepEqual(replies, [true]);
    await context.pair(tab);
    await receive({kind: "ping"});
    assert.deepEqual(replies, [true]);
});
