"""The sd-lean-* wrappers name upstream references and scripts; each must exist upstream."""

import re
from pathlib import Path

import pytest

SKILLS = Path(__file__).parents[2] / "skills"
UPSTREAM = [SKILLS / "tech-leads-club" / name for name in ("tlc-plan", "tlc-implement")]
WRAPPERS = ["sd-lean-planning", "sd-lean-execute"]


# why: lean-overrides.md quotes sd-planning's own names, which are not upstream dependencies
SKIP = {"lean-overrides.md"}


def _wrapper_text(name: str) -> str:
    root = SKILLS / name
    text = "\n".join(p.read_text() for p in root.rglob("*.md") if p.name not in SKIP)
    return re.sub(r"\.\./sd-planning/references/[\w-]+\.md", "", text)


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_every_named_script_exists_upstream(wrapper):
    names = set(re.findall(r"\b(\w+\.py)\b", _wrapper_text(wrapper)))
    missing = [
        n for n in names if not any((u / "scripts" / n).is_file() for u in UPSTREAM)
    ]
    assert names and not missing, (
        f"{wrapper} names scripts no upstream skill ships: {missing}"
    )


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_every_named_reference_exists_upstream(wrapper):
    names = set(re.findall(r"references/(\w[\w-]*\.md)", _wrapper_text(wrapper)))
    own = {p.name for p in (SKILLS / wrapper / "references").glob("*.md")}
    upstream = names - own
    missing = [
        n
        for n in upstream
        if not any((u / "references" / n).is_file() for u in UPSTREAM)
    ]
    assert upstream and not missing, (
        f"{wrapper} names references no upstream skill ships: {missing}"
    )


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_each_reference_lives_in_the_skill_it_is_attributed_to(wrapper):
    pairs = set(
        re.findall(
            r"`/(tlc-[\w-]+)`[^`\n]*`references/([\w-]+\.md)`", _wrapper_text(wrapper)
        )
    )
    tlc = SKILLS / "tech-leads-club"
    missing = [
        f"{s}/{r}" for s, r in pairs if not (tlc / s / "references" / r).is_file()
    ]
    assert pairs and not missing, (
        f"{wrapper} attributes references to skills that lack them: {missing}"
    )
