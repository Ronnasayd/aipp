# Cheatsheet

## Node or not? (Ch 4)

Draws? Collides? Needs spatial hierarchy? All no → not a Node (except Timer, AudioStreamPlayer, AnimationPlayer).

| Need                         | Base          |
| ---------------------------- | ------------- |
| saved / designer-edited data | Resource      |
| logic, calculators, state    | RefCounted    |
| stateless helper             | `static func` |
| extreme perf, will `free()`  | Object        |
| render / physics / tree      | Node          |

## Reuse (Ch 2, 3)

- Same structure twice → instance it.
- Looks differ → Inherited Scene. Logic differs (Is-A) → `extends`. Capability added (Has-A) → component.
- Static asset → `preload`; dynamic/heavy → `load`; visible freeze → threaded load.

## Communication (Ch 3, 6)

| Situation                 | Use                                  |
| ------------------------- | ------------------------------------ |
| parent → child            | direct call                          |
| child → parent            | signal                               |
| distant, order irrelevant | Event Bus                            |
| order matters             | one listener (manager) calling steps |
| persistent state          | Observable Resource                  |
| engine lifecycle          | Notifications                        |

## Pattern choice (Ch 7, 9, 10)

- "What is it doing?" → State. "How does it do it?" → Strategy. Binary → Boolean.
- Many objects now → Factory. One object, ~10 setup steps → Builder.
- Need remap/replay/undo → Command. Used everywhere, no data → Service.

## Autoload gate (Ch 5, 10, 12)

Must survive scene change AND is a system, not data → yes. Player/match state → never.

## Smells

- `get_node("../..")`, `body.name == "X"` → signals, `@export`, subclass/Resource.
- `match`/if chain > 50 lines → refactor (Ch 7).
- Damage shared across enemies → `duplicate()` the Resource (Ch 2, 11).
- Script with ~dozen unrelated `@onready` → God class (Ch 12).
- Event triggering events → break the cascade (Ch 6).
- Component calling EventBus or `queue_free()` → parent's job (Ch 8).

## Defaults

- Siblings never reference each other. Scenes run alone (F6).
- Extract a component on the 2nd–3rd user (Ch 8, 9); prototype first (Ch 2).
- Command history cap example: 50 (Ch 10).
