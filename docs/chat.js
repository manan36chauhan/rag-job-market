// The chat: sidebar with earlier chats, messages, and the box to type in.
// The web page and the online demo share this file; app/export_demo.py copies
// it to docs/. Each page only says where its answers come from: startApp().
//
// The chats are stored in the visitor's browser (localStorage), never on a
// server. One chat is { id, turns }, and one turn is a question with its answer:
//   { question, options, answer, sources: [{ name, title, place, url, text }] }
// or, if it failed, { question, options, error: "a key of TEXT" }.

import { citationsIn, copy, element, fillList, iconButton, setUpIcons, setUpTheme, showAnswer,
         sourceItem, sourceText, withoutHalfMarks } from "./ui.js";

const $ = (id) => document.getElementById(id);

// ---------- Texts that both pages need ----------

const TEXT = {
  de: {
    title: "Grab It in Germany",
    skip: "Zum Inhalt",
    menu: "Seitenleiste",
    theme: (name) => `Farben: ${{ system: "System", light: "hell", dark: "dunkel" }[name]}`,
    newChat: "Neuer Chat",
    history: "Verlauf",
    historyNote: "Chats bleiben nur in diesem Browser.",
    deleteChat: (title) => `Chat löschen: ${title}`,
    confirmDelete: (title) => `Diesen Chat löschen?\n\n${title}`,
    deleteAll: "Alle löschen",
    confirmDeleteAll: "Alle Chats löschen? Das lässt sich nicht rückgängig machen.",
    greeting: "Was möchtest du über den Stellenmarkt wissen?",
    question: "Deine Frage",
    send: "Senden",
    stop: "Antwort abbrechen",
    copy: "Kopieren",
    copied: "Kopiert",
    ready: "Die Antwort ist da.",
    thoughts: "So überlegt das Modell gerade",
    sources: (count) => `Quellen (${count})`,
    similar: (count) => `Ähnlichste Anzeigen (${count})`,
    other: (count) => `Weitere geprüfte Anzeigen (${count})`,
    cancelled: "Abgebrochen.",
    retry: "Noch einmal versuchen",
    apply: "Zur Anzeige und bewerben ↗",
    applyLabel: (title) => `${title}: Anzeige öffnen und bewerben (neuer Tab)`,
    readAd: "Anzeige lesen",
    readPage: "Webseite lesen",
    webUnsourced: "Achtung: Die Antwort nennt Webseiten, die das Modell gar nicht abgerufen hat. Diese Angaben sind nicht belegt.",
  },
  en: {
    title: "Grab It in Germany",
    skip: "Skip to content",
    menu: "Sidebar",
    theme: (name) => `Colors: ${{ system: "system", light: "light", dark: "dark" }[name]}`,
    newChat: "New chat",
    history: "History",
    historyNote: "Chats stay in this browser only.",
    deleteChat: (title) => `Delete chat: ${title}`,
    confirmDelete: (title) => `Delete this chat?\n\n${title}`,
    deleteAll: "Delete all",
    confirmDeleteAll: "Delete all chats? This can't be undone.",
    greeting: "What would you like to know about the job market?",
    question: "Your question",
    send: "Send",
    stop: "Stop the answer",
    copy: "Copy",
    copied: "Copied",
    ready: "The answer is ready.",
    thoughts: "What the model is thinking",
    sources: (count) => `Sources (${count})`,
    similar: (count) => `Most similar ads (${count})`,
    other: (count) => `Other ads checked (${count})`,
    cancelled: "Cancelled.",
    retry: "Try again",
    apply: "View the ad and apply ↗",
    applyLabel: (title) => `${title}: open the ad and apply (new tab)`,
    readAd: "Read the ad",
    readPage: "Read the page",
    webUnsourced: "Warning: the answer cites web pages that the model never fetched. Those statements have no source.",
  },
};

// ---------- Stored chats ----------

const MOST_CHATS = 50;  // older ones are dropped

function storedChats() {
  try {
    const chats = JSON.parse(localStorage.getItem("chats"));
    return Array.isArray(chats) ? chats : [];
  } catch {
    return [];
  }
}

