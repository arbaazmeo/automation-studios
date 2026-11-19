// Automation Studios for Google Whisk: the part that talks to the app.
//
// It asks the Automation Studios app on this computer (http://127.0.0.1:7870) for the
// next picture prompt, hands it to the Whisk page you have open (content.js types it in,
// presses Generate and collects the picture) and sends the picture back to the app.
// Nothing leaves your computer except what Whisk itself does with your prompt.

const DEFAULTS = { enabled: true, server: "http://127.0.0.1:7870", selectors: {} };
const PAUSE_MS = 3000; // a calm pace between pictures
let running = false;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function settings() {
  return { ...DEFAULTS, ...(await chrome.storage.local.get(DEFAULTS)) };
}

async function note(text, extra = {}) {
  const { log = [], status = {} } = await chrome.storage.local.get(["log", "status"]);
  log.unshift(`${new Date().toLocaleTimeString()}  ${text}`);
  await chrome.storage.local.set({ log: log.slice(0, 40), status: { ...status, ...extra } });
}

// Google pages open in this browser (Whisk lives on labs.google; it may also open under
// another Google address, or inside "Flow")
const isGoogle = (url) => {
  try {
    const u = new URL(url || "");
    return u.protocol === "https:" && (u.hostname === "labs.google" || u.hostname.endsWith(".google") || u.hostname.endsWith(".google.com"));
  } catch {
    return false;
  }
};

async function googleTabs() {
  return (await chrome.tabs.query({})).filter((t) => isGoogle(t.url));
}

async function whiskTab() {
  const tabs = await googleTabs();
  return tabs.find((t) => /whisk/i.test(t.url)) ?? tabs.find((t) => /labs\.google\/fx/i.test(t.url)) ?? null;
}

async function seenTabs() {
  const tabs = await googleTabs();
  if (!tabs.length) return "I can see no Google tabs: is Whisk open in this same browser and profile (not a private window)?";
  return `Google tabs I can see: ${tabs.map((t) => t.url.replace(/^https:\/\//, "").slice(0, 60)).join(", ")}`;
}

async function askTab(tab, message) {
  try {
    return await chrome.tabs.sendMessage(tab.id, message);
  } catch {
    // a tab that was open before the extension was installed: add the script now
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
    await sleep(300);
    return chrome.tabs.sendMessage(tab.id, message);
  }
}

async function send(s, path, init) {
  const res = await fetch(`${s.server}/api/whisk/${path}`, init);
  if (!res.ok && res.status !== 404) throw new Error(`the app said ${res.status}`);
  return res;
}

async function handle(s, job) {
  const report = (message) =>
    send(s, `${job.id}/error`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message }) });
  const tab = await whiskTab();
  if (!tab) {
    const seen = await seenTabs();
    await note(`No Whisk tab found. ${seen}`);
    await report(`no Whisk tab found. ${seen}`);
    return;
  }
  await note(`Making: ${job.prompt.slice(0, 70)}…`, { tab: true, working: true });
  let reply;
  try {
    reply = await askTab(tab, { type: "make", job, selectors: s.selectors });
  } catch (err) {
    reply = { ok: false, error: `the Whisk page didn't answer (${err.message})` };
  }
  if (!reply?.ok) {
    await note(`Whisk problem: ${reply?.error ?? "no answer"}`, { working: false });
    await report(reply?.error ?? "the Whisk page didn't answer");
    return;
  }
  const blob = await (await fetch(reply.dataUrl)).blob();
  await send(s, `${job.id}/result`, { method: "POST", headers: { "Content-Type": blob.type || "image/png" }, body: blob });
  await note(`Picture sent (${Math.round(blob.size / 1024)} KB)`, { working: false });
  await sleep(PAUSE_MS + Math.random() * 2000);
}

async function loop() {
  if (running) return;
  running = true;
  try {
    for (;;) {
      const s = await settings();
      if (!s.enabled) return;
      let job = null;
      try {
        const res = await fetch(`${s.server}/api/whisk/next?wait=20`);
        await chrome.storage.local.set({ status: { ...(await chrome.storage.local.get("status")).status, app: true } });
        if (res.status === 200) job = await res.json();
      } catch {
        await chrome.storage.local.set({ status: { ...(await chrome.storage.local.get("status")).status, app: false } });
        await sleep(5000);
        continue;
      }
      if (job) {
        try {
          await handle(s, job);
        } catch (err) {
          await note(`Error: ${err.message}`, { working: false });
        }
      }
      chrome.storage.local.set({ status: { ...(await chrome.storage.local.get("status")).status, tab: Boolean(await whiskTab()) } });
    }
  } finally {
    running = false;
  }
}

// The browser stops idle extension workers: an alarm wakes it again, and so do these.
chrome.alarms.create("keep-going", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(loop);
chrome.runtime.onStartup.addListener(loop);
chrome.runtime.onInstalled.addListener(loop);
chrome.storage.onChanged.addListener((changes) => (changes.enabled || changes.server) && loop());
chrome.runtime.onMessage.addListener((message) => message?.type === "wake" && loop());
loop();
