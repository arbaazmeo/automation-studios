// Automation Studios for Google Whisk: the part that works the Whisk page.
// It does what you would do by hand: type the prompt, press Generate, wait for the
// picture. Whisk's page can change, so every guess can be overridden with a CSS
// selector in the extension's popup ("Advanced"), and "Check the Whisk page" shows
// what this script can see.

(() => {
  if (window.__studioWhisk) return;
  window.__studioWhisk = true;

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const BAD_BUTTON = /settings|menu|close|upload|delete|download|share|remove|undo|redo|help|account|sign|back|history|gallery|sidebar|more|copy|edit|expand|\bfeedback\b/i;
  const GOOD_BUTTON = /generate|create|run|send|submit|make|go\b|arrow|imagine|draw/i;
  const ERROR_TEXT = /couldn.?t (generate|create)|something went wrong|try again|can.?t (generate|create)|not able to|policy|violat|unable to/i;

  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 12 && r.height > 8 && cs.visibility !== "hidden" && cs.display !== "none" && cs.opacity !== "0";
  };
  const label = (el) => (el.getAttribute("aria-label") || el.getAttribute("title") || el.innerText || el.textContent || "").trim().replace(/\s+/g, " ");
  const bySelector = (selector) => {
    if (!selector) return null;
    try {
      return document.querySelector(selector);
    } catch {
      return null;
    }
  };

  function findPromptBox(selector) {
    const chosen = bySelector(selector);
    if (chosen) return chosen;
    const found = [...document.querySelectorAll("textarea, [contenteditable='true'], [contenteditable=''], [role='textbox'], input[type='text'], input:not([type])")].filter(visible);
    const score = (el) => {
      const hint = `${el.placeholder || ""} ${el.getAttribute("aria-label") || ""} ${el.getAttribute("data-placeholder") || ""}`.toLowerCase();
      const r = el.getBoundingClientRect();
      return (/prompt|describe|idea|imagine|type|write|what|add/.test(hint) ? 5 : 0) + (el.tagName === "TEXTAREA" ? 2 : 0) + r.width / 400 + r.top / window.innerHeight;
    };
    return found.sort((a, b) => score(b) - score(a))[0] ?? null;
  }

  function setText(el, text) {
    el.focus();
    if (el.tagName === "TEXTAREA" || el.tagName === "INPUT") {
      const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, "value").set.call(el, text);
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      getSelection().selectAllChildren(el);
      document.execCommand("delete");
      document.execCommand("insertText", false, text);
      el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertText", data: text }));
    }
  }

  function findGenerate(box, selector) {
    const chosen = bySelector(selector);
    if (chosen) return chosen;
    const buttons = [...document.querySelectorAll("button, [role='button']")].filter(visible);
    const rb = box.getBoundingClientRect();
    const distance = (el) => {
      const r = el.getBoundingClientRect();
      return Math.hypot(r.left + r.width / 2 - (rb.right - 20), r.top + r.height / 2 - (rb.top + rb.height / 2));
    };
    const named = buttons.filter((b) => GOOD_BUTTON.test(label(b)) && !BAD_BUTTON.test(label(b)));
    if (named.length) return named.sort((a, b) => distance(a) - distance(b))[0];
    const near = buttons.filter((b) => !BAD_BUTTON.test(label(b)) && distance(b) < 260);
    return near.sort((a, b) => distance(a) - distance(b))[0] ?? null;
  }

  const ratioWords = { landscape: /landscape|16\s*:\s*9|wide/i, portrait: /portrait|9\s*:\s*16|tall/i, square: /square|1\s*:\s*1/i };
  function findRatioOption(aspect) {
    const options = [...document.querySelectorAll("button, [role='radio'], [role='option'], [role='menuitem'], [role='tab'], li, label, div[tabindex]")].filter(visible);
    return options.find((el) => ratioWords[aspect].test(label(el)) && label(el).length < 40) ?? null;
  }
  async function setAspect(aspect, warnings) {
    let option = findRatioOption(aspect);
    if (!option) {
      // maybe hidden in a settings / aspect-ratio menu: open the likely ones
      const openers = [...document.querySelectorAll("button, [role='button']")].filter((b) => visible(b) && /aspect|ratio|setting|size|tune|options/i.test(label(b)));
      for (const opener of openers) {
        opener.click();
        await sleep(500);
        option = findRatioOption(aspect);
        if (option) break;
      }
    }
    if (option) {
      option.click();
      await sleep(400);
      document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    } else {
      warnings.push(`couldn't pick the ${aspect} shape: the picture may have another shape`);
    }
  }

  const bigImages = () => [...document.images].filter((i) => i.complete && i.naturalWidth >= 400 && i.naturalHeight >= 400 && visible(i));
  const srcOf = (img) => img.currentSrc || img.src;
  const alertText = () => [...document.querySelectorAll("[role='alert'], [role='dialog'], [aria-live]")].map((e) => e.innerText || "").join(" ");

  async function toDataUrl(img) {
    try {
      const blob = await (await fetch(srcOf(img))).blob();
      return await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(blob);
      });
    } catch {
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      canvas.getContext("2d").drawImage(img, 0, 0);
      return canvas.toDataURL("image/png"); // fails (throws) only for pictures from other sites
    }
  }

  async function make(job, selectors = {}) {
    const warnings = [];
    const box = findPromptBox(selectors.prompt);
    if (!box) return { ok: false, error: "can't find the prompt box on the Whisk page (use 'Check the Whisk page')" };
    await setAspect(job.aspect, warnings);
    const before = new Set(bigImages().map(srcOf));
    const alertBefore = alertText();
    setText(box, job.prompt);
    await sleep(600);
    const button = findGenerate(box, selectors.generate);
    if (button) {
      for (let i = 0; i < 20 && (button.disabled || button.getAttribute("aria-disabled") === "true"); i++) await sleep(250);
      button.click();
    } else {
      for (const type of ["keydown", "keypress", "keyup"]) box.dispatchEvent(new KeyboardEvent(type, { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
    }
    const started = Date.now();
    while (Date.now() - started < 200000) {
      await sleep(1000);
      const fresh = (selectors.result ? [...document.querySelectorAll(selectors.result)] : bigImages()).filter((i) => !before.has(srcOf(i)));
      if (fresh.length) {
        await sleep(2500); // the other pictures of the same prompt may still be arriving
        const picture = (selectors.result ? [...document.querySelectorAll(selectors.result)] : bigImages()).find((i) => !before.has(srcOf(i)));
        return { ok: true, dataUrl: await toDataUrl(picture ?? fresh[0]), warnings };
      }
      const alerts = alertText();
      if (Date.now() - started > 6000 && alerts !== alertBefore && ERROR_TEXT.test(alerts)) {
        return { ok: false, error: `Whisk refused or failed: ${alerts.replace(/\s+/g, " ").slice(0, 160)}` };
      }
    }
    return { ok: false, error: "no picture appeared on the Whisk page in time" };
  }

  const describe = (el) =>
    el ? { tag: el.tagName.toLowerCase(), id: el.id || undefined, class: String(el.className || "").slice(0, 80) || undefined, label: label(el).slice(0, 60), placeholder: el.placeholder || undefined } : null;

  function diagnose(selectors = {}) {
    const box = findPromptBox(selectors.prompt);
    return {
      url: location.href,
      promptBox: describe(box),
      generateButton: box ? describe(findGenerate(box, selectors.generate)) : null,
      buttons: [...document.querySelectorAll("button, [role='button']")].filter(visible).slice(0, 40).map((b) => label(b).slice(0, 40) || `(no text: ${describe(b).class})`),
      textFields: [...document.querySelectorAll("textarea, [contenteditable], input[type='text']")].filter(visible).map(describe),
      bigPictures: bigImages().slice(0, 6).map((i) => ({ src: srcOf(i).slice(0, 80), size: `${i.naturalWidth}x${i.naturalHeight}` })),
      ratioOptions: ["landscape", "portrait", "square"].map((a) => [a, Boolean(findRatioOption(a))]),
    };
  }

  chrome.runtime.onMessage.addListener((message, _sender, reply) => {
    if (message?.type === "make") {
      make(message.job, message.selectors).then(reply, (err) => reply({ ok: false, error: String(err?.message || err) }));
      return true; // the answer comes later
    }
    if (message?.type === "diagnose") {
      reply(diagnose(message.selectors));
    } else if (message?.type === "fill") {
      const box = findPromptBox(message.selectors?.prompt);
      if (box) setText(box, message.text);
      reply({ ok: Boolean(box) });
    }
    return false;
  });
})();
