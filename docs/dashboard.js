// The job market dashboard: a few numbers and bar charts about the stored ads.
// The numbers come from app/market.py. Used by the web page (app/static) and
// by the online demo; app/export_demo.py copies this file to docs/.
//
// The charts are plain HTML tables, so screen readers and the keyboard can read
// every value, and the bars are only drawn on top. Nothing here comes from a
// chart library.

const TEXT = {
  de: {
    title: "Der Stellenmarkt in Zahlen",
    source: (ads, from, to) => from
      ? `${ads} gespeicherte Anzeigen, veröffentlicht vom ${from} bis ${to}.`
      : `${ads} erfundene Anzeigen.`,
    ads: "Anzeigen",
    companies: "Firmen",
    remote: "Erwähnen Homeoffice",
    entry: "Für Studierende und Einsteiger",
    skills: "Gefragte Kenntnisse",
    skillsHint: "Anzahl der Anzeigen, die den Begriff nennen",
    cities: "Orte",
    citiesHint: "Anzahl der Anzeigen. Gleiche Städte in verschiedenen Schreibweisen zählen zusammen.",
    levels: "Karrierestufe",
    levelsHint: "Aus dem Stellentitel erkannt",
    levelNames: { student: "Praktikum, Werkstudent, Ausbildung", junior: "Junior, Einstieg", none: "Ohne Angabe", senior: "Senior, Leitung" },
    remoteCity: "Nur remote",
    fields: "Berufsfelder",
    fieldsHint: (accuracy) => `Von einem Klassifikator geschätzt, den ich mit den Kategorien der Anzeigen trainiert habe. `
      + `Bei Anzeigen, die er nicht kannte, lag er in ${accuracy} % der Fälle richtig. `
      + `Ist er unsicher, etwa bei Pflege oder Gastronomie, die zu keinem der Felder passen, nennt er kein Feld.`,
    fieldNames: { it: "IT und Software", marketing: "Marketing und Medien", sales: "Vertrieb und Kundenservice",
      management: "Projekte und Management", finance: "Finanzen", engineering: "Technik und Qualität", hr: "Personal",
      other: "Unsicher oder anderes Feld" },
    days: "Neue Anzeigen pro Tag",
    daysHint: "Nach dem Datum der Veröffentlichung. Der tägliche Digest lädt jeden Tag neue Anzeigen.",
    asTable: "Als Tabelle",
    day: "Tag",
    count: "Anzeigen",
    share: (label, count, total) => `${label}: ${count} von ${total} Anzeigen (${percent(count, total)} %)`,
    perDay: (day, count) => `${day}: ${count} ${count === 1 ? "Anzeige" : "Anzeigen"}`,
    notes: "So wird gezählt: Kenntnisse sind die rund 40 Begriffe, die auch der Lebenslauf-Abgleich kennt. "
      + "Homeoffice und Karrierestufe werden an Wörtern erkannt und sind Schätzungen. "
      + "Ein Satz wie „nicht für dich, wenn du remote arbeiten willst“ zählt zum Beispiel mit.",
    percent: (value) => `${value} %`,
    locale: "de-DE",
    model: "Wie gut ist der Klassifikator?",
    modelIntro: (labelled, ads, date) => `Getestet an den ${labelled} von ${ads} echten Anzeigen, deren Kategorien `
      + `genau zu einem Feld passen, mit 5-facher Kreuzvalidierung: Das Modell lernt mit vier Fünfteln der Anzeigen `
      + `und wird am letzten Fünftel geprüft, fünfmal reihum. Die Anzeigen einer Firma bleiben im selben Fünftel, `
      + `damit fast gleiche Anzeigen nicht im Training und im Test stehen. Stand: ${date}.`,
    finalAccuracy: "Trefferquote des Modells",
    baseline: "Immer das häufigste Feld",
    confident: "Wenn es sicher ist",
    confidentNote: (share, threshold) => `${share} der Anzeigen, Wahrscheinlichkeit ab ${threshold}`,
    methods: "Methoden im Vergleich",
    methodsHint: "Trefferquote bei Anzeigen, die das Modell nicht kannte. Macro-F1 zählt jedes Feld gleich, auch die kleinen.",
    method: "Methode",
    accuracy: "Richtig",
    methodNames: { most_frequent: "Immer das häufigste Feld", words: "Nur Wörter (TF-IDF)",
      embeddings: "Nur Embeddings", combined: "Wörter und Embeddings" },
    used: "verwendet",
    methodTip: (name, accuracy, f1) => `${name}: ${accuracy} richtig, Macro-F1 ${f1}`,
    f1: "F1 je Berufsfeld",
    f1Hint: "Für das verwendete Modell. 1 wäre fehlerfrei.",
    f1Tip: (name, f1, count) => `${name}: F1 ${f1}, ${count} Anzeigen im Test`,
    confusion: "Wo es sich irrt",
    confusionHint: "Zeilen: Feld laut Kategorien der Anzeige. Spalten: vom Modell gewählt. "
      + "Die Diagonale ist richtig. Je kräftiger die Farbe, desto größer der Anteil der Zeile.",
    corner: "Kategorie ↓ Modell →",
    shortNames: { it: "IT", marketing: "Marketing", sales: "Vertrieb", management: "Management",
      finance: "Finanzen", engineering: "Technik", hr: "Personal" },
    cellTip: (truth, guess, count, total) => `Laut Kategorien ${truth}, vom Modell ${guess}: `
      + `${count} von ${total} Anzeigen (${percent(count, total)} %)`,
    worst: (count, truth, guess) => `Häufigster Fehler: ${count} Anzeigen aus „${truth}“ hielt das Modell für „${guess}“.`,
  },
  en: {
    title: "The job market in numbers",
    source: (ads, from, to) => from
      ? `${ads} stored ads, published from ${from} to ${to}.`
      : `${ads} made-up ads.`,
    ads: "Ads",
    companies: "Companies",
    remote: "Mention home office",
    entry: "For students and beginners",
    skills: "Skills asked for",
    skillsHint: "Number of ads that name the skill",
    cities: "Places",
    citiesHint: "Number of ads. Different spellings of a city count together.",
    levels: "Career level",
    levelsHint: "Recognised from the job title",
    levelNames: { student: "Internship, working student, apprenticeship", junior: "Junior, entry level", none: "Not stated", senior: "Senior, management" },
    remoteCity: "Fully remote",
    fields: "Job fields",
    fieldsHint: (accuracy) => `Estimated by a classifier that I trained on the categories of the ads. `
      + `On ads it hadn't seen, it was right ${accuracy}% of the time. `
      + `When it is unsure, as with care or restaurant jobs that fit none of the fields, it names no field.`,
    fieldNames: { it: "IT and software", marketing: "Marketing and media", sales: "Sales and customer service",
      management: "Projects and management", finance: "Finance", engineering: "Engineering and quality", hr: "HR",
      other: "Uncertain or another field" },
    days: "New ads per day",
    daysHint: "By publication date. The daily digest loads new ads every day.",
    asTable: "As a table",
    day: "Day",
    count: "Ads",
    share: (label, count, total) => `${label}: ${count} of ${total} ads (${percent(count, total)}%)`,
    perDay: (day, count) => `${day}: ${count} ${count === 1 ? "ad" : "ads"}`,
    notes: "How it counts: skills are the 40 or so terms that the CV matching knows. "
      + "Home office and career level are recognised by words and are estimates. "
      + "A sentence such as \u201cnot for you if you want to work remotely\u201d counts too, for example.",
    percent: (value) => `${value}%`,
    locale: "en-GB",
    model: "How good is the classifier?",
    modelIntro: (labelled, ads, date) => `Tested on the ${labelled} of ${ads} real ads whose categories fit exactly `
      + `one field, with 5-fold cross-validation: the model learns from four fifths of the ads and is tested on `
      + `the last fifth, five times in turn. The ads of one company stay in the same fifth, so that near-identical `
      + `ads are never in both training and test. As of ${date}.`,
    finalAccuracy: "Accuracy of the model",
    baseline: "Always the largest field",
    confident: "When it is sure",
    confidentNote: (share, threshold) => `${share} of the ads, probability ${threshold} or more`,
    methods: "Methods compared",
    methodsHint: "Accuracy on ads the model hadn't seen. Macro F1 counts every field equally, the small ones too.",
    method: "Method",
    accuracy: "Right",
    methodNames: { most_frequent: "Always the largest field", words: "Words only (TF-IDF)",
      embeddings: "Embeddings only", combined: "Words and embeddings" },
    used: "used",
    methodTip: (name, accuracy, f1) => `${name}: ${accuracy} right, macro F1 ${f1}`,
    f1: "F1 per job field",
    f1Hint: "For the model in use. 1 would be perfect.",
    f1Tip: (name, f1, count) => `${name}: F1 ${f1}, ${count} ads in the test`,
    confusion: "Where it goes wrong",
    confusionHint: "Rows: field from the ad's categories. Columns: chosen by the model. "
      + "The diagonal is right. The stronger the color, the larger the share of the row.",
    corner: "Category ↓ Model →",
    shortNames: { it: "IT", marketing: "Marketing", sales: "Sales", management: "Management",
      finance: "Finance", engineering: "Engineering", hr: "HR" },
    cellTip: (truth, guess, count, total) => `By its categories ${truth}, by the model ${guess}: `
      + `${count} of ${total} ads (${percent(count, total)}%)`,
    worst: (count, truth, guess) => `Most common mistake: the model took ${count} ads from “${truth}” for “${guess}”.`,
  },
};

