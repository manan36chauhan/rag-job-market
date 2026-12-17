"""Online demo for Hugging Face Spaces, with made-up job ads.

It uses the prompt, the city filter and the CV matching of the main project.
Only two parts differ, because a free Space has neither Postgres nor Ollama:
the ads are kept in memory, and the language model is loaded directly.
"""

import json
import os
from pathlib import Path

# Lends this app a graphics card while a function marked with @spaces.GPU runs.
# It has to be imported before anything that uses the graphics card.
import spaces  # isort: skip

import gradio as gr
import numpy as np
from transformers import AutoModelForMultimodalLM, AutoProcessor

import app
from app.db import REMOTE_LOCATIONS, filter_locations
from app.embeddings import embed
from app.ingest import split_into_chunks
from app.match import profile_similarities, rank_jobs
from app.rag import ADS_PER_QUESTION, NO_ANSWER, SYSTEM_PROMPT, build_prompt

# The variables let me compare models and settings without changing the code.
MODEL_ID = os.environ.get("MODEL_ID", "google/gemma-4-E4B-it")
THINKING = os.environ.get("THINKING", "yes") == "yes"
MAX_ANSWER_TOKENS = 3000  # includes the reasoning
MAX_QUESTION_CHARS = 500
MAX_PROFILE_CHARS = 20_000

# ---------- Ads: embedded once at the start and kept in memory ----------

DATA = json.loads(Path(app.__path__[0], "eval_data.json").read_text(encoding="utf-8"))
ADS = DATA["ads"]

chunks, chunk_owners = [], []  # chunk_owners[i] is the ad that chunks[i] belongs to
for index, ad in enumerate(ADS):
    for chunk in split_into_chunks(f"{ad['title']} ({ad['location']})", ad["description"]):
        chunks.append(chunk)
        chunk_owners.append(index)
chunk_owners = np.array(chunk_owners)
chunk_vectors = embed(chunks)


def search(question: str, limit: int = ADS_PER_QUESTION) -> list[tuple]:
    """Do the same as search_jobs in app/db.py, without a database.

    The rows have the same order of values. The ad's id takes the place of the url.
    """
    similarities = chunk_vectors @ embed([question])[0]
    in_city = filter_locations({ad["location"] for ad in ADS}, question)
    allowed = {*in_city, *REMOTE_LOCATIONS}
    rows = [
        (ad["title"], ad["company"], ad["location"], ad["id"], ad["description"],
         float(similarities[chunk_owners == index].max()))
        for index, ad in enumerate(ADS)
        if not in_city or ad["location"] in allowed
    ]
    return sorted(rows, key=lambda row: row[5], reverse=True)[:limit]


# ---------- Language model ----------

processor = AutoProcessor.from_pretrained(MODEL_ID)
# On ZeroGPU, the model has to be loaded here and not inside ask_model.
model = AutoModelForMultimodalLM.from_pretrained(
    MODEL_ID,
    dtype="auto",
    device_map=os.environ.get("DEVICE_MAP", "cuda"),
    use_kernels=False,  # don't download extra GPU code at the start
)


@spaces.GPU(duration=60)  # stop after 60 seconds at the latest
def ask_model(prompt: str) -> str:
    """Send one prompt and return the answer."""
    inputs = processor.apply_chat_template(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        tokenize=True,
        return_dict=True,
        return_tensors="pt",
        add_generation_prompt=True,
        enable_thinking=THINKING,
    ).to(model.device)
    output = model.generate(
        **inputs, max_new_tokens=MAX_ANSWER_TOKENS, do_sample=True, temperature=1.0
    )
    reply = processor.decode(output[0][inputs["input_ids"].shape[-1]:], skip_special_tokens=False)
    # Separates the reasoning from the answer.
    message = processor.parse_response(reply, prefix=inputs["input_ids"][0])
    return (message.get("content") or "").strip() or NO_ANSWER


def answer(question: str) -> tuple[str, list[tuple]]:
    """Return the answer and the ads it is based on, like answer in app/rag.py."""
    jobs = search(question)
    return ask_model(build_prompt(question, jobs)), jobs


# ---------- Web page ----------


