// The search and the CV matching of the demo page. They run in the visitor's
// browser and follow app/db.py, app/hybrid.py, app/ingest.py and app/match.py,
// which explain the reasons behind each step.

const LIBRARY = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2";
// The embedding model of the main project, in a compressed version for browsers.
const MODEL = "Xenova/paraphrase-multilingual-MiniLM-L12-v2";
const MODEL_REVISION = "2c4055b12046f11709e9df2c122e59ffbdc2f900";

const { settings, ads, profiles, recordedOn, answers, exampleDigest, market, web } =
  await (await fetch(new URL("demo-data.json", import.meta.url))).json();
export { ads, profiles, recordedOn, answers, exampleDigest, market, web };

// ---------- Embedding model ----------

let loading; // the promise of the model, so that it is loaded only once

// Downloads the model at the first call. onProgress receives the megabytes so far.
export function loadModel(onProgress = () => {}) {
  loading ??= (async () => {
    const { pipeline } = await import(LIBRARY);
    const loaded = {};
    return pipeline("feature-extraction", MODEL, {
      dtype: "q8",
      revision: MODEL_REVISION,
      progress_callback: ({ status, file, loaded: bytes }) => {
        if (status !== "progress") return;
        loaded[file] = bytes;
        onProgress(Object.values(loaded).reduce((sum, value) => sum + value, 0) / 1e6);
      },
    });
  })();
  // After a failed download, the next call should try again.
  loading.catch(() => { loading = undefined; });
  return loading;
}

// Returns one vector of length 1 per text.
async function embed(texts) {
  const model = await loadModel();
  return (await model(texts, { pooling: "mean", normalize: true })).tolist();
}

// Both vectors have length 1, so this is their cosine similarity.
const similarity = (a, b) => a.reduce((sum, value, i) => sum + value * b[i], 0);

// ---------- Text helpers ----------

// Finds a word or name that isn't part of a longer word. JavaScript's \b and \w
// don't know umlauts, so letters and digits are listed as \p{L} and \p{N}.
// "before" and "after" are further characters that must not touch the word.
function containsWord(text, word, before = "", after = "") {
  const escaped = word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return new RegExp(
    `(?<![\\p{L}\\p{N}_${before}])${escaped}(?![\\p{L}\\p{N}_${after}])`, "iu").test(text);
}

const extractSkills = (text) =>
  settings.skills.filter((skill) => containsWord(text, skill, "", "+"));

// Returns the names a question may use for a location: Munich and München for both.
// An ad can name several places, such as "Cologne; Dusseldorf".
function cityNames(location) {
  return location.split(/[;/]/).flatMap((place) => {
    const parts = place.split(/[,|]/).map((part) => part.trim());
    const city = parts.find((part) => part && !settings.countries.includes(part));
    if (!city || settings.remoteLocations.includes(city)) return [];
    const name = city.split(/ am | an der | bei /)[0];
    const english = Object.keys(settings.cityNames).find((key) => settings.cityNames[key] === name);
    return [name, settings.cityNames[name] ?? name, english ?? name];
  });
}

// Returns the ads in a city that the text names.
const adsInCity = (text) => ads.filter((ad) =>
  !settings.remoteLocations.includes(ad.location) &&
  cityNames(ad.location).some((name) => containsWord(text, name, "-", "-")));

// ---------- Keyword search and hybrid search (app/hybrid.py) ----------

