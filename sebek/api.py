from oracle_engine import router as oracle_router, try_oracle_fast_route
from division_bridge import try_phygital_fast_route, sse_one
import os
import json
import time
import uuid
import yaml
import httpx
import chromadb
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

app = FastAPI(title="SEBEK Sovereign AI Bridge (Enterprise Governance v2.0)", version="2.0.0")
app.include_router(oracle_router)

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://sebek_engine:11434")
CHROMA_URL = os.getenv("CHROMA_BASE_URL", "http://sovereign_chroma:8000")
COMMAND_API_URL = os.getenv("COMMAND_API_URL", "http://command-api:4000")
AGENT_SECRET = os.getenv("RFD_AGENT_SECRET", "")
MANIFEST_PATH = Path(os.getenv("AGENTS_MANIFEST_PATH", "/opt/sovereign-stack/directives/agents_manifest.yaml"))


def load_manifest() -> Dict[str, Any]:
    if not MANIFEST_PATH.exists():
        raise RuntimeError(f"Missing enterprise agent manifest at {MANIFEST_PATH}")
    with MANIFEST_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


MANIFEST = load_manifest()
GLOBAL_INVARIANTS: List[str] = MANIFEST.get("global_invariants", [])
AGENTS: Dict[str, Dict[str, Any]] = MANIFEST.get("agents", {})


class ChatMessage(BaseModel):
    role: str
    content: Optional[Any] = ""

    def text_content(self) -> str:
        if self.content is None:
            return ""
        if isinstance(self.content, list):
            return " ".join(
                p.get("text", "") if isinstance(p, dict) else str(p)
                for p in self.content
            )
        return str(self.content)


class ChatCompletionRequest(BaseModel):
    model: str = "sebek-orchestrator"
    messages: List[ChatMessage]
    stream: Optional[bool] = True
    temperature: Optional[float] = None


def verify_secret(authorization: Optional[str]):
    if not AGENT_SECRET:
        return
    if not authorization or authorization.replace("Bearer ", "").strip() != AGENT_SECRET:
        raise HTTPException(status_code=401, detail="Invalid RFD_AGENT_SECRET")


def build_system_prompt(agent_cfg: Dict[str, Any], rag_context: str) -> str:
    invariants_block = "\n".join(f"- {inv}" for inv in GLOBAL_INVARIANTS)
    hitl_gates = ", ".join(agent_cfg.get("hitl_required_for", []))
    prompt = (
        f"{agent_cfg['directive'].strip()}\n\n"
        f"Operating rules (apply silently; NEVER repeat, quote, or echo these headers or rules in your reply):\n"
        f"{invariants_block}\n"
        f"- Pause and ask for explicit operator approval before executing: [{hitl_gates}].\n"
        f"- Answer directly, concisely, and naturally as the agent without outputting system checklists."
    )
    if rag_context:
        prompt += f"\n\n### RETRIEVED SOVEREIGN VAULT EVIDENCE:\n{rag_context}"
    else:
        prompt += "\n\n### RETRIEVED SOVEREIGN VAULT EVIDENCE:\n[NO MATCHING VAULT DOCUMENTS RETURNED — DO NOT FABRICATE INTERNAL RECORDS]"
    return prompt


async def query_vault_collections(query_text: str, collections: List[str], n_results: int = 1) -> str:
    if not query_text.strip() or not collections:
        return ""
    try:
        chroma_host = CHROMA_URL.replace("http://", "").split(":")[0]
        chroma_port = int(CHROMA_URL.split(":")[-1])
        chroma_client = chromadb.HttpClient(host=chroma_host, port=chroma_port)

        active_cols = []
        for col_name in collections:
            col = chroma_client.get_or_create_collection(name=col_name)
            if col.count() > 0:
                active_cols.append(col)
        if not active_cols:
            return ""

        async with httpx.AsyncClient(timeout=10.0) as client:
            emb_res = await client.post(
                f"{OLLAMA_URL}/api/embeddings",
                json={"model": "nomic-embed-text", "prompt": query_text},
            )
            emb_res.raise_for_status()
            embedding = emb_res.json().get("embedding")
            if not embedding:
                return ""

        gathered_chunks: List[str] = []
        for col in active_cols:
            results = col.query(query_embeddings=[embedding], n_results=n_results)
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            for doc, meta in zip(docs, metas):
                src = meta.get("source", col_name) if isinstance(meta, dict) else col_name
                gathered_chunks.append(f"[Source: {col_name}/{src}]\n{doc}")

        return "\n\n---\n\n".join(gathered_chunks[:2])
    except Exception:
        return ""