// Bars: one series, so one color. Checked for contrast and lightness against
// the white and the dark surface of the pages.
const STYLE = `
  .dashboard { --bar: light-dark(#1f66c2, #5b9bef); --grid: light-dark(#e3e8ed, #2a333d); }
  .dashboard h2 { margin: 0 0 .25rem; }
  .dashboard .source { margin: 0 0 1rem; color: var(--muted); font-size: .925rem; }
  .dashboard .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(9.5rem, 1fr)); gap: .75rem; margin-bottom: 1.5rem; }
  .dashboard .tile { padding: .75rem 1rem; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
  .dashboard .tile-label { color: var(--muted); font-size: .875rem; }
  .dashboard .tile-value { font-size: 1.75rem; font-weight: 600; line-height: 1.2; }
  .dashboard .charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr)); gap: 1rem; }
  .dashboard figure { margin: 0; padding: 1rem 1.1rem; border: 1px solid var(--line); border-radius: 8px; background: var(--surface); }
  .dashboard figcaption { margin-bottom: .75rem; font-weight: 600; }
  .dashboard figcaption span { display: block; color: var(--muted); font-size: .825rem; font-weight: 400; }
  .dashboard table.bars { width: 100%; border-collapse: collapse; font-size: .875rem; }
  .dashboard .bars th { padding: .2rem .75rem .2rem 0; font-weight: 400; text-align: left; white-space: nowrap; width: 1%; }
  .dashboard .bars td { padding: .2rem 0; }
  .dashboard .bars tr:hover, .dashboard .bars tr:focus { background: var(--grid); outline: none; }
  .dashboard .bar-cell { display: flex; align-items: center; gap: .4rem; }
  .dashboard .bar { height: 14px; border-radius: 0 4px 4px 0; background: var(--bar);
    flex: 0 0 calc((100% - 2.5rem) * var(--share)); }
  .dashboard .value { font-variant-numeric: tabular-nums; }
  .dashboard .wide { grid-column: 1 / -1; }
  .dashboard .plot { position: relative; height: 150px; margin-left: 2rem; border-bottom: 1px solid var(--muted); }
  .dashboard .gridline { position: absolute; left: 0; right: 0; border-top: 1px solid var(--grid); }
  .dashboard .gridline span { position: absolute; right: 100%; padding-right: .4rem; transform: translateY(-50%);
    color: var(--muted); font-size: .75rem; font-variant-numeric: tabular-nums; }
  .dashboard .columns { position: absolute; inset: 0; display: flex; align-items: flex-end; gap: 2px; }
  .dashboard .slot { position: relative; flex: 1; height: 100%; display: flex; align-items: flex-end; justify-content: center; }
  .dashboard .slot:hover, .dashboard .slot:focus { background: var(--grid); outline: none; }
  .dashboard .column { width: min(24px, 100%); border-radius: 4px 4px 0 0; background: var(--bar); }
  .dashboard .cap { position: absolute; left: 50%; margin-bottom: 2px; transform: translateX(-50%); font-size: .75rem; }
  .dashboard .axis { display: flex; gap: 2px; margin: .3rem 0 0 2rem; color: var(--muted); font-size: .75rem; }
  .dashboard .axis span { flex: 1; text-align: center; white-space: nowrap; }
  .dashboard details { margin-top: .75rem; font-size: .875rem; }
  .dashboard details table { margin-top: .5rem; border-collapse: collapse; }
  .dashboard details td, .dashboard details th { padding: .15rem 1rem .15rem 0; text-align: left; font-variant-numeric: tabular-nums; }
  .dashboard .notes { margin: 1rem 0 0; color: var(--muted); font-size: .825rem; }
  .dashboard .tile-note { color: var(--muted); font-size: .8rem; }
  .dashboard .model { margin-top: 2rem; padding-top: 1.5rem; border-top: 1px solid var(--line); }
  .dashboard .model h2 { font-size: 1.25rem; }
  .dashboard .bars thead th { color: var(--muted); font-size: .8rem; }
  .dashboard figure { min-width: 0; }
  .dashboard .score tbody th { white-space: normal; width: auto; min-width: 7rem; }
  .dashboard .score thead th { padding-left: .5rem; text-align: right; }
  .dashboard .score thead th:first-child { padding-left: 0; text-align: left; }
  .dashboard .score td.value { width: 1%; }
  .dashboard .score-bar { display: flex; min-width: 3rem; }
  .dashboard .score-bar .bar { flex: 0 0 calc(100% * var(--share)); }
  .dashboard .bars td.value { padding-left: .5rem; text-align: right; white-space: nowrap; }
  .dashboard .bars th strong { font-weight: 600; }
  .dashboard .scroll { overflow-x: auto; }
  .dashboard table.matrix { border-collapse: separate; border-spacing: 2px; font-size: .825rem; }
  .dashboard .matrix th { padding: .2rem .4rem; font-weight: 400; color: var(--muted); white-space: nowrap; }
  .dashboard .matrix tbody th { text-align: left; color: var(--text); }
  .dashboard .matrix td { min-width: 2.6rem; padding: .3rem .4rem; border-radius: 4px; text-align: center;
    font-variant-numeric: tabular-nums; }
  .dashboard .matrix td.zero { color: var(--muted); }
  .dashboard .matrix td.right { font-weight: 600; }
  .dashboard .matrix td:hover, .dashboard .matrix td:focus { outline: 2px solid var(--text); outline-offset: -2px; }
  .dashboard .worst { margin: .75rem 0 0; font-size: .875rem; }
  /* The bars grow once when the charts appear */
  .dashboard .bar { transform-origin: left; animation: bar-grow .5s cubic-bezier(.2, .8, .3, 1) backwards; }
  .dashboard .column { transform-origin: bottom; animation: column-grow .5s cubic-bezier(.2, .8, .3, 1) backwards; }
  @keyframes bar-grow { from { transform: scaleX(0); } }
  @keyframes column-grow { from { transform: scaleY(0); } }
  .dashboard .tip { position: fixed; z-index: 10; max-width: 18rem; padding: .35rem .6rem; border: 1px solid var(--line);
    border-radius: 6px; background: var(--surface); color: var(--text); font-size: .825rem; pointer-events: none;
    box-shadow: 0 2px 8px rgb(0 0 0 / .15); }
`;

