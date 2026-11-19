const $ = (id) => document.getElementById(id);
const DEFAULTS = { enabled: true, server: "http://127.0.0.1:7870", selectors: {} };

async function selectors() {
  return { prompt: $("selPrompt").value.trim(), generate: $("selGenerate").value.trim(), result: $("selResult").value.trim() };
}
const isGoogle = (url) => {
  try {
    const u = new URL(url || "");
    return u.protocol === "https:" && (u.hostname === "labs.google" || u.hostname.endsWith(".google") || u.hostname.endsWith(".google.com"));
  } catch {
    return false;
  }
};
async function whiskTab() {
  const tabs = (await chrome.tabs.query({})).filter((t) => isGoogle(t.url));
  return tabs.find((t) => /whisk/i.test(t.url)) ?? tabs.find((t) => /labs\.google\/fx/i.test(t.url)) ?? null;
}
function paint({ status = {}, log = [] }) {
  $("appDot").className = `dot ${status.app ? "ok" : "bad"}`;
  $("appText").textContent = status.app ? "Connected to the Automation Studios app" : "The app isn't answering: is start.bat running?";
  $("tabDot").className = `dot ${status.tab ? "ok" : "bad"}`;
  $("tabText").textContent = status.tab ? (status.working ? "Whisk tab found: making a picture…" : "Whisk tab found") : "No Whisk tab open yet";
  $("log").textContent = log.slice(0, 8).join("\n");
}

async function init() {
  const saved = { ...DEFAULTS, ...(await chrome.storage.local.get(DEFAULTS)) };
  $("enabled").checked = saved.enabled;
  $("server").value = saved.server;
  $("selPrompt").value = saved.selectors.prompt ?? "";
  $("selGenerate").value = saved.selectors.generate ?? "";
  $("selResult").value = saved.selectors.result ?? "";
  paint(await chrome.storage.local.get(["status", "log"]));
  chrome.storage.onChanged.addListener(async () => paint(await chrome.storage.local.get(["status", "log"])));
  chrome.runtime.sendMessage({ type: "wake" });
}

const save = async () => chrome.storage.local.set({ enabled: $("enabled").checked, server: $("server").value.trim() || DEFAULTS.server, selectors: await selectors() });
for (const id of ["enabled", "server", "selPrompt", "selGenerate", "selResult"]) $(id).addEventListener("change", save);

async function ask(message) {
  const tab = await whiskTab();
  if (!tab) return { error: "Open the Whisk page first (labs.google/fx/tools/whisk)" };
  try {
    return await chrome.tabs.sendMessage(tab.id, { ...message, selectors: await selectors() });
  } catch {
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
    return chrome.tabs.sendMessage(tab.id, { ...message, selectors: await selectors() });
  }
}
$("check").addEventListener("click", async () => ($("report").value = JSON.stringify(await ask({ type: "diagnose" }), null, 1)));
$("fill").addEventListener("click", async () => ($("report").value = JSON.stringify(await ask({ type: "fill", text: "A test prompt from Automation Studios" }))));
init();
