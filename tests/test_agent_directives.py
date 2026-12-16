import yaml
from pathlib import Path

MANIFEST_FILE = Path(__file__).resolve().parent.parent / "directives" / "agents_manifest.yaml"

EXPECTED_AGENTS = {
    "sebek-orchestrator",
    "sebek-archives",
    "sebek-finance",
    "sebek-mining",
    "sebek-security",
    "sebek-media",
    "sebek-legal",
    "sebek-oracle",
}


def test_manifest_exists_and_valid_yaml():
    assert MANIFEST_FILE.exists(), "agents_manifest.yaml must exist"
    data = yaml.safe_load(MANIFEST_FILE.read_text(encoding="utf-8"))
    assert data["governance_mode"] == "strict_deterministic"
    assert len(data["global_invariants"]) >= 4


def test_all_eight_agents_present_with_directives():
    data = yaml.safe_load(MANIFEST_FILE.read_text(encoding="utf-8"))
    agents = data["agents"]
    assert set(agents.keys()) == EXPECTED_AGENTS
    for agent_id, cfg in agents.items():
        assert cfg["model"] in {"llama3", "phi3:mini"}, f"{agent_id} uses unapproved model"
        assert 0.0 <= cfg["temperature"] <= 0.5, f"{agent_id} temperature exceeds deterministic ceiling"
        assert len(cfg["collections"]) >= 1, f"{agent_id} missing ChromaDB collection scope"
        assert len(cfg["hitl_required_for"]) >= 1, f"{agent_id} missing HITL approval gate"
        for required_section in ("IDENTITY:", "MANDATE:", "GROUNDING RULE:", "PROHIBITIONS:"):
            assert required_section in cfg["directive"], f"{agent_id} missing {required_section}"
