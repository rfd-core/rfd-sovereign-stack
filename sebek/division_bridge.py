import os, re, json, httpx

COMMAND_API_URL = os.getenv("COMMAND_API_URL", "http://command-api:4000")
AGENT_SECRET = os.getenv("RFD_AGENT_SECRET", "")

PHYGITAL_MAP = {
    "dtf": "dtfVisualDirectorAgent",
    "conversion": "sovereignConversionAgent",
    "revenue": "revenueCoordinatorAgent",
    "layer2": "layer2ProductAgent",
    "architect": "strategicArchitectAgent",
    "web3": "web3OpsAgent",
    "broadcast": "mediaBroadcastAgent",
    "archives": "archivesKeeperAgent",
}

async def try_phygital_fast_route(query: str):
    m = re.match(r"^\s*@(pipeline(?::[a-z0-9_-]+)?|[a-z0-9_-]+)\s+([\s\S]+)$", query, re.I)
    if not m:
        return None
    tag, brief = m.group(1).lower(), m.group(2).strip()
    is_pipe = tag.startswith("pipeline")
    if not is_pipe and tag not in PHYGITAL_MAP:
        return None
    target = (tag.split(":", 1)[1] if ":" in tag else "full_launch") if is_pipe else PHYGITAL_MAP[tag]
    url = f"{COMMAND_API_URL}/api/agents/pipeline/run" if is_pipe else f"{COMMAND_API_URL}/api/agents/{target}/run"
    body = {"prompt": brief, "pipelineId": target} if is_pipe else {"prompt": brief}
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(url, headers={"X-RFD-Agent-Secret": AGENT_SECRET}, json=body)
        d = r.json().get("run", r.json())
        return f"**[Phygital · {target}]**\n{d.get('summary', '')}\n```json\n{json.dumps(d.get('output') or d, indent=2)[:2500]}\n```"

def sse_one(cid, created, mid, text):
    c1 = json.dumps({"id": cid, "object": "chat.completion.chunk", "created": created, "model": mid, "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}]})
    c2 = json.dumps({"id": cid, "object": "chat.completion.chunk", "created": created, "model": mid, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    async def _gen():
        yield f"data: {c1}\n\ndata: {c2}\n\ndata: [DONE]\n\n"
    return _gen()
