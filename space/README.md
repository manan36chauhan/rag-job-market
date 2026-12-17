---
title: RAG Job Market
emoji: 🔎
colorFrom: blue
colorTo: green
sdk: gradio
sdk_version: 6.33.1
python_version: "3.12"
app_file: demo.py
short_description: Ask questions about made-up German job ads
---

# RAG Job Market

Ask questions about German job ads and get an answer that cites the matching ads, or compare a CV with the ads. **All ads and companies in this demo are made up.**

The full project searches real ads with Postgres and pgvector and runs its language model locally with Ollama. The code, design decisions and evaluation are on [GitHub](https://github.com/manan36chauhan/rag-job-market).

This demo uses the same prompt, city filter and CV matching. It keeps the ads in memory and loads the language model with the transformers library.