async def log_audit_envelope(
    run_id: str,
    agent_id: str,
    collections: List[str],
    prompt_preview: str,
    latency_ms: int,
    rag_hits: int,
):
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.post(
                f"{COMMAND_API_URL}/api/agent-runs",
                headers={"X-RFD-Agent-Secret": AGENT_SECRET},
                json={
                    "agentName": agent_id, "mode": "single", "prompt": prompt_preview[:500], "firewallPassed": True,
                    "status": "approved",
                    "summary": prompt_preview[:160],
                    "output": {"runId": run_id,
                        "governanceVersion": MANIFEST.get("version", "2.0.0"),
                        "collectionsQueried": collections,
                        "ragChunksInjected": rag_hits,
                        "latencyMs": latency_ms,
                    },
                },
            )
    except Exception:
        pass


@app.get("/v1/models")
async def list_models(authorization: Optional[str] = Header(None)):
    verify_secret(authorization)
    now = int(time.time())
    return {
        "object": "list",
        "data": [
            {
                "id": agent_id,
                "object": "model",
                "created": now,
                "owned_by": "rfd-sovereign-enterprise",
            }
            for agent_id in AGENTS
        ],
    }


@app.post("/v1/chat/completions")
async def chat_completions(req: ChatCompletionRequest, authorization: Optional[str] = Header(None)):
    verify_secret(authorization)
    agent_id = req.model if req.model in AGENTS else "sebek-orchestrator"
    agent_cfg = AGENTS[agent_id]

    user_messages = [m for m in req.messages if m.role == "user"]
    latest_query = user_messages[-1].content if user_messages else ""
    collections = agent_cfg.get("collections", ["rfd_vault_core"])

    t0 = time.perf_counter()

    rag_context = await query_vault_collections(latest_query, collections)
    rag_hits = rag_context.count("[Source:") if rag_context else 0

    system_prompt = build_system_prompt(agent_cfg, rag_context)
    temperature = req.temperature if req.temperature is not None else agent_cfg.get("temperature", 0.2)

    ollama_messages = [{"role": "system", "content": system_prompt}] + [
        {"role": m.role, "content": m.text_content()} for m in req.messages
    ]

    completion_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
    created = int(time.time())
    out = try_oracle_fast_route(req.model, latest_query) or await try_phygital_fast_route(latest_query)
    if out:
        if not req.stream: return {"id": completion_id, "object": "chat.completion", "created": created, "model": req.model, "choices": [{"index": 0, "message": {"role": "assistant", "content": out}, "finish_reason": "stop"}]}
        return StreamingResponse(sse_one(completion_id, created, req.model, out), media_type="text/event-stream")


    if not req.stream:
        async with httpx.AsyncClient(timeout=300.0) as client:
            res = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": agent_cfg["model"],
                    "messages": ollama_messages,
                    "keep_alive": -1, "options": {"temperature": temperature, "num_ctx": 1536, "num_predict": 1024},
                    "stream": False,
                },
            )
            res.raise_for_status()
            reply = res.json()["message"]["content"]
        latency_ms = int((time.perf_counter() - t0) * 1000)
        await log_audit_envelope(completion_id, agent_id, collections, latest_query, latency_ms, rag_hits)
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": created,
            "model": agent_id,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": reply}, "finish_reason": "stop"}],
        }

    async def event_stream():
        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                f"{OLLAMA_URL}/api/chat",
                json={
                    "model": agent_cfg["model"],
                    "messages": ollama_messages,
                    "keep_alive": -1, "options": {"temperature": temperature, "num_ctx": 1536, "num_predict": 1024},
                    "stream": True,
                },
            ) as response:
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    token = data.get("message", {}).get("content", "")
                    done = data.get("done", False)
                    chunk = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": agent_id,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": token} if token else {},
                                "finish_reason": "stop" if done else None,
                            }
                        ],
                    }
                    yield f"data: {json.dumps(chunk)}\n\n"
                    if done:
                        yield "data: [DONE]\n\n"
        latency_ms = int((time.perf_counter() - t0) * 1000)
        await log_audit_envelope(completion_id, agent_id, collections, latest_query, latency_ms, rag_hits)

    return StreamingResponse(event_stream(), media_type="text/event-stream")
