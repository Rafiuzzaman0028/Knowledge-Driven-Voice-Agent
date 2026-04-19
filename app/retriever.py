import os
from openai import OpenAI
import numpy as np
from dotenv import load_dotenv

load_dotenv()

def chunk_text(text, chunk_size=500):
    chunks = []
    for i in range(0, len(text), chunk_size):
        chunks.append(text[i:i + chunk_size])
    return chunks


def embed(texts):
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=texts
    )
    return [r.embedding for r in response.data]


def cosine_similarity(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


# Cache to store embeddings to prevent redundant 1-second API calls
_cached_embeddings = {}

def find_relevant_chunk(question: str, report_text: str) -> str:
    global _cached_embeddings
    
    chunks = chunk_text(report_text)
    report_hash = hash(report_text)

    # 1. Look up cached document embeddings (Saves ~1.0s latency)
    if report_hash not in _cached_embeddings:
        _cached_embeddings[report_hash] = embed(chunks)
        
    chunk_embeddings = _cached_embeddings[report_hash]
    
    # 2. Only API call we make is to embed the short question (~0.2s latency)
    question_embedding = embed([question])[0]

    scores = [
        cosine_similarity(question_embedding, emb)
        for emb in chunk_embeddings
    ]

    best_index = int(np.argmax(scores))
    return chunks[best_index]