const percent = (count, total) => (total ? Math.round((100 * count) / total) : 0);

// All text is added with textContent, never as HTML.
function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

// One tooltip for the whole dashboard. Marks that have one carry data-tip and
// can be focused, so the tooltip also works with the keyboard.
const withTooltip = new WeakSet();

function addTooltip(root) {
  const tip = root.appendChild(element("div", "", "tip"));
  tip.hidden = true;
  if (withTooltip.has(root)) return;  // the listeners below find the new tip
  withTooltip.add(root);
  const show = (target, x, y) => {
    const tip = root.querySelector(".tip");
    tip.textContent = target.dataset.tip;
    tip.hidden = false;
    tip.style.left = `${Math.min(x + 12, innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${y + 12}px`;
  };
  const hide = () => { root.querySelector(".tip").hidden = true; };
  root.addEventListener("pointermove", (event) => {
    const target = event.target.closest("[data-tip]");
    if (target) show(target, event.clientX, event.clientY);
    else hide();
  });
  root.addEventListener("pointerleave", hide);
  root.addEventListener("focusin", (event) => {
    const target = event.target.closest("[data-tip]");
    if (!target) return;
    const box = target.getBoundingClientRect();
    show(target, box.left, box.bottom);
  });
  root.addEventListener("focusout", hide);
}

