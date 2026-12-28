"use strict";

/* The texts are written in Bulgarian. In English, the default, every text is translated as it appears on the page, using english.js.
   The original is remembered, so the language can change at any moment without reading the car again. */

const CYRILLIC = /[а-я]/i;
const EXACT = new Map(), LOWER = new Map(), TEMPLATES = [], SHOWN = new WeakMap(), KNOWN = new Map();
const ATTRIBUTES = ["title", "aria-label", "placeholder"];
let language = localStorage.getItem("chosen-language") === "bg" ? "bg" : "en";

for (const [text, english] of Object.entries(ENGLISH)) {
  if (text.includes("{}")) {
    const parts = text.split("{}");
    const pattern = parts.map((p) => p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("(.+?)");
    TEMPLATES.push({ pattern: new RegExp(`^${pattern}$`), english: english.split("{}"), fixed: parts.join("").length });
  } else {
    EXACT.set(text, english);
    LOWER.set(text.toLowerCase(), english.toLowerCase());
  }
}
TEMPLATES.sort((a, b) => b.fixed - a.fixed); // the most specific first

function english(text) {
  if (!CYRILLIC.test(text)) return text;
  const exact = EXACT.get(text) ?? LOWER.get(text);
  if (exact !== undefined) return exact;
  let best = null;
  const complete = (candidate) => { best ??= candidate; return !CYRILLIC.test(candidate); };
  for (const { pattern, english: parts } of TEMPLATES) {
    const found = pattern.exec(text);
    if (!found) continue;
    const candidate = parts.reduce((all, part, i) => all + english(found[i]) + part);
    if (complete(candidate)) return candidate;
  }
  for (const [split, glue] of [[/(?<=\.) /, " "], [". ", ". "], [", ", ", "]]) { // several sentences, or a list
    const pieces = text.split(split);
    if (pieces.length < 2) continue;
    const candidate = pieces.map(english).join(glue);
    if (complete(candidate)) return candidate;
  }
  const code = /^([A-Z0-9]+) (.+)$/.exec(text); // a fault code before its name
  if (code && complete(`${code[1]} ${english(code[2])}`)) return `${code[1]} ${english(code[2])}`;
  return best ?? text;
}

function t(text) {
  if (language === "bg" || typeof text !== "string" || !CYRILLIC.test(text)) return text;
  if (!KNOWN.has(text)) {
    if (KNOWN.size > 5000) KNOWN.clear();
    const [, before, middle, after] = /^(\s*)([^]*?)(\s*)$/.exec(text);
    KNOWN.set(text, before + english(middle) + after);
  }
  return KNOWN.get(text);
}

function show(owner, name, now, write) {
  if (!SHOWN.has(owner)) SHOWN.set(owner, {});
  const known = SHOWN.get(owner);
  if (!known[name] || known[name].shown !== now) known[name] = { original: now }; // the app wrote something new
  known[name].shown = t(known[name].original);
  if (known[name].shown !== now) write(known[name].shown);
}

function showText(node) {
  if (!node.parentElement?.closest("[translate=no]")) show(node, "text", node.data, (text) => { node.data = text; });
}

function showAttributes(node) {
  if (node.closest("[translate=no]")) return;
  for (const name of ATTRIBUTES)
    if (node.hasAttribute(name)) show(node, name, node.getAttribute(name), (text) => node.setAttribute(name, text));
}

function showAll(root) {
  if (root.nodeType === Node.TEXT_NODE) return showText(root);
  if (root.nodeType !== Node.ELEMENT_NODE) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let node = root; node; node = walker.nextNode()) node.nodeType === Node.TEXT_NODE ? showText(node) : showAttributes(node);
}

function setLanguage(chosen) {
  language = chosen;
  document.documentElement.lang = chosen;
  document.getElementById("language").value = chosen;
  showAll(document.body);
}

// Runs before the browser paints, so the Bulgarian text is never seen in English
new MutationObserver((changes) => {
  for (const { type, target, addedNodes } of changes) {
    if (type === "characterData") showText(target);
    else if (type === "attributes") showAttributes(target);
    else addedNodes.forEach(showAll);
  }
}).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRIBUTES });

document.getElementById("language").addEventListener("change", (event) => {
  localStorage.setItem("chosen-language", event.target.value);
  setLanguage(event.target.value);
});
setLanguage(language);
