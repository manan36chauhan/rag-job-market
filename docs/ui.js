// Parts of the page that the web page and the online demo share: the theme
// button, the tabs, showing an answer with its sources, and copying it.
// app/export_demo.py copies this file to docs/.

// All text is added with textContent, never as HTML. The ads and the answer
// come from outside, so they must not be able to insert code into the page.
export function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

// ---------- Theme ----------

const THEMES = ["system", "light", "dark"];

// The button switches from system to light to dark. A short script in the
// page's head applies the saved choice before anything is drawn.
export function setUpTheme(button, label) {
  const current = () => localStorage.getItem("theme") ?? "system";
  const show = () => { button.textContent = label(current()); };
  button.addEventListener("click", () => {
    const next = THEMES[(THEMES.indexOf(current()) + 1) % THEMES.length];
    if (next === "system") {
      localStorage.removeItem("theme");
      delete document.documentElement.dataset.theme;
    } else {
      localStorage.setItem("theme", next);
      document.documentElement.dataset.theme = next;
    }
    show();
  });
  return show;  // call it again after a language change
}

// ---------- Tabs ----------

// The tab in the address, such as ?tab=market, so that a tab can be shared.
export function tabFromAddress(tabs, fallback) {
  const tab = new URLSearchParams(location.search).get("tab");
  return tabs.includes(tab) ? tab : fallback;
}

// Marks the chosen tab, slides the line under it and notes it in the address.
export function markTab(bar, mode) {
  for (const button of bar.children) button.setAttribute("aria-pressed", button.dataset.mode === mode);
  const address = new URL(location.href);
  address.hash = "";
  if (mode === bar.children[0].dataset.mode) address.searchParams.delete("tab");
  else address.searchParams.set("tab", mode);
  history.replaceState(null, "", address);
  moveLine(bar);
}

export function moveLine(bar) {
  const chosen = bar.querySelector('[aria-pressed="true"]');
  bar.style.setProperty("--tab-x", `${chosen.offsetLeft}px`);
  bar.style.setProperty("--tab-width", chosen.offsetWidth);
  // On a phone the tabs can be wider than the screen.
  bar.scrollLeft = chosen.offsetLeft - (bar.clientWidth - chosen.offsetWidth) / 2;
}

// ---------- Answers ----------

// [1] names an ad and [W1] a web page. Several can share one bracket: [1, 3].
const CITATION = /\[(W?\d+(?:\s*,\s*W?\d+)*)\]/g;
const names = (list) => list.split(",").map((name) => name.trim());

// The sources an answer names, as "1" or "W1".
export const citationsIn = (answer) =>
  new Set([...answer.matchAll(CITATION)].flatMap((match) => names(match[1])));

// Adds one line: **bold** text, and citations as numbered signs. A citation
// only becomes a link if its source is listed below the answer.
function addLine(parent, line, listed) {
  for (const part of line.split(/(\*\*.+?\*\*|\[W?\d+(?:\s*,\s*W?\d+)*\])/)) {
    if (/^\*\*.+\*\*$/.test(part)) {
      addLine(parent.appendChild(element("strong")), part.slice(2, -2), listed);
    } else if (/^\[W?\d/.test(part)) {
      for (const name of names(part.slice(1, -1))) {
        if (!listed.has(name)) {
          parent.append(`[${name}]`);
          continue;
        }
        const link = parent.appendChild(element("a", name, name.startsWith("W") ? "cite web" : "cite"));
        link.href = `#source-${name}`;
      }
    } else {
      parent.append(part);
    }
  }
}

// Turns an answer into paragraphs, bullet lists and numbered lists.
export function showAnswer(root, text, listed) {
  root.replaceChildren();
  let list = null;
  for (const line of text.split("\n").map((line) => line.trim()).filter(Boolean)) {
    const bullet = line.match(/^[-*•]\s+(.*)/);
    const numbered = line.match(/^(\d+)\.\s+(.*)/);
    if (bullet || numbered) {
      const tag = bullet ? "UL" : "OL";
      if (list?.tagName !== tag) {
        list = root.appendChild(element(tag));
        if (numbered) list.start = Number(numbered[1]);
      }
      addLine(list.appendChild(element("li")), bullet ? bullet[1] : numbered[2], listed);
    } else {
      list = null;
      addLine(root.appendChild(element("p")), line.replace(/^#+\s*/, ""), listed);
    }
  }
}

// One entry of a list of sources: its sign and its content.
export function sourceItem(name, content) {
  const item = element("li");
  item.id = `source-${name}`;
  item.append(element("span", name, String(name).startsWith("W") ? "number web" : "number"), content);
  return item;
}

// The score of a matched job, with a bar under the number.
export function scoreBadge(score) {
  const badge = element("span", score, "score");
  badge.style.setProperty("--score", score);
  return badge;
}

// Fills a list. Its entries appear shortly after one another.
export function fillList(list, items) {
  items.forEach((item, place) => item.style.setProperty("--place", place));
  list.replaceChildren(...items);
}

// Copies text and says so on the button for two seconds.
export async function copy(button, text, done) {
  const label = button.textContent;
  await navigator.clipboard.writeText(text);
  button.textContent = done;
  setTimeout(() => { if (button.textContent === done) button.textContent = label; }, 2000);
}