def on_question(question: str) -> tuple[str, str]:
    """Return the answer and the list of ads for the page."""
    question = question.strip()
    if not question:
        raise gr.Error("Bitte gib eine Frage ein.")
    if len(question) > MAX_QUESTION_CHARS:
        raise gr.Error(f"Die Frage darf höchstens {MAX_QUESTION_CHARS} Zeichen lang sein.")
    text, jobs = answer(question)
    ads = [
        f"**[{number}] {title}**  \n{company} · {location}  \n{description}"
        for number, (title, company, location, _, description, _) in enumerate(jobs, 1)
    ]
    return text, "\n\n---\n\n".join(ads)


def on_profile(profile: str, city: str) -> str:
    """Return the jobs that fit the CV best. Doesn't need the language model."""
    if not profile.strip():
        raise gr.Error("Bitte füge einen Lebenslauf ein.")
    if len(profile) > MAX_PROFILE_CHARS:
        raise gr.Error(f"Der Text darf höchstens {MAX_PROFILE_CHARS} Zeichen lang sein.")
    similarities = profile_similarities(profile, chunk_owners, chunk_vectors)
    jobs = [
        (index, ad["title"], ad["company"], ad["location"], ad["id"], ad["description"])
        for index, ad in enumerate(ADS)
    ]
    in_city = filter_locations({ad["location"] for ad in ADS}, city)
    good_locations = {*in_city, *REMOTE_LOCATIONS} if city.strip() else set()
    return "\n\n".join(
        f"**{rank}. {match.title}** ({match.score:.0%})  \n"
        f"{match.company} · {match.location}{' (Ort passt)' if match.location_fits else ''}  \n"
        f"Gemeinsame Kenntnisse: {', '.join(match.shared_skills) or 'keine erkannt'}  \n"
        f"Fehlende Kenntnisse: {', '.join(match.missing_skills) or 'keine erkannt'}"
        for rank, match in enumerate(rank_jobs(profile, jobs, similarities, good_locations)[:5], 1)
    )


INTRO = f"""\
# RAG Job Market

Stelle Fragen zu deutschen Stellenanzeigen. **Alle {len(ADS)} Anzeigen und Firmen sind erfunden.**

*Ask questions about German job ads. All ads and companies are made up. The full project
searches real ads and runs locally:
[code and evaluation on GitHub](https://github.com/manan36chauhan/rag-job-market).*"""

with gr.Blocks(title="RAG Job Market") as page:
    gr.Markdown(INTRO)
    with gr.Tab("Frage stellen"):
        question_box = gr.Textbox(label="Deine Frage", max_length=MAX_QUESTION_CHARS)
        question_button = gr.Button("Fragen", variant="primary")
        gr.Examples(
            [
                "Gibt es Jobs mit Homeoffice in Berlin?",
                "Ich habe einen Lkw-Führerschein. Welche Stelle passt zu mir?",
                "Gibt es Stellen als Pilot?",
            ],
            question_box,
            label="Beispiele",
        )
        answer_box = gr.Markdown(label="Antwort", container=True, min_height=80)
        with gr.Accordion("Durchsuchte Anzeigen", open=False):
            ads_box = gr.Markdown()
        gr.Markdown("Ein Sprachmodell schreibt die Antworten. Sie können Fehler enthalten.")
        # Runs when the button is clicked or Enter is pressed.
        gr.on(
            [question_button.click, question_box.submit],
            on_question, question_box, [answer_box, ads_box],
        )
    with gr.Tab("Lebenslauf abgleichen"):
        profile_box = gr.Textbox(
            label="Lebenslauf als Text", lines=8, max_length=MAX_PROFILE_CHARS,
            info="Bitte ohne Namen und Kontaktdaten. Diese App speichert den Text nicht.",
        )
        city_box = gr.Textbox(label="Ort (optional)", max_length=100)
        profile_button = gr.Button("Abgleichen", variant="primary")
        gr.Examples(
            [[case["profile"], case["city"]] for case in DATA["profiles"][:2]],
            [profile_box, city_box],
            label="Beispiele",
        )
        matches_box = gr.Markdown(container=True, min_height=80)
        profile_button.click(on_profile, [profile_box, city_box], matches_box)

if __name__ == "__main__":
    page.launch()
