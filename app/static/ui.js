// Parts of the page that the web page and the online demo share: the theme
// button, the icons, showing an answer with its sources, and copying it.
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

// ---------- Icons ----------

// Line drawings on a field of 24 x 24.
const ICONS = {
  menu: "M4 5h16v14H4zM9.5 5v14",
  plus: "M12 5v14M5 12h14",
  send: "M12 19V5M5.5 11.5 12 5l6.5 6.5",
  stop: "M7 7h10v10H7z",
  trash: "M4 7h16M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5",
  copy: "M9 9h11v11H9zM15 9V4H4v11h5",
  globe: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18",
  file: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  chart: "M5 20v-7M12 20V4M19 20v-11",
  computer: "M3 5h18v11H3zM8 20h8M12 16v4",
};

function icon(name) {
  const SVG = "http://www.w3.org/2000/svg";
  const picture = document.createElementNS(SVG, "svg");
  picture.setAttribute("viewBox", "0 0 24 24");
  picture.setAttribute("aria-hidden", "true");
  picture.appendChild(document.createElementNS(SVG, "path")).setAttribute("d", ICONS[name]);
  return picture;
}

// Puts an icon at the start of every element with data-icon="name".
export function setUpIcons() {
  for (const node of document.querySelectorAll("[data-icon]")) node.prepend(icon(node.dataset.icon));
}

export function iconButton(name, text, className) {
  const button = element("button", "", className);
  button.type = "button";
  button.append(icon(name));
  if (text) button.append(element("span", text));
  return button;
}

// ---------- Answers ----------

// [1] names an ad and [W1] a web page. Several can share one bracket: [1, 3].
const CITATION = /\[(W?\d+(?:\s*,\s*W?\d+)*)\]/g;
const names = (list) => list.split(",").map((name) => name.trim());

// The sources an answer names, as "1" or "W1".
export const citationsIn = (answer) =>
  new Set([...answer.matchAll(CITATION)].flatMap((match) => names(match[1])));

// Adds one line: **bold** text, and citations as numbered signs. A citation
// only becomes a link if its source is listed below the answer: "listed" holds
// the id and the title of each listed source by its name. While an answer is
// still being written, "listed" is null and the numbers are only drawn.
function addLine(parent, line, listed) {
  for (const part of line.split(/(\*\*.+?\*\*|\[W?\d+(?:\s*,\s*W?\d+)*\])/)) {
    if (/^\*\*.+\*\*$/.test(part)) {
      addLine(parent.appendChild(element("strong")), part.slice(2, -2), listed);
    } else if (/^\[W?\d/.test(part)) {
      for (const name of names(part.slice(1, -1))) {
        const look = name.startsWith("W") ? "cite web" : "cite";
        if (!listed) {
          parent.append(element("span", name, look));
          continue;
        }
        if (!listed.has(name)) {
          parent.append(`[${name}]`);
          continue;
        }
        const link = parent.appendChild(element("a", name, look));
        link.href = `#${listed.get(name).id}`;
        link.title = listed.get(name).title;
      }
    } else {
      parent.append(part);
    }
  }
}

// The text so far, without a citation or bold text that is only half written.
export function withoutHalfMarks(text) {
  const whole = text.replace(/\[[W\d,\s]*$/, "").replace(/\*+$/, "");
  return whole.split("**").length % 2 ? whole : `${whole}**`;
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
export function sourceItem(name, content, id) {
  const item = element("li");
  item.id = id;
  item.append(element("span", name, name.startsWith("W") ? "number web" : "number"), content);
  return item;
}

// What is known about an ad or a web page: { title, place, url, text, reasons }.
// Real ones have a link; the made-up ones of the demo have a text to unfold.
// t returns the page's texts.
export function sourceText({ name = "", title, place, url = "", text = "", reasons = [] }, t) {
  const isPage = name.startsWith("W");
  const isLink = url.startsWith("https://");
  const linkTo = (label, className) => {
    const link = element("a", label, className);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener";
    return link;
  };
  const node = element("div");
  node.append(isLink ? linkTo(title, "title") : element("div", title, "title"), element("div", place, "place"));
  for (const reason of reasons.filter(Boolean)) node.append(element("div", reason, "reason"));
  if (text) {
    const details = node.appendChild(element("details"));
    details.append(element("summary", t(isPage ? "readPage" : "readAd")), element("p", text));
  }
  // Nothing is sent: the visitor applies on the job board's page.
  if (isLink && !isPage) {
    const apply = node.appendChild(linkTo(t("apply"), "apply"));
    apply.setAttribute("aria-label", t("applyLabel")(title));
  }
  return node;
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