function tile(label, value, note = "") {
  const node = element("div", "", "tile");
  node.append(element("div", label, "tile-label"), element("div", value, "tile-value"));
  if (note) node.append(element("div", note, "tile-note"));
  return node;
}

// A ranked bar chart: one row per item, the count at the end of the bar.
function barChart(title, hint, rows, total, text, className = "") {
  const figure = element("figure", "", className);
  const caption = figure.appendChild(element("figcaption", title));
  caption.append(element("span", hint));
  const table = figure.appendChild(element("table", "", "bars"));
  const max = Math.max(1, ...rows.map(([, count]) => count));
  for (const [label, count] of rows) {
    const row = table.appendChild(element("tr"));
    row.tabIndex = 0;
    row.dataset.tip = text.share(label, count, total);
    row.append(element("th", label));
    row.lastChild.scope = "row";
    const cell = row.appendChild(element("td")).appendChild(element("div", "", "bar-cell"));
    const bar = cell.appendChild(element("span", "", "bar"));
    bar.style.setProperty("--share", count / max);
    bar.setAttribute("aria-hidden", "true");
    cell.append(element("span", count, "value"));
  }
  return figure;
}

// A round number just above the largest value, for the top gridline.
function niceMax(value) {
  const power = 10 ** Math.floor(Math.log10(Math.max(value, 1)));
  return [1, 2, 5, 10].map((step) => step * power).find((step) => step >= value);
}

