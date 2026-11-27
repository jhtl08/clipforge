from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".pi" / "skills" / "clip-pipeline" / "SKILL.md"
PROMPTS = ROOT / ".pi" / "prompts"


def test_agents_and_skill_files() -> None:
    agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "Default selection is user choice" in agents
    assert "Never upload" in agents
    skill = SKILL.read_text(encoding="utf-8")
    assert skill.startswith("---")
    assert "name: clip-pipeline" in skill
    assert "description:" in skill
    assert "User review protocol" in skill
    assert "Jev selection" in skill
    assert "ask" in skill.lower()


def test_prompt_templates_exist() -> None:
    expected = {
        "clip-new.md",
        "clip-preview.md",
        "clip-review.md",
        "clip-select.md",
        "clip-render.md",
        "clip-qc.md",
        "clip-status.md",
        "clip-fablecut.md",
    }
    found = {path.name for path in PROMPTS.glob("*.md")}
    assert expected <= found
    review = (PROMPTS / "clip-review.md").read_text(encoding="utf-8")
    assert "do not write `selection.json`" in review
    assert "Which IDs" in review
    select = (PROMPTS / "clip-select.md").read_text(encoding="utf-8")
    assert "My selection is" in select
