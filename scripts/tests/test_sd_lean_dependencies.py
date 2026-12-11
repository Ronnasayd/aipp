"""sd-lean* wrappers name upstream references and scripts; each must exist upstream."""

from pathlib import Path
import re

import pytest

SKILLS = Path(__file__).parents[2] / "skills"
TLC = SKILLS / "tech-leads-club"
_SPLIT = [TLC / "tlc-plan", TLC / "tlc-implement"]
# invariant: each wrapper may only cite the upstream skills it wraps
UPSTREAM = {
    "sd-lean-planning": _SPLIT,
    "sd-lean-execute": _SPLIT,
    "sd-lean": [TLC / "tlc-spec-lean"],
}
WRAPPERS = list(UPSTREAM)


# why: lean-overrides.md quotes sd-planning's own names, not upstream dependencies
SKIP = {"lean-overrides.md"}


def _wrapper_text(name: str) -> str:
    root = SKILLS / name
    text = "\n".join(p.read_text() for p in root.rglob("*.md") if p.name not in SKIP)
    return re.sub(r"\.\./sd-[\w-]+/references/[\w-]+\.md", "", text)


def _missing_scripts(wrapper: str, text: str) -> tuple[set, list]:
    names = set(re.findall(r"\b(\w+\.py)\b", text))
    ups = UPSTREAM[wrapper]
    missing = [n for n in names if not any((u / "scripts" / n).is_file() for u in ups)]
    return names, missing


def _misattributed(text: str) -> tuple[set, list]:
    pairs = set(re.findall(r"`/(tlc-[\w-]+)`[^`\n]*`references/([\w-]+\.md)`", text))
    missing = [
        f"{s}/{r}" for s, r in pairs if not (TLC / s / "references" / r).is_file()
    ]
    return pairs, missing


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_every_named_script_exists_upstream(wrapper):
    names, missing = _missing_scripts(wrapper, _wrapper_text(wrapper))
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
        if not any((u / "references" / n).is_file() for u in UPSTREAM[wrapper])
    ]
    assert upstream and not missing, (
        f"{wrapper} names references no upstream skill ships: {missing}"
    )


@pytest.mark.parametrize("wrapper", WRAPPERS)
def test_each_reference_lives_in_the_skill_it_is_attributed_to(wrapper):
    pairs, missing = _misattributed(_wrapper_text(wrapper))
    assert pairs and not missing, (
        f"{wrapper} attributes references to skills that lack them: {missing}"
    )


def test_sd_lean_citing_a_split_only_script_is_caught():
    text = "run `check_proofs.py` then `validate_plan.py`"
    _, missing = _missing_scripts("sd-lean", text)
    assert missing == ["check_proofs.py"]


def test_reference_attributed_to_the_wrong_skill_is_caught():
    _, missing = _misattributed("`/tlc-spec-lean` `references/checks.md`")
    assert missing == ["tlc-spec-lean/checks.md"]