// New ads per day: one column per day, with gridlines and a table view.
function dayChart(days, text) {
  const format = (day) => new Date(`${day}T00:00:00Z`)
    .toLocaleDateString(text.locale, { day: "numeric", month: "short", timeZone: "UTC" });
  const figure = element("figure", "", "wide");
  const caption = figure.appendChild(element("figcaption", text.days));
  caption.append(element("span", text.daysHint));

  const counts = days.map(([, count]) => count);
  const top = niceMax(Math.max(...counts));
  const plot = figure.appendChild(element("div", "", "plot"));
  plot.setAttribute("aria-hidden", "true");  // the table below has the same values
  for (const value of [top / 2, top]) {
    const line = plot.appendChild(element("div", "", "gridline"));
    line.style.bottom = `${(100 * value) / top}%`;
    line.append(element("span", value.toLocaleString(text.locale)));
  }
  const columns = plot.appendChild(element("div", "", "columns"));
  const highest = counts.indexOf(Math.max(...counts));
  days.forEach(([day, count], index) => {
    const slot = columns.appendChild(element("div", "", "slot"));
    slot.dataset.tip = text.perDay(format(day), count);
    const column = slot.appendChild(element("div", "", "column"));
    column.style.height = `${(100 * count) / top}%`;
    // Only the highest day is labeled; the tooltip and the table have the rest.
    if (index === highest) {
      const cap = slot.appendChild(element("span", count, "cap"));
      cap.style.bottom = `${(100 * count) / top}%`;
    }
  });
  const axis = figure.appendChild(element("div", "", "axis"));
  axis.setAttribute("aria-hidden", "true");
  // Under each column while they fit, otherwise only under the first and the last.
  days.forEach(([day], index) => {
    const labeled = days.length <= 10 || index === 0 || index === days.length - 1;
    axis.append(element("span", labeled ? format(day) : ""));
  });

  const details = figure.appendChild(element("details"));
  details.append(element("summary", text.asTable));
  const table = details.appendChild(element("table"));
  const head = table.appendChild(element("tr"));
  head.append(element("th", text.day), element("th", text.count));
  for (const [day, count] of days) {
    const row = table.appendChild(element("tr"));
    row.append(element("td", format(day)), element("td", count));
  }
  return figure;
}