// Reads the list again before each change, because another tab may have
// added a chat in the meantime.
function store(change) {
  let chats = change(storedChats()).slice(0, MOST_CHATS);
  while (true) {
    try {
      localStorage.setItem("chats", JSON.stringify(chats));
      return;
    } catch (error) {
      if (chats.length < 2) {
        console.error(error);
        return;
      }
      chats = chats.slice(0, -1);  // the storage is full: drop the oldest
    }
  }
}

const saveChat = (chat) => store((chats) => [chat, ...chats.filter(({ id }) => id !== chat.id)]);
const newChat = () => ({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`, turns: [] });

// ---------- The app ----------

// What a page passes in:
//   text         its own texts, { de, en }; they win over the ones above
//   answer       async (question, { history, options, language, signal, progress, think, show }) =>
//                part of a turn; progress(text) says what is happening, think(text) adds to
//                the model's reasoning, and show(text) shows the answer so far
//   suggestions  () => [{ title, questions, folded }] for the start page
//   options      () => settings kept with the question, such as { web: true }
//   label        (turn) => a line above the answer, or ""
//   modes        { market: function called when that page opens }
//   onLanguage   called after the language changed
export function startApp({ text, answer, suggestions, options = () => ({}), label = () => "",
                           modes = {}, onLanguage = () => {} }) {
  // The saved choice, otherwise the browser's language.
  let language = localStorage.getItem("language") ?? (navigator.language.startsWith("de") ? "de" : "en");
  let mode = "ask";
  let chat = newChat();   // the chat on the screen
  let pending = null;     // the question being answered: { chat, turn, stop, text, thoughts, written, started }
  const t = (key) => text[language][key] ?? TEXT[language][key];
  const root = document.documentElement;
  const phone = matchMedia("(max-width: 52rem)");
  const touch = matchMedia("(pointer: coarse)");

  // ---------- Messages ----------

  // The road and what is happening, or the answer as far as it is written.
  function pendingView() {
    const view = element("div", "", pending.written ? "writing" : "pending");
    view.setAttribute("aria-hidden", "true");  // #announce tells screen readers
    if (pending.written) {
      const body = element("div", "", "answer");
      showAnswer(body, withoutHalfMarks(pending.written), null);
      view.append(body);
    } else {
      view.append(element("div", "", "road"), element("span", pending.text, "progress"),
                  element("span", secondsSince(pending.started), "elapsed"));
      if (pending.thoughts) {
        // Only shown meanwhile and not stored: these are drafts, not the answer.
        const thoughts = element("div", "", "thoughts");
        thoughts.append(element("strong", t("thoughts")), element("p", pending.thoughts.slice(-600)));
        view.append(thoughts);
      }
    }
    return view;
  }
  const secondsSince = (start) => {
    const seconds = Math.round((Date.now() - start) / 1000);
    return seconds ? `${seconds} s` : "";
  };

  function errorView(turn) {
    const view = element("div", "", "failed");
    view.append(element("span", t(turn.error) ?? t("noResponse"), turn.error === "cancelled" ? "" : "error"));
    const retry = element("button", t("retry"), "quiet");
    retry.type = "button";
    retry.addEventListener("click", () => { if (!pending) run(chat, turn); });
    view.append(retry);
    return view;
  }

  // A list of sources that can be folded.
  function sourceList(title, sources, idOf, open) {
    const view = element("details", "", "sources");
    view.open = open;
    const list = element("ul", "", "ads");
    fillList(list, sources.map((source) => sourceItem(source.name, sourceText(source, t), idOf(source.name))));
    view.append(element("summary", title), list);
    return view;
  }

  function answerView(turn, place) {
    const view = element("div", "", "reply");
    const idOf = (name) => `source-${place}-${name}`;
    const cited = citationsIn(turn.answer);
    // Without a language model there are no citations: then all are shown.
    const isNamed = ({ name }) => turn.showAll || cited.has(name);
    const isPage = ({ name }) => name.startsWith("W");
    const named = turn.sources.filter(isNamed);
    const others = turn.sources.filter((source) => !isNamed(source) && !isPage(source));
    const listed = new Map(named.map(({ name, title }) => [name, { id: idOf(name), title }]));

    if (label(turn)) view.append(element("p", label(turn), "hint"));
    if (turn.steps?.length) {
      const steps = element("ol", "", "steps");
      fillList(steps, turn.steps.map(([tool, value]) => {
        const item = element("li", `${t("tools")[tool] ?? tool}${value ? ": " : ""}`);
        if (value) item.append(element("code", value));
        return item;
      }));
      view.append(steps);
    }
    const body = element("div", "", "answer");
    showAnswer(body, turn.answer, listed);
    view.append(body);
    // The model can write [W1] without having searched. Then say so clearly.
    if ([...cited].some((name) => name.startsWith("W") && !listed.has(name))) {
      view.append(element("p", t("webUnsourced"), "error"));
    }
    const copyButton = iconButton("copy", t("copy"), "quiet");
    copyButton.addEventListener("click", () => copy(copyButton.lastChild, turn.answer, t("copied")));
    view.append(copyButton);
    if (named.length) view.append(sourceList(t(turn.showAll ? "similar" : "sources")(named.length), named, idOf, true));
    if (named.some(isPage)) view.append(element("p", t("webNote"), "hint"));
    if (others.length) view.append(sourceList(t("other")(others.length), others, idOf, false));
    return view;
  }

  function turnView(turn, place) {
    const view = element("article", "", "turn");
    // A heading, so that screen readers can jump from question to question.
    view.append(element("h2", turn.question, "question"));
    if (pending?.turn === turn) view.append(pendingView());
    else if (turn.error) view.append(errorView(turn));
    else view.append(answerView(turn, place));
    return view;
  }

  function showChat() {
    const empty = chat.turns.length === 0;
    $("ask-mode").classList.toggle("empty", empty);
    $("welcome").hidden = !empty;
    $("suggestions").hidden = !empty;
    $("thread").replaceChildren(...chat.turns.map(turnView));
    showButtons();
    showNavigation();
    // theme.css gives the last question so much room that it can move to the top.
    $("thread").style.setProperty("--dock", `${$("thread").nextElementSibling.offsetHeight}px`);
  }

  function redrawTurn(turn) {
    const place = chat.turns.indexOf(turn);
    if (place < 0) return;  // another chat is open
    $("thread").children[place].replaceWith(turnView(turn, place));
  }

  function showButtons() {
    $("send").hidden = pending !== null;
    $("stop").hidden = pending === null;
    $("send").disabled = $("question").value.trim() === "";
  }

  // ---------- Asking ----------

  async function run(itsChat, turn) {
    // What was said before, so that the model understands "and in Berlin?"
    const history = itsChat.turns.slice(0, itsChat.turns.indexOf(turn)).filter((earlier) => !earlier.error)
      .map((earlier) => ({ question: earlier.question, answer: earlier.answer })).slice(-10);
    const stop = new AbortController();
    const mine = { chat: itsChat, turn, stop, text: "", thoughts: "", written: "", started: Date.now() };
    pending = mine;
    // Stored now, so that a question isn't lost when the page is closed. It
    // then counts as cancelled until the answer replaces the note.
    turn.error = "cancelled";
    saveChat(itsChat);
    showChat();
    // The question moves to the top, and the answer grows below it without
    // moving the text that is being read.
    $("thread").children[itsChat.turns.indexOf(turn)].scrollIntoView({ block: "start" });

    // Draws at most once per frame, however fast the words arrive.
    let waiting = false;
    const drawSoon = () => {
      if (waiting) return;
      waiting = true;
      requestAnimationFrame(() => {
        waiting = false;
        if (pending !== mine || chat !== itsChat) return;
        // The road stays, or its movement would start again with every word.
        const old = $("thread").children[itsChat.turns.indexOf(turn)].lastElementChild;
        const view = pendingView();
        const road = old.querySelector(".road");
        if (road && !mine.written) old.replaceChildren(road, ...[...view.children].slice(1));
        else old.replaceWith(view);
      });
    };
    const progress = (message) => {
      if (pending !== mine) return;  // stopped, but a download still reports
      mine.text = message;
      mine.thoughts = "";
      mine.written = "";
      $("announce").textContent = message;
      drawSoon();
    };
    const think = (text) => {
      if (pending !== mine) return;
      mine.thoughts += text;
      drawSoon();
    };
    const show = (text) => {
      if (pending !== mine) return;
      mine.written = text;
      drawSoon();
    };
    const timer = setInterval(() => {
      const seconds = $("thread").querySelector(".elapsed");
      if (seconds) seconds.textContent = secondsSince(mine.started);
    }, 1000);
    try {
      const stopped = new Promise((_, reject) => {
        stop.signal.addEventListener("abort", () => reject(new Error("cancelled")));
      });
      const work = answer(turn.question, { history, options: turn.options, language, signal: stop.signal, progress, think, show });
      Object.assign(turn, await Promise.race([work, stopped]));
      delete turn.error;
    } catch (error) {
      if (stop.signal.aborted) {
        turn.error = "cancelled";
      } else {
        console.error(error);
        turn.error = t(error.message) ? error.message : "noResponse";
      }
    } finally {
      clearInterval(timer);
      pending = null;
    }
    if (!mine.deleted) saveChat(itsChat);
    $("announce").textContent = turn.error ? t(turn.error) : t("ready");
    redrawTurn(turn);
    if (mine.written && chat === itsChat) {
      $("thread").children[itsChat.turns.indexOf(turn)].lastElementChild.classList.add("was-written");
    }
    showButtons();
    showNavigation();
  }

  function ask(question) {
    if (pending || !question) return;
    const turn = { question, options: options() };
    chat.turns.push(turn);
    $("question").value = "";
    fitQuestion();
    run(chat, turn);
  }

  // The box grows with the text, up to the height set in theme.css.
  function fitQuestion() {
    $("question").style.height = "auto";
    $("question").style.height = `${$("question").scrollHeight}px`;
    showButtons();
  }

  // Not on phones, where the keyboard would cover half of the screen.
  function focusQuestion() {
    if (!touch.matches) $("question").focus({ preventScroll: true });
  }

  // ---------- Sidebar ----------

  function historyItem(stored) {
    const title = stored.turns[0].question;
    const item = element("li", "", pending?.chat.id === stored.id ? "running" : "");
    const open = element("button", title, "open");
    open.type = "button";
    open.title = title;
    if (mode === "ask" && stored.id === chat.id) open.setAttribute("aria-current", "page");
    open.addEventListener("click", () => openChat(stored.id));
    const remove = iconButton("trash", "", "icon");
    remove.setAttribute("aria-label", t("deleteChat")(title));
    remove.addEventListener("click", () => {
      if (confirm(t("confirmDelete")(title))) deleteChats((id) => id === stored.id);
    });
    item.append(open, remove);
    return item;
  }

  function showNavigation() {
    for (const button of $("modes").children) {
      const isCurrent = button.dataset.mode === mode && !(mode === "ask" && chat.turns.length);
      if (isCurrent) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    }
    const chats = storedChats();
    $("history-section").hidden = chats.length === 0;
    $("history").replaceChildren(...chats.map(historyItem));
  }

  function openChat(id) {
    // Of the chat being answered, the newest version is here, not in the storage.
    if (pending?.chat.id === id) chat = pending.chat;
    else if (chat.id !== id) chat = storedChats().find((stored) => stored.id === id) ?? newChat();
    selectMode("ask");
    $("content").scrollTop = $("content").scrollHeight;
  }

  function deleteChats(isDeleted) {
    if (pending && isDeleted(pending.chat.id)) {
      pending.deleted = true;
      pending.stop.abort();
    }
    store((chats) => chats.filter(({ id }) => !isDeleted(id)));
    if (isDeleted(chat.id)) chat = newChat();
    showChat();
  }

  // On a computer the sidebar can be folded away, on a phone it slides in.
  const isSidebarOpen = () => phone.matches
    ? document.body.classList.contains("side-open") : !root.classList.contains("side-closed");

  function showSidebar(open) {
    if (phone.matches) {
      document.body.classList.toggle("side-open", open);
      $("content").inert = open;
      if (open) $("modes").firstElementChild.focus();
    } else {
      root.classList.toggle("side-closed", !open);
      localStorage.setItem("sidebar", open ? "open" : "closed");
    }
    $("menu").setAttribute("aria-expanded", open);
  }

  function closeOnPhone() {
    if (phone.matches && isSidebarOpen()) showSidebar(false);
  }

  // ---------- Pages and languages ----------

  function selectMode(chosen) {
    mode = chosen;
    for (const { dataset } of $("modes").children) $(`${dataset.mode}-mode`).hidden = dataset.mode !== mode;
    // Each page has its own address, such as ?tab=market, so it can be shared.
    const address = new URL(location.href);
    address.hash = "";
    if (mode === "ask") address.searchParams.delete("tab");
    else address.searchParams.set("tab", mode);
    history.replaceState(null, "", address);

    closeOnPhone();
    showChat();
    $("content").scrollTop = 0;
    if (mode === "ask") focusQuestion();
    modes[mode]?.();
  }

  function suggestionGroup({ title, questions, folded }) {
    const group = element(folded ? "details" : "div", "", "group");
    if (title) group.append(element(folded ? "summary" : "h2", title));
    const buttons = group.appendChild(element("div", "", "examples"));
    for (const question of questions) {
      const button = buttons.appendChild(element("button", question));
      button.type = "button";
      button.addEventListener("click", () => ask(question));
    }
    return group;
  }

  function setLanguage(chosen) {
    language = chosen;
    localStorage.setItem("language", chosen);
    root.lang = chosen;
    for (const node of document.querySelectorAll("[data-text]")) node.textContent = t(node.dataset.text);
    for (const node of document.querySelectorAll("[data-placeholder]")) node.placeholder = t(node.dataset.placeholder);
    for (const node of document.querySelectorAll("[data-label]")) {
      node.setAttribute("aria-label", t(node.dataset.label));
      if (node.tagName === "BUTTON") node.title = t(node.dataset.label);
    }
    for (const button of $("languages").children) {
      button.setAttribute("aria-pressed", button.dataset.language === chosen);
    }
    $("suggestions").replaceChildren(...suggestions().map(suggestionGroup));
    showTheme();
    showChat();  // answers stay in their language, the words around them change
    onLanguage();
  }

  // ---------- Buttons and keys ----------

  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    ask($("question").value.trim());
    focusQuestion();
  });
  $("question").addEventListener("input", fitQuestion);
  $("question").addEventListener("keydown", (event) => {
    // Enter sends, Shift+Enter starts a new line. isComposing: the key only
    // confirms a word in an input method, for example for Japanese.
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    ask(event.target.value.trim());
  });
  $("stop").addEventListener("click", () => {
    pending?.stop.abort();
    focusQuestion();
  });
  // A number in an answer: unfold the list, then show and mark the source.
  $("thread").addEventListener("click", (event) => {
    const cite = event.target.closest("a.cite");
    if (!cite) return;
    event.preventDefault();
    const source = $(cite.getAttribute("href").slice(1));
    source.closest("details").open = true;
    $("thread").querySelector(".marked")?.classList.remove("marked");
    source.classList.add("marked");
    source.tabIndex = -1;
    source.focus({ preventScroll: true });
    source.scrollIntoView({ block: "center" });
  });
  $("modes").addEventListener("click", (event) => {
    const button = event.target.closest("[data-mode]");
    if (!button) return;
    if (button.dataset.mode === "ask") chat = newChat();
    selectMode(button.dataset.mode);
  });
  $("languages").addEventListener("click", (event) => {
    if (event.target.dataset.language) setLanguage(event.target.dataset.language);
  });
  $("delete-all").addEventListener("click", () => {
    if (confirm(t("confirmDeleteAll"))) deleteChats(() => true);
  });
  $("menu").addEventListener("click", () => showSidebar(!isSidebarOpen()));
  $("shade").addEventListener("click", closeOnPhone);
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || !phone.matches || !isSidebarOpen()) return;
    closeOnPhone();
    $("menu").focus();
  });
  phone.addEventListener("change", () => {  // the window became wider or narrower
    document.body.classList.remove("side-open");
    $("content").inert = false;
    $("menu").setAttribute("aria-expanded", isSidebarOpen());
  });
  // A chat was added or deleted in another tab.
  addEventListener("storage", (event) => { if (event.key === "chats") showNavigation(); });

  // ---------- Start ----------

  setUpIcons();
  $("menu").setAttribute("aria-expanded", isSidebarOpen());
  const showTheme = setUpTheme($("theme"), (name) => t("theme")(name));

  // Called by the page when it is ready itself.
  function start() {
    setLanguage(language);
    const wanted = new URLSearchParams(location.search).get("tab");
    const exists = [...$("modes").children].some(({ dataset }) => dataset.mode === wanted);
    selectMode(exists ? wanted : "ask");
  }
  return { t, language: () => language, mode: () => mode, start };
}
