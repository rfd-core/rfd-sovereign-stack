import os
import hashlib
from pathlib import Path
import httpx
import chromadb

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://sebek_engine:11434")
CHROMA_HOST = os.getenv("CHROMA_HOST", "sovereign_chroma")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
VAULT_DIR = Path(os.getenv("VAULT_DIR", "/opt/sovereign-stack/vault_sync"))

ALLOWED_EXTS = {".md", ".txt", ".json", ".py", ".ts", ".csv", ".yaml", ".yml"}


def chunk_text(text: str, size: int = 1200, overlap: int = 200):
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + size])
        start += size - overlap
    return chunks


def get_embedding(text: str):
    res = httpx.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={"model": "nomic-embed-text", "prompt": text},
        timeout=30.0,
    )
    res.raise_for_status()
    return res.json()["embedding"]


def ingest(collection_name: str = "rfd_vault_core"):
    client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    collection = client.get_or_create_collection(name=collection_name)

    for file_path in VAULT_DIR.rglob("*"):
        if not file_path.is_file() or file_path.suffix.lower() not in ALLOWED_EXTS:
            continue
        raw = file_path.read_text(encoding="utf-8", errors="ignore").strip()
        if not raw:
            continue

        for idx, chunk in enumerate(chunk_text(raw)):
            doc_id = hashlib.sha256(f"{file_path}:{idx}".encode()).hexdigest()[:24]
            embedding = get_embedding(chunk)
            collection.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[chunk],
                metadatas=[{"source": str(file_path.relative_to(VAULT_DIR)), "chunk": idx}],
            )
        print(f"Indexed: {file_path.name}")


if __name__ == "__main__":
    ingest()
