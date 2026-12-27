from __future__ import annotations

from pathlib import Path

import yaml  # type: ignore[import-untyped]

ROOT = Path(__file__).resolve().parents[2]
AGENT_TOOLS = {
    "factory-planner": {"read", "search"},
    "wellspent-implementer": {"read", "search", "edit", "execute"},
    "wellspent-qa": {"read", "search", "execute"},
    "wellspent-reviewer": {"read", "search"},
    "wellspent-security-reviewer": {"read", "search"},
}


def test_factory_custom_agents_have_explicit_least_role_tools() -> None:
    agent_dir = ROOT / ".github" / "agents"
    for name, expected_tools in AGENT_TOOLS.items():
        path = agent_dir / f"{name}.agent.md"
        content = path.read_text(encoding="utf-8")
        _, frontmatter, body = content.split("---", 2)
        metadata = yaml.safe_load(frontmatter)

        assert metadata["name"] == name
        assert metadata["description"].strip()
        assert set(metadata["tools"]) == expected_tools
        assert "agentic-policy.json" in body
        assert "docs/software-factory.md" in body