// Lowercase words, keeping "c++" and "c#" together. Python's \w matches the
// same characters as [\p{L}\p{N}_].
const tokenize = (text) =>
  text.toLowerCase().match(/[\p{L}\p{N}_][\p{L}\p{N}_+#]*/gu) ?? [];

const keywordText = (ad) => `${ad.title} ${ad.title} ${ad.description}`;

function countWords(words) {
  const counts = new Map();
  for (const word of words) counts.set(word, (counts.get(word) ?? 0) + 1);
  return counts;
}

// BM25: returns the items whose text contains a word of the query, best first.
function bm25Ranking(items, textOf, query) {
  const words = items.map((item) => tokenize(textOf(item)));
  if (!words.length) return [];
  const averageLength = words.reduce((sum, text) => sum + text.length, 0) / words.length || 1;
  const documentFrequency = countWords(words.flatMap((text) => [...new Set(text)]));
  const queryWords = [...new Set(tokenize(query))];
  const { k1, b } = settings.bm25;

  const scored = items.map((item, i) => {
    const counts = countWords(words[i]);
    const length = 1 - b + b * words[i].length / averageLength;
    let score = 0;
    for (const word of queryWords) {
      const count = counts.get(word);
      if (!count) continue;
      const foundIn = documentFrequency.get(word);
      const idf = Math.log(1 + (items.length - foundIn + 0.5) / (foundIn + 0.5));
      score += idf * count * (k1 + 1) / (count + k1 * length);
    }
    return { item, score };
  });
  // sort keeps the order of equal scores, as in Python.
  return scored.filter(({ score }) => score > 0)
    .sort((x, y) => y.score - x.score).map(({ item }) => item);
}

// Reciprocal rank fusion of the top results of both rankings.
function fuseRankings(vector, keyword) {
  const points = new Map();
  for (const ranking of [vector, keyword]) {
    ranking.slice(0, settings.fusionDepth).forEach((item, i) =>
      points.set(item, (points.get(item) ?? 0) + 1 / (settings.rrfK + i + 1)));
  }
  const fused = [...points.keys()].sort((x, y) => points.get(y) - points.get(x));
  return [...fused, ...vector.filter((item) => !points.has(item))];
}

// ---------- Search ----------

export async function searchAds(question, limit = 5) {
  const [vector] = await embed([question]);
  const inCity = adsInCity(question);
  const byMeaning = ads
    .filter((ad) => !inCity.length || inCity.includes(ad) || settings.remoteLocations.includes(ad.location))
    .map((ad) => ({ ad, score: Math.max(...ad.vectors.map((v) => similarity(v, vector))) }))
    .sort((a, b) => b.score - a.score);
  const byKeywords = bm25Ranking(byMeaning, ({ ad }) => keywordText(ad), question);
  return fuseRankings(byMeaning, byKeywords).slice(0, limit);
}

// ---------- CV matching ----------

// Splits a CV into passages that fit the model, each starting with the header.
function splitIntoChunks(header, text, countTokens) {
  const budget = settings.maxTokens - countTokens(header);
  const pieces = text.split(/\n|(?<=[.!?])\s+/)
    .flatMap((sentence) => countTokens(sentence) <= budget ? [sentence] : sentence.split(/\s+/));
  const chunks = [];
  let current = [];
  let used = 0;
  for (const piece of pieces) {
    const size = countTokens(piece);
    if (current.length && used + size > budget) {
      chunks.push(`${header}\n${current.join(" ")}`);
      current = [];
      used = 0;
    }
    current.push(piece);
    used += size;
  }
  if (current.length) chunks.push(`${header}\n${current.join(" ")}`);
  return chunks;
}

export async function matchJobs(profile, city = "", limit = 5) {
  const { tokenizer } = await loadModel();
  const passages = await embed(
    splitIntoChunks("Profil", profile, (text) => tokenizer.tokenize(text).length));
  const profileSkills = extractSkills(profile);
  const inCity = city ? adsInCity(city) : [];

  return ads.map((ad) => {
    // For each CV passage the closest passage of the ad, then the average of the best.
    const best = passages
      .map((passage) => Math.max(...ad.vectors.map((v) => similarity(v, passage))))
      .sort((a, b) => b - a)
      .slice(0, settings.bestPassages);
    const textScore = best.reduce((sum, value) => sum + value, 0) / best.length;
    const skills = extractSkills(`${ad.title}\n${ad.description}`);
    const shared = skills.filter((skill) => profileSkills.includes(skill));
    const locationFits = city !== "" &&
      (inCity.includes(ad) || settings.remoteLocations.includes(ad.location));
    return {
      ad,
      shared,
      missing: skills.filter((skill) => !shared.includes(skill)),
      locationFits,
      score: settings.similarityWeight * textScore
        + settings.skillWeight * (skills.length ? shared.length / skills.length : 0)
        + settings.locationWeight * locationFits,
    };
  }).sort((a, b) => b.score - a.score).slice(0, limit);
}
