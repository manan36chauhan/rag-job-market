"""Turn text into embedding vectors, so that similar meanings end up close together."""

import numpy as np
from sentence_transformers import SentenceTransformer

# Loaded once, when this module is first imported, because loading is slow.
# Multilingual, because the job ads are in German. Outputs 384-dimensional vectors.
# Small enough for the CPU, which leaves the graphics card to the language model.
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2", device="cpu")


def embed(texts: list[str]) -> np.ndarray:
    """Return one vector per text, as an array of shape (len(texts), 384)."""
    # Normalizing scales every vector to length 1, so that the dot product
    # of two vectors equals their cosine similarity.
    return model.encode(texts, normalize_embeddings=True)


# Runs only when this file is executed directly, not when it is imported.
if __name__ == "__main__":
    sentences = [
        "Wir suchen einen Python-Entwickler (m/w/d).",
        "Unser Unternehmen stellt Softwareentwickler mit Python-Kenntnissen ein.",
        "Das Wetter in Hamburg ist heute regnerisch.",
    ]
    vectors = embed(sentences)

    # "@" is the dot product here.
    similar = vectors[0] @ vectors[1]
    unrelated = vectors[0] @ vectors[2]

    print(f"Shape: {vectors.shape}")
    print(f"Similar pair:   {similar:.3f}")
    print(f"Unrelated pair: {unrelated:.3f}")
