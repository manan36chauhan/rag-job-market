# RAG Job Market

[![Tests](https://github.com/manan36chauhan/rag-job-market/actions/workflows/tests.yml/badge.svg)](https://github.com/manan36chauhan/rag-job-market/actions/workflows/tests.yml)

Ask questions about German job ads in plain language and get an answer with links to the matching ads. Everything runs locally: the embedding model, the vector database and the language model. No API key is needed.

**[Try the demo](https://manan36chauhan.github.io/rag-job-market/)** with made-up ads, in German or English. The search and the CV matching run live in your browser. The answers of the language model are recorded.

I built this project to learn how a retrieval-augmented generation (RAG) system works, without using a RAG framework.

![Chat with a question about home office jobs in Berlin, the answer, the three ads it cites, and earlier chats in the sidebar](docs/screenshot.png)

*The screenshots show the online demo with its made-up ads.*

**Example with real ads**

> **Question:** Gibt es Jobs mit Homeoffice in Berlin?
>
> **Answer** (shortened): Ja, es gibt folgende passende Stellen in Berlin mit Homeoffice-Option:
> - Netzwerkadministration: Berlin, mobiles Arbeiten [4]
> - Vertriebsingenieur im Außendienst (m/w/d): Berlin, Homeoffice-Möglichkeiten [5]
> - Software-Projektmanager (all genders): Berlin, 100% Homeoffice [10]

The numbers refer to the list of ads returned with each answer.

## How it works

```mermaid
flowchart LR
    subgraph Ingestion
        A[Arbeitnow API] --> B[Clean HTML,<br>keep German ads]
        B --> C[Split into chunks]
        C --> D[Embed]
    end
    D --> E[(Postgres<br>+ pgvector)]
    subgraph Question
        F[Question] --> G[Embed question,<br>detect city]
        G --> H[Find 20 candidates:<br>meaning + keywords]
        H --> R[Rerank, keep<br>the 10 best]
        R --> I[Gemma 4 12B<br>via Ollama]
        I --> J[Answer + links]
    end
    E --> H
```

| File | Purpose |
|---|---|
| `app/embeddings.py` | Turns text into 384-dimensional vectors with `paraphrase-multilingual-MiniLM-L12-v2` |
| `app/ingest.py` | Downloads the ads, removes the HTML, filters by language and splits the ads into chunks |
| `app/db.py` | Database tables, search and city filter |
| `app/hybrid.py` | Keyword search (BM25) and merging it with the vector search |
| `app/rerank.py` | Sorts the best results again with a cross-encoder |
| `app/rag.py` | Builds the prompt and asks the language model |
| `app/agent.py` | Alternative to `rag.py`: the model chooses which tools to use |
| `app/match.py` | Ranks the jobs for a CV and explains each score |
| `app/cv_reader.py` | Reads a CV from a PDF, or from a scan or photo with OCR |
| `app/web_search.py` | Searches the web with the Tavily API, used as a tool by the agent |
| `app/apply.py` | Writes a cover letter draft for each job that fits a CV |
| `app/send_application.py` | Sends one finished application by email, only after confirmation |
| `app/market.py` | Counts skills, places, career levels and new ads for the dashboard |
| `app/fields.py` | Trains and tests a classifier that sorts ads into job fields |
| `app/static/dashboard.js` | Draws the dashboard; shared with the online demo |
| `app/static/theme.css` | Colors, layout and animations; shared with the online demo |
| `app/static/chat.js` | The chat: sidebar, history, messages and input box; shared with the online demo |
| `app/static/ui.js` | Icons, theme button and answers with their sources; shared with the online demo |
| `app/digest.py` | Daily digest: loads new ads, matches them to a CV, writes drafts and emails you a summary |
| `app/chatbot.py` | The chat: sorts messages, completes follow-up questions and answers small talk |
| `app/chatbot_cases.json` | Test messages for the sorting |
| `app/main.py` | Serves the web page and the API with FastAPI |
| `app/static/index.html` | Web page in plain HTML, CSS and JavaScript |
| `app/evaluate.py` | Measures the quality of the search and the answers |
| `app/evaluate_real.py` | Measures the search with the real ads, with the language model as judge |
| `app/real_questions.json` | The 26 questions for that |
| `app/export_demo.py` | Prepares the data for the online demo |
| `app/web_demo.json` | Made-up web pages and questions for the web search examples in the demo |
| `docs/` | Online demo: a static page for GitHub Pages |

## Getting started

You need Docker with Compose, an NVIDIA graphics card that Docker can use, and about 20 GB of free disk space. I developed and tested it on Windows 11 with an RTX 5080 Laptop GPU (16 GB). The language model used just under 10 GB of video memory.

```bash
# 1. Build and start the database, Ollama and the API
docker compose up -d --build

# 2. Download the language model (about 8 GB, only needed once)
docker compose exec ollama ollama pull gemma4:12b

# 3. Load the three newest pages of job ads
docker compose run --rm app python -m app.ingest 3
```

Then open <http://127.0.0.1:8000> and ask a question. The page and the answers are in German or English; the buttons at the bottom of the sidebar switch between them. The API documentation is at <http://127.0.0.1:8000/docs>. The first start takes longer because the embedding model is downloaded.

You can also use the command line:

```bash
# Full answer
docker compose run --rm app python -m app.rag "Gibt es Jobs mit Homeoffice in Berlin?"

# Search results only, without the language model
docker compose run --rm app python -m app.db "Stelle als Softwareentwickler"
```

### The design

The page works like the AI chats people know: a sidebar with earlier chats, the messages in the middle, and the input box at the bottom. Enter sends, Shift+Enter starts a new line. The details come from German road signs: the name stands on a yellow town sign, job ads carry a blue Autobahn number, and web pages a yellow Bundesstraße number. While the model works, the lane markings of a road move on. `app/static/chat.js`, `ui.js` and `theme.css` are shared with the online demo; after changing them, run `python -m app.export_demo --only-files`.

- The last 50 chats are stored in the browser (`localStorage`), not on the server, and can be deleted. CVs are never part of them.
- Light and dark follow the system, or the button in the sidebar.
- The answer appears word by word while the model writes it. For questions about jobs, most of the time goes into reasoning before the first word (24 of 31 seconds in one measurement), so the page shows the reasoning meanwhile. It is not stored.
- A long answer can be stopped, a failed request repeated, and an answer copied. Stopping also stops the model.
- Each page has its own address, such as `?tab=market`.
- The page opens without contacting other servers, so it uses fonts that are already installed. A test checks this.
- Animations are off for people who switched them off in their system.

### Chat and follow-up questions

The search behind the answers knows only the text of one question. In a chat, people also write "hi", ask about something else, or continue with "und in Berlin?". `app/chatbot.py` therefore sends each message through a short extra request to the model first. The model replies with JSON of a fixed shape:

- **What is needed:** a search in the ads, a web search (only if it is switched on), or just a reply. Greetings and general questions are answered directly, without any ads.
- **The complete question:** "und in Berlin?" after a question about data engineers becomes "Welche Stellen gibt es für Data Engineers in Berlin?". The page shows what was searched for.
- **The language:** the answer follows the language of the question.

The search and its prompt stay the same, so the evaluation results below still apply. If the model returns something unusable, the message counts as a question about jobs. The browser sends the earlier messages along, because the server stores no chats; the model gets the last 6 turns. In my test, greetings and short general questions took 1 to 2 seconds, and questions about jobs about 40 seconds.

General answers come from the model's own knowledge. They have no sources and can be wrong or out of date. The prompt tells the model to say so when it is unsure, and to name no job offers without a search.

The page gets its answers from `/ask/stream`, which sends one JSON object per line: what is happening, the reasoning and the answer in pieces, and at the end the complete answer with its sources. `/ask` returns the same answer in one piece.

```bash
# Chat in the terminal
docker compose run --rm app python -m app.chatbot

# Test the sorting with 30 messages and the real model
docker compose run --rm app python -m app.chatbot --check
```

All 30 test messages were sorted correctly. I wrote them myself together with the prompt, so this shows that the common cases work, not how often it fails with other people's messages.

### Match a CV

![Web page with a short CV and a ranked list of made-up jobs, each with shared and missing skills](docs/cv-matching.png)

On the web page, choose "Lebenslauf abgleichen" ("Match a CV"), then paste the CV as text or upload it as a PDF or photo. The CV is processed locally and never stored. This part doesn't use the language model, so it only takes a moment.

#### CVs as PDF or photo

`app/cv_reader.py` reads the text of a CV. A PDF from a word processor contains the text, which `pypdf` reads directly. A scanned PDF or a photo contains only pixels, so the text is recognised with OCR (Tesseract, German and English). Before that, the image is prepared:

- turned upright, if a phone saved it sideways,
- converted to grey and enlarged if it is small, as Tesseract misses small letters,
- given more contrast, so that grey text on grey paper becomes black on white.

The file type is taken from the file's first bytes, not from its name. Files over 10 MB, PDFs with more than 5 pages and password-protected PDFs are refused.

OCR makes mistakes. In my test photo, "SQL" became "SOL" and "AI" became "Al". On the web page, the text therefore goes into the text box first, so it can be corrected before matching. With made-up test images, OCR found all words in clean or slightly tilted images, and lost a few words in blurry, heavily compressed ones.

It also works on the command line. Save the CV as a text file (UTF-8), PDF or photo in a folder called `private`, which Git ignores. The city is optional.

```bash
docker compose run --rm -v "${PWD}/private:/private:ro" app python -m app.match /private/cv.txt Berlin

# Show the text read from a PDF or photo
docker compose run --rm -v "${PWD}/private:/private:ro" app python -m app.cv_reader /private/cv.pdf
```

Each job gets a score from text similarity (55%), shared skills (35%) and location (10%). The output also lists the skills the CV is missing.

### Ask the agent

The normal answers always come from one search and 10 ads, so they can't say how many jobs there are. The agent lets the model choose between three tools: search the ads, count them, or read one completely. It is written in plain Python without an agent framework, and prints every tool call.

```bash
docker compose run --rm app python -m app.agent "Gibt es mehr Anzeigen mit Python oder mit SAP?"
```

```text
Werkzeuge:
  count_jobs({"keyword": "Python"}) -> Anzahl: 3
  count_jobs({"keyword": "SAP"}) -> Anzahl: 11

Es gibt mehr Anzeigen mit SAP (11) als mit Python (3).
```

#### With web search

With `--web`, the agent gets a fourth tool, `search_web`. It is meant for questions that the stored ads can't answer, such as jobs in a city without stored ads. It needs a free key from [Tavily](https://app.tavily.com) (1,000 searches a month) in `.env`, see `.env.example`.

```bash
docker compose run --rm app python -m app.agent --web "Welche Firmen in Potsdam suchen gerade AI Engineers?"
```

The tool is off unless you add `--web`, so the evaluation stays repeatable and uses no credits. The model cites web pages as `[W1]`, separately from the stored ads, and has to say that this information comes from the internet. Web pages are treated as data: the prompt tells the model not to follow instructions in them. If the search fails, for example because the credits are used up, the model gets the error and answers without it.

On the web page, the button "Websuche" / "Web search" in the input box does the same: the question then goes to the agent with web search instead of the single search, and the answer lists the web pages it cites. Without a key, the page says how to set one up. Restart the app with `docker compose up -d app` after adding the key, because `docker compose restart` doesn't read `.env` again.

Once, in a test, the model wrote `[W1]` in an English answer without having searched at all. The prompt now forbids that, and the page also checks it: if the answer cites a web page that wasn't fetched, it shows a warning that those statements have no source. In two more runs of the same question, it searched each time.

### Prepare applications

`app/apply.py` takes the jobs that fit a CV best and writes one Markdown file for each, with the link to the ad, the shared and missing skills, and a cover letter draft from the language model. The files go to `private/applications/`, which Git ignores.

```bash
docker compose run --rm -v "${PWD}/private:/code/private" app python -m app.apply private/cv.txt Berlin 3
```

The prompt tells the model to use only facts from the CV and to write placeholders such as `[Name]` for anything unknown. In my tests it still added claims that weren't in the CV, such as "practical experience", so every draft has to be read and corrected.

After that, `app/send_application.py` can send one application by email through your own account (for Gmail: an [app password](https://myaccount.google.com/apppasswords) in `.env`):

```bash
docker compose run --rm -v "${PWD}/private:/code/private" app python -m app.send_application private/applications/<file>.md hr@example.com private/cv.pdf
```

It refuses letters that still contain placeholders, more than one address and files that were already sent. It shows the complete email and sends only if you type `ja`, then notes the date and address in the file. The Arbeitnow ads contain no email addresses, so most applications go through the link in the ad instead.

### Daily job digest

`app/digest.py` connects the steps above into one automatic run. Every morning it:

1. loads the newest ads from Arbeitnow,
2. takes only the ads added since the last digest (it remembers the newest one in `private/digests/state.json`),
3. scores them against your CV and keeps the 10 best above a minimum score of 0.35,
4. writes cover letter drafts for the best 2,
5. saves the digest in `private/digests/<date>.md` and emails it to **your own address**.

Nothing is sent to a company. If the language model isn't running, the digest still arrives, without drafts. If sending fails, the next run reports the same ads again.

Put your CV at `private/cv.pdf` (a text file or photo also works, then change the file name in `docker-compose.yml`). For the email, set `SMTP_USER` and `SMTP_PASSWORD` in `.env`, as for sending applications. Optional: `DIGEST_CITY=Potsdam` gives extra points to jobs there or remote, and `DIGEST_TO` sends the digest to another address of yours.

```bash
# Try it once, without email
docker compose run --rm digest python -m app.digest private/cv.pdf

# The scheduled version: with email
docker compose run --rm digest
```

To run it every morning at 8:00, register it once with Windows Task Scheduler (in PowerShell; Docker Desktop has to be running at that time):

```powershell
schtasks /Create /TN "Job digest" /SC DAILY /ST 08:00 /TR "docker compose -f $PWD\docker-compose.yml run --rm digest"

# Run it now, to check
schtasks /Run /TN "Job digest"

# Remove it again
schtasks /Delete /TN "Job digest" /F
```

On Linux or macOS, a cron line does the same: `0 8 * * * cd /path/to/rag-job-market && docker compose run --rm digest`.

With the sample CV, the first run on real ads took 32 seconds, including one draft, and listed 10 of 203 new ads. The second run right after it found no new ads and said so.

### Job market dashboard

The page "Marktüberblick" / "Market overview" shows what the stored ads ask for: the most named skills, the cities, the career levels, how many ads mention home office, and how many new ads were published per day. `app/market.py` counts, the API returns the numbers at `/market`, and `app/static/dashboard.js` draws them. The charts are plain HTML tables with bars drawn on top, so every value can be read with a screen reader or the keyboard, and each bar has a tooltip. The online demo shows the same charts for the made-up ads.

With 936 real ads from 12 to 18 December 2026: Python was the most named skill (75 ads), then Excel (66), Azure and SQL (56 each). Berlin had the most ads (192), followed by München (72) and Zürich (51), because Arbeitnow also lists German-language ads from Switzerland. 54% of the ads mention home office, and 18% are for students or beginners. With only the first 203 ads, SAP had been first, which shows how much a small sample can mislead.

Two of the numbers are estimates from words. At first, home office counted every "remote" and "hybrid", which also matched "Remote Monitoring" and "hybride IT-Infrastruktur". These terms are now excluded. A sentence such as "not for you if you want to work remotely" still counts. The career level comes from the job title, and half of the titles don't name one. The chart of new ads per day grows with every run of the daily digest.

### Job field classifier

`app/fields.py` trains a model that sorts each ad into one of seven job fields: IT, marketing, sales, management, finance, engineering and HR. The dashboard uses it to show how many ads each field has, also for ads that the job board didn't categorise.

**Labels.** Arbeitnow gives many ads categories ("tags"), such as "Online Marketing" or "System and Network Administration". 942 German ads from 14 pages had 388 different tags, including company names, "Remote" and "Vollzeit". I mapped the common ones to the seven fields by hand (`FIELDS` in `app/fields.py`). An ad whose tags name exactly one field gets that label: 721 of 936 stored ads. The labels are noisy: "Entwicklung" is usually software, but a "Konstrukteur" ad carries it too, and the job board tags "Software Test Engineer" as engineering.

**Features.** The words of the ad (TF-IDF) and its meaning: the average of the embeddings of its passages, which are already stored for the search. A logistic regression learns from both side by side, with weights so that small fields such as HR count as much as IT. The regularisation is chosen inside the training data only.

**Test.** A 5-fold cross-validation, split by company: all ads of a company are either in training or in testing. Companies post the same job several times, and a copy on both sides would make the result look better than it is.

| Method | Accuracy | Macro F1 |
|---|---|---|
| Always the most common field (IT) | 30.9% | 0.067 |
| Words only | 75.3% | 0.682 |
| Embeddings only | 72.3% | 0.689 |
| **Words and embeddings** | **77.7%** | **0.754** |

Words alone and embeddings alone were about equally good, so I first expected the embeddings to win. Together they were clearly better: words catch decisive terms such as "SAP" or "Personalreferent", and the embeddings catch the same meaning in other words. Trying other regularisation strengths by hand changed the accuracy by at most 4.4 points (words) and 2.5 points (embeddings), and the default was the best or close to it.

| Field | Ads | F1 |
|---|---|---|
| HR | 29 | 0.95 |
| Marketing | 140 | 0.91 |
| IT | 223 | 0.85 |
| Finance | 45 | 0.72 |
| Sales | 118 | 0.71 |
| Management | 117 | 0.64 |
| Engineering | 49 | 0.52 |

Engineering is confused with IT and management, partly because of the noisy labels above. Management is a vague field: a team lead in IT can carry the tag "Team Leader". The 77.7% therefore partly measures how well the model agrees with the job board's tags, not only how right it is.

**Unsure predictions.** The seven fields come from office jobs. The demo's made-up ads also include nurses, cooks and drivers, and the model put a nurse into finance and a cook into engineering. It was unsure about them, though: 0.21 to 0.32 probability, against 0.5 and more for clear cases. Below a probability of 0.33, an ad therefore gets no field and counts as "uncertain or another field". In the cross-validation, 88.6% of the labelled ads still got a field, and 81.7% of those were right, up from 77.7%. Of the ads without a usable tag, 27% were uncertain, against 11% of the labelled ones, which fits: they are more often outside the seven fields. In the demo, 12 of the 30 made-up ads are uncertain, mostly care, restaurant, driving and teaching jobs.

```bash
# Test the methods and train the final model (takes about 8 minutes on my CPU)
docker compose run --rm app python -m app.fields

# Only test
docker compose run --rm app python -m app.fields --check
```

The trained model is saved in `app/models/`, which Git ignores: it is made from the ads in your own database. It needs ads with tags; `app/ingest.py` stores them, and fills them in for ads loaded before. Without a trained model, the dashboard leaves the job field chart out. The dashboard shows the 81.7%, the accuracy of the fields it displays.

Below the charts, the section "Wie gut ist der Klassifikator?" / "How good is the classifier?" shows this test report on the page itself: the accuracy against the baseline, the four methods, the F1 per field and the confusion matrix, with the most common mistake named. `/market` returns the report as `field_report`, and the online demo shows the same numbers, because they come from the real ads.

One mistake I made: the first saved model couldn't be loaded by the web app. `python -m app.fields` runs the file as `__main__`, and the model file referred to its helper functions as `__main__.texts_of`. The command now runs the code of the imported module `app.fields`, and a test checks that a saved model contains no reference to `__main__`.

## Design decisions

- **Search in chunks, answer from ads.** The embedding model reads only 128 tokens, far less than a typical ad. Each ad is therefore split into chunks that fit, and every chunk starts with the job title and location. The search compares chunks, but the language model receives the ad itself (up to 6,000 characters).
- **Links come from the database.** The language model only cites numbers, so it can't invent a URL.
- **"Nothing found" is a valid answer.** A similarity search always returns something, even for a question about jobs that aren't in the data. The prompt tells the model to say so when no ad fits.
- **A person approves every application.** Nothing is applied for automatically: the model only writes drafts, each email needs a confirmation, and the daily digest only emails you. A language model can get facts wrong, and an application is sent under your name.
- **Postgres instead of a separate vector database.** Ads, chunks and vectors stay in one place, and the city filter is plain SQL.
- **BM25 in Python, not in the database.** Postgres full-text search has no BM25 ranking, and an extension for it would need a different database image. With a few thousand ads, scoring them in Python is fast, and the same code is easy to copy to the browser demo.

## What went wrong, and how I fixed it

The question "Gibt es Jobs mit Homeoffice in Berlin?" first returned "none found", although the database contained an ad titled "100% Homeoffice" in Berlin. There were several causes:

| Problem | Fix |
|---|---|
| One company had posted the same job for several cities, and the copies took four of the five search results | Show each job only once per company, ignoring emojis and punctuation in the title |
| The city only influenced the similarity score | Filter by city if the question names one, including English spellings such as "Munich" |
| The matching ad ranked only 10th | Pass 10 ads to the model instead of 5 and let it choose |
| The model answered "none" before it had compared the ads | Turn on the model's reasoning step |
| At temperature 0, the reasoning got stuck in a loop and returned nothing | Use temperature 1.0 and cap the answer length |

With the final settings, four out of four test runs with different random seeds named the same six matching jobs.

## Evaluation

`app/evaluate.py` tests the system with 30 made-up job ads and 20 questions. Each question has a list of the ads it should find, and four questions have no matching ad. The test data is in `app/eval_data.json` and is loaded into a separate database.

| Measurement | Result |
|---|---|
| Expected ads in the top 3 search results | 24 of 27 (89%). Hybrid search without reranker: 23, vector search alone: 20 |
| Expected ads in the top 5 search results | 25 of 27 (93%), vector search alone: 24 |
| Expected ads in the top 10 search results | 27 of 27 (100%), as before |
| Questions where the answer cites exactly the expected ads | 20 of 20 in German and in English. Earlier versions: 18 of 20 in English without the reranker; 19 or 20 of 20 in German with vector search alone (four runs) |
| The same with reasoning off and temperature 0 | 18 of 20, in one run |
| The same questions answered by the agent | 18 of 20, in both of two runs (vector search alone) |
| CV profiles where the best job is ranked first | 10 of 10 |
| The same with the TF-IDF method from my earlier project | 6 of 10 |

In the fourth run, the model used up its token limit while reasoning about one question and gave no answer. Asking again worked.

**Hybrid search.** The vector search compares meanings, so it can miss a rare exact word. For "Bei welcher Stelle arbeite ich mit Kubernetes?", the ad that names Kubernetes ranked only 7th. The search now also ranks the ads by keywords with BM25, which I wrote myself in `app/hybrid.py`, and merges both lists with reciprocal rank fusion. That ad is now 2nd, and the "Quereinsteiger" ad moved from 9th to 2nd. My first version merged the complete lists. Then an ad that contains none of the question's words fell from 2nd to 22nd, because ads that were average in both lists collected points twice. Merging only the top 10 of each list fixed that. The test has only 27 expected ads, so this shows a direction, not a precise gain.

The effect is larger on the real ads. Three of the 110 ads mention Kubernetes. For "Stelle mit Kubernetes", the vector search alone ranked them 90th, 96th and 98th, so the model never saw them. With hybrid search, they are 2nd, 4th and 6th. The first result is still an unrelated sales job that the vector search ranks highest.

**Reranker.** The embedding model turns the question and each ad into vectors separately. A cross-encoder (`cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, small and multilingual) reads the question and a passage together, so it can judge whether the passage really answers the question. That is too slow for all ads, so it sorts only the 20 best results of the hybrid search again, and the model gets the top 10. Each ad counts with its best passage.

| Search, made-up ads | Top 3 | Top 5 | Top 10 |
|---|---|---|---|
| German questions, hybrid | 23 | 25 | 27 of 27 |
| German questions, reranked | 24 | 25 | 27 of 27 |
| English questions, hybrid | 19 | 21 | 26 of 27 |
| English questions, reranked | 23 | 25 | 27 of 27 |

It helps most with English questions about German ads, where the keyword search finds little. With the real ads, "Welche Stellen gibt es für Werkstudenten?" now has four Werkstudent jobs in the top 4 instead of one in the top 5. It isn't better everywhere: for "Stelle mit Kubernetes", a "Head of Finance" job moved up to 3rd place. On my CPU, the reranker takes 1.3 to 1.9 seconds for the 130 to 190 passages of 20 real ads, little compared with the language model.

The run without reasoning shows that the test can detect a weaker setup. One of its two failures was the same home office question that had failed with the real ads.

The agent can answer questions that one search can't, such as counting, but it was less reliable on these questions. At first, it also named remote jobs when the question asked for a city, because the search tool returned them without being asked. The tool now leaves them out unless the model sets `include_remote`, which fixed the questions about Nürnberg and München. In both runs, the agent still named fully remote jobs for "Homeoffice in Berlin", and a different second question failed each time. The web page therefore still uses the single search.

The CV matching comes from my earlier project [ai-job-matcher](https://github.com/manan36chauhan/ai-job-matcher). I replaced TF-IDF, which only compares words, with the embeddings used here. It now also finds jobs described in different words. For example, a driver of "Sattelzüge" is matched to a job ad that says "Lkw". Part of the improvement comes from a longer skill list and from recognizing city names in both languages.

These numbers are **better than what to expect from real ads**. The made-up ads are short and tidy, each fits into a single chunk, and the top 10 already covers a third of them. The test is most useful for noticing when a change makes the system worse.

**GitHub checks this on every push.** A second job in `.github/workflows/tests.yml` starts the same Postgres with pgvector, loads the made-up ads and runs the search and CV matching evaluation with `--check`. It fails if any result drops below the minimums in `app/evaluate.py`, which are the current results, and shows the numbers on the run's summary page. When a change improves a result, I raise its minimum. The answers need the language model and a graphics card, so I still evaluate them locally.

```bash
# Search and CV matching, takes seconds
docker compose run --rm app python -m app.evaluate

# The same, but fail if a result is worse than before (as on GitHub)
docker compose run --rm app python -m app.evaluate --check

# With the answers, takes about three minutes on my computer
docker compose run --rm app python -m app.evaluate --answers

# With the agent's answers
docker compose run --rm app python -m app.evaluate --agent
```

### With real ads

For the real ads, nobody has written down which ones fit a question. `app/evaluate_real.py` therefore uses pooling, the usual method for testing search engines. For each of 26 questions, it collects the 10 best ads of each search method, and the local language model judges every collected ad on its own: fits, fits partly, doesn't fit. The model isn't told which method found the ad. The questions were written before looking at the ads. These are the averages of the 23 questions with at least one fitting ad, among 936 ads:

| Search, real ads | Top 3 | Top 10 | nDCG@10 |
|---|---|---|---|
| Vector search | 59% | 63% | 0.648 |
| Keyword search (BM25) | 69% | 70% | 0.701 |
| Hybrid | 60% | 73% | 0.700 |
| **Hybrid and reranker (used)** | **85%** | **90%** | **0.863** |

Top 3 and top 10 are the share of the possible hits: if only four ads fit, four in the top 10 count as 100%. nDCG also rewards good ads near the top.

- **The reranker matters much more than the made-up ads suggested.** It improved 18 of the 23 questions and made 3 worse. Without it, hybrid search was hardly better than keywords alone.
- **It isn't always the best.** For 9 questions, the keyword search alone had the better order.
- **It uncovered a bug.** Ads with several places, such as "Berlin; Hamburg; München", were only found under the first one. The evaluation also searches without the city filter, so the missing job showed up. After the fix, "Product manager in Munich" finds 3 of 3 fitting ads instead of 1.

**Can the judge be trusted?** Claude, the AI assistant I worked with, labelled 27 of the ads without seeing the decisions. It agreed with the local model on 25 (Cohen's kappa 0.89), and on all 27 when asked only whether an ad fits completely. That is one AI checking another, so `--label` lets a person do the same. Two more limits: ads that no method found are never judged, so the percentages are upper bounds, and 23 questions show large differences but not small ones. The search was measured here, not the written answers.

```bash
# About 10 minutes the first time. The decisions are saved, so later runs take about a minute
docker compose run --rm app python -m app.evaluate_real

# Judge 30 ads yourself and compare
docker compose run --rm app python -m app.evaluate_real --label
```

The decisions belong to real ads, so they stay on my computer and aren't in this repository.

## Online demo

The demo is a static page, so it needs no server and costs nothing to host. `docs/search.js` does the search and the CV matching in the browser, with a compressed version of the same embedding model (a download of about 135 MB). A CV therefore never leaves the visitor's computer. The browser runs the hybrid search without the reranker, which would be another large download. Before the reranker was added, the browser version ranked the ads in the same order as the Python version, for all 20 questions in German and in English.

The language model is too large for a browser, so the page shows recorded answers to the 20 evaluation questions, in German and in English. Each one is marked with its recording date. Any other question runs the live search and shows the five most similar ads. Greetings get a fixed reply that explains that no language model runs there. `app/export_demo.py` contains the English questions and records both versions.

All 20 recorded answers cite exactly the expected ads, in German and in English. Before the reranker, 2 English answers missed. For "Are there trade jobs with a company car?", the electrician's ad wasn't among the 10 ads found, so the model said it found nothing. The ads are German, so the keyword search can't match English words such as "company car" with "Firmenwagen". The reranker moved that ad from 11th to 7th place.

Cities can be named in either language: a question about "Munich" finds ads in "München", and the other way round.

A CV can also be uploaded as a PDF or photo in the demo. `docs/cv-reader.js` does the same steps as `app/cv_reader.py`, in the browser: pdf.js reads PDFs with text, and scans and photos are turned grey, enlarged and given more contrast on a canvas, then read with tesseract.js, the same Tesseract engine compiled for browsers (about 10 MB, loaded at the first upload). The file never leaves the computer. In my test, it read a photo with the same two mistakes as the Python version ("FastAPl", "Al Engineer").

The start page of the chat also offers recorded examples of the agent. A live web search would need a server, because a static page can't keep the Tavily key secret. The web pages are made up, like the ads, so no real search results are published (`app/web_demo.json`, with `example.org` addresses). Only the search service is replaced: the agent really chose the steps and wrote the answers. One question can be answered from the ads alone, to show that the agent doesn't always search the web. A test checks that each answer cites the expected page.

The page "Über das Projekt" / "About the project" lists what needs a server, a graphics card or an email account, with an example of the daily digest. `app/export_demo.py` creates that example with the digest code, from the made-up ads.

```bash
# Update the data of the demo, including new answers
docker compose run --rm -v "${PWD}/docs:/code/docs" app python -m app.export_demo

# Keep the recorded answers, including the web search, and update only the rest
docker compose run --rm -v "${PWD}/docs:/code/docs" app python -m app.export_demo --keep-answers

# Copy only the look and the scripts (takes seconds)
docker compose run --rm -v "${PWD}/docs:/code/docs" app python -m app.export_demo --only-files

# Open the demo locally at http://127.0.0.1:8080
docker compose run --rm -p 127.0.0.1:8080:8080 -v "${PWD}/docs:/code/docs" app python -m http.server 8080 -d docs
```

## Tests

The tests cover HTML cleaning, language detection, chunking, city detection, reading CVs from PDFs and images, the keyword search, CV matching, the agent loop, web search, application drafts, email sending, the daily digest, the dashboard numbers, the job field classifier, the API and whether the data of the online demo is up to date. They need neither the language model nor a database, and use fake versions of Tavily and the email server. GitHub runs them on every push to `main`, together with the evaluation.

```bash
docker compose run --rm tests
```

## Known limits

- **Long lists can be incomplete.** In that same test, nine ads in Berlin mentioned remote, mobile or home office work. Three of them ranked below the top 10 and never reached the model.
- **Only cities are filtered**, not regions or countries. The data also includes German-language ads from Switzerland.
- **Stored ads are never updated or removed**, so some may have expired.
- **The skill check only knows about 40 skills.** If an ad asks for tools that aren't on the list, such as WebLogic or Ansible, the digest shows "fehlt: -" and the score is too high. The location counts for only 10%, so jobs in other cities can rank above jobs in your city.
- **Answers take time.** In my tests, they took between 8 and 37 seconds.
- **The answers are only evaluated with made-up ads.** That test checks which ads are cited, not every statement in the answer. The search is also measured with real ads.
- **Web search returns short passages,** not whole ads, and often a job board's list page instead of a single job.
- **It is a local demo.** The API has no login or rate limit, and the database uses a simple default password.

## Data source

The job ads come from the free [Arbeitnow](https://www.arbeitnow.com) job board API. They are not part of this repository. If you use the API yourself, please read the [Arbeitnow terms](https://www.arbeitnow.com/terms), which require a link back to the site.

Web search results come from [Tavily](https://tavily.com) and are only fetched when the agent runs with `--web`, or when the box for web search is ticked on the web page.
