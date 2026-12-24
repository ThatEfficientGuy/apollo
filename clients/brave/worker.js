// Explicitly pair one normal window. Never infer the target from recent focus.
let connection;

async function openTab(windowId, url) {
    const destination = new URL(url);
    if (!["https:", "http:"].includes(destination.protocol) || destination.username || destination.password)
        throw new Error("Invalid destination");
    const window = await chrome.windows.get(windowId);
    if (window.incognito || window.type !== "normal") throw new Error("Unpaired window");
    const before = await chrome.tabs.query({windowId});
    const tab = await chrome.tabs.create({windowId, active: false, url: destination.href});
    if (tab.windowId !== windowId || before.some(t => t.id === tab.id)) return false;
    for (let attempt = 0; attempt < 80; attempt++) {
        const state = await chrome.tabs.get(tab.id);
        if (state.windowId !== windowId) return false;
        if (state.status === "complete" && state.url) {
            const final = new URL(state.url);
            const frame = await chrome.webNavigation.getFrame({tabId: tab.id, frameId: 0});
            return final.href === destination.href && frame?.url === final.href && !frame.errorOccurred;
        }
        await new Promise(resolve => setTimeout(resolve, 100));
    }
    return false;
}

// Runs in Chrome's isolated world in the exact document paired by the user.
// No page strings, DOM references, cookies or field values cross back to the host.
async function performControl({kind, label, text}, expectedURL) {
    if (location.href !== expectedURL || document.visibilityState !== "visible" ||
        typeof label !== "string" || !label.trim() || label.length > 128 ||
        typeof text !== "string" || text.length > 1024 || /[\x00-\x1f]/.test(text)) return false;
    if (!["fill", "press"].includes(kind)) return false;
    const selector = kind === "fill" ? "input,textarea" : "button";
    const name = el => (el.getAttribute("aria-label") || el.labels?.[0]?.innerText ||
        (el.tagName === "BUTTON" ? el.innerText : el.placeholder) || "").trim();
    const hits = [...document.querySelectorAll(selector)].filter(el => name(el) === label.trim());
    if (hits.length !== 1) return false;
    const el = hits[0];
    if (el.matches(":disabled,[readonly]") || el.closest("[inert],[hidden],[aria-disabled=true],[aria-hidden=true]") ||
        !el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) return false;
    const rect = el.getBoundingClientRect();
    if (!el.contains(document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2))) return false;
    if (el.form?.querySelector("input[type=password],input[autocomplete^='cc-']")) return false;
    if (kind === "press") {
        if (text || el.type !== "button" || el.hasAttribute("formaction") || el.closest("a") ||
            /\b(send|submit|order|delete|buy|pay|confirm|transfer|publish|remove|sign in)\b/i.test(label)) return false;
        el.click();
        return true;
    }
    if (!["text","search","textarea"].includes(el.type) || !text ||
        !["","off","name","given-name","family-name","on"].includes(el.autocomplete) ||
        /password|passcode|secret|token|credit|card|cvv|cvc|\bpin\b|otp|security code|verification|account number/i
            .test([label,el.name,el.id,el.placeholder].join(" ")) ||
        getComputedStyle(el).webkitTextSecurity !== "none" || el.value !== "" ||
        (el.maxLength >= 0 && text.length > el.maxLength)) return false;
    const proto = el.tagName === "INPUT" ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, text);
    el.dispatchEvent(new InputEvent("input", {bubbles: true, inputType: "insertText", data: text}));
    el.dispatchEvent(new Event("change", {bubbles: true}));
    await new Promise(resolve => setTimeout(resolve, 80));
    return el.isConnected && el.type !== "password" && el.value === text;
}

async function control(tab, frame, message) {
    if (!frame?.documentId || !/^https?:\/\//.test(frame.url)) return false;
    const current = await chrome.tabs.get(tab.id);
    if (!current.active || current.windowId !== tab.windowId || current.url !== frame.url) return false;
    const [result] = await chrome.scripting.executeScript({
        target: {tabId: tab.id, documentIds: [frame.documentId]},
        func: performControl, args: [message, frame.url]
    });
    return result?.documentId === frame.documentId && result.result === true;
}

async function pair(tab) {
    if (tab.incognito) return;
    if (connection) {
        connection.disconnect();
        connection = undefined;
        await chrome.action.setBadgeText({text: ""});
        return;
    }
    const frame = await chrome.webNavigation.getFrame({tabId: tab.id, frameId: 0});
    if (connection) return;
    const port = chrome.runtime.connectNative("org.freefall.local_bridge_v1");
    connection = port;
    port.onDisconnect.addListener(() => {
        if (connection === port) {
            connection = undefined;
            chrome.action.setBadgeText({text: ""});
        }
    });
    port.onMessage.addListener(async message => {
        let verified = false;
        try {
            if (message.kind === "ping") verified = connection === port;
            else if (message.kind === "open") verified = await openTab(tab.windowId, message.url);
            else verified = await control(tab, frame, message);
        } catch {
            // No fallback to other tabs, documents, or synthetic keyboard input.
        }
        if (connection === port) port.postMessage({verified});
    });
    await chrome.action.setBadgeText({text: "ON"});
}
chrome.action.onClicked.addListener(pair);