// Scores from 0 to 1, with the bars on the same 0 to 1 scale, so that a
// short bar really is a bad score. rows: [label, score, shown value, tooltip,
// more cells]. head: the column names, or nothing.
function scoreChart(title, hint, rows, head = null) {
  const figure = element("figure", "", "score");
  const caption = figure.appendChild(element("figcaption", title));
  caption.append(element("span", hint));
  const table = figure.appendChild(element("table", "", "bars"));
  if (head) {
    const row = table.appendChild(element("thead")).appendChild(element("tr"));
    // The bar column has no name; the numbers next to it have.
    for (const name of [head[0], "", ...head.slice(1)]) row.append(element("th", name));
  }
  const body = table.appendChild(element("tbody"));
  for (const [label, score, shown, tip, ...more] of rows) {
    const row = body.appendChild(element("tr"));
    row.tabIndex = 0;
    row.dataset.tip = tip;
    const name = row.appendChild(element("th"));
    name.scope = "row";
    name.append(label);  // a text or an element
    const bar = row.appendChild(element("td")).appendChild(element("div", "", "score-bar"))
      .appendChild(element("span", "", "bar"));
    bar.style.setProperty("--share", score);
    bar.setAttribute("aria-hidden", "true");
    row.append(element("td", shown, "value"));
    for (const cell of more) row.append(element("td", cell, "value"));
  }
  return figure;
}

// The confusion matrix as a table. The color of a cell is its share of the
// row: one hue from light to dark. At most 60 % of the bar color, so the
// numbers stay readable on it in both light and dark mode.
function confusionChart(report, fields, text) {
  const figure = element("figure", "", "wide");
  const caption = figure.appendChild(element("figcaption", text.confusion));
  caption.append(element("span", text.confusionHint));
  const table = figure.appendChild(element("div", "", "scroll")).appendChild(element("table", "", "matrix"));
  const head = table.appendChild(element("thead")).appendChild(element("tr"));
  head.append(element("th", text.corner));
  for (const field of fields) {
    head.appendChild(element("th", text.shortNames[field])).scope = "col";
  }
  const body = table.appendChild(element("tbody"));
  let worst = { count: 0 };
  report.confusion.forEach((counts, row) => {
    const total = counts.reduce((sum, count) => sum + count, 0);
    const line = body.appendChild(element("tr"));
    line.appendChild(element("th", text.shortNames[fields[row]])).scope = "row";
    counts.forEach((count, column) => {
      const cell = line.appendChild(element("td", count));
      if (count === 0) {
        cell.className = "zero";
        return;
      }
      if (row === column) cell.className = "right";
      else if (count > worst.count) worst = { count, row, column };
      const share = total ? count / total : 0;
      cell.style.background = `color-mix(in srgb, var(--bar) ${Math.round(60 * share)}%, transparent)`;
      cell.tabIndex = 0;
      cell.dataset.tip = text.cellTip(text.fieldNames[fields[row]], text.fieldNames[fields[column]], count, total);
    });
  });
  if (worst.count) {
    figure.append(element("p", text.worst(worst.count,
      text.fieldNames[fields[worst.row]], text.fieldNames[fields[worst.column]]), "worst"));
  }
  return figure;
}

// "How good is the classifier?": its test report from app/fields.py.
function modelSection(report, text) {
  const number = (value, digits) => value.toLocaleString(text.locale,
    { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const share = (value) => text.percent(number(100 * value, 1));
  const fields = Object.keys(report.per_field);
  const methods = report.methods;
  const day = new Date(`${report.date}T00:00:00Z`)
    .toLocaleDateString(text.locale, { dateStyle: "long", timeZone: "UTC" });

  const section = element("section", "", "model");
  section.append(element("h2", text.model),
    element("p", text.modelIntro(report.labelled, report.ads, day), "source"));
  const tiles = section.appendChild(element("div", "", "tiles"));
  tiles.append(
    tile(text.finalAccuracy, share(methods.combined.accuracy)),
    tile(text.baseline, share(methods.most_frequent.accuracy)),
    tile(text.confident, share(report.confident.accuracy),
      text.confidentNote(share(report.confident.share), number(report.confident.threshold, 2))),
  );

  const charts = section.appendChild(element("div", "", "charts"));
  charts.append(
    scoreChart(text.methods, text.methodsHint, Object.entries(methods).map(([name, scores]) => {
      let label = text.methodNames[name];
      const tip = text.methodTip(label, share(scores.accuracy), number(scores.macro_f1, 2));
      if (name === "combined") {
        label = element("strong", `${label} (${text.used})`);
      }
      return [label, scores.accuracy, share(scores.accuracy), tip, number(scores.macro_f1, 2)];
    }), [text.method, text.accuracy, "Macro-F1"]),
    scoreChart(text.f1, text.f1Hint, fields.map((field) => [text.fieldNames[field], report.f1_per_field[field],
      number(report.f1_per_field[field], 2),
      text.f1Tip(text.fieldNames[field], number(report.f1_per_field[field], 2), report.per_field[field])])),
    confusionChart(report, fields, text),
  );
  return section;
}

let styled = false;

// Draws the dashboard into root. Call it again after a language change.
export function renderDashboard(root, stats, language) {
  const text = TEXT[language];
  if (!styled) {
    document.head.append(element("style", STYLE));
    styled = true;
  }
  const format = (day) => new Date(`${day}T00:00:00Z`)
    .toLocaleDateString(text.locale, { dateStyle: "long", timeZone: "UTC" });
  const total = stats.ads;
  const levels = Object.fromEntries(stats.levels);

  root.replaceChildren();
  root.classList.add("dashboard");
  root.append(element("h2", text.title),
    element("p", text.source(total, stats.days.length && format(stats.days[0][0]),
      stats.days.length && format(stats.days.at(-1)[0])), "source"));

  const tiles = root.appendChild(element("div", "", "tiles"));
  tiles.append(
    tile(text.ads, total.toLocaleString(text.locale)),
    tile(text.companies, stats.companies.toLocaleString(text.locale)),
    tile(text.remote, text.percent(percent(stats.remote, total))),
    tile(text.entry, text.percent(percent(levels.student + levels.junior, total))),
  );

  const charts = root.appendChild(element("div", "", "charts"));
  charts.append(
    barChart(text.skills, text.skillsHint, stats.skills, total, text),
    barChart(text.cities, text.citiesHint,
      stats.cities.map(([city, count]) => [city === "remote" ? text.remoteCity : city, count]), total, text),
    ...(stats.fields?.length ? [barChart(text.fields, text.fieldsHint(Math.round(stats.field_accuracy * 100)),
      stats.fields.map(([field, count]) => [text.fieldNames[field] ?? field, count]), total, text, "wide")] : []),
    barChart(text.levels, text.levelsHint,
      stats.levels.map(([level, count]) => [text.levelNames[level], count]), total, text, "wide"),
  );
  if (stats.days.length > 1) charts.append(dayChart(stats.days, text));
  root.append(element("p", text.notes, "notes"));
  if (stats.field_report) root.append(modelSection(stats.field_report, text));
  addTooltip(root);
}
