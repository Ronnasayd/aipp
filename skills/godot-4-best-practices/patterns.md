# Patterns

## Signal Bus / Event Bus (Ch 1, 6)

**When to use**: distant branches, parallel reactions, order irrelevant.
**How**: Autoload with typed signals only; emit; connect in `_ready()`; scale with inner-class namespaces and Event Objects.
**Trade-offs**: no history (pair with pull), no ordering, hidden flow.

## Observable Resource (Ch 4, 6)

**When to use**: persistent state read by several systems (health, inventory).
**How**: setters or `emit_changed()` in a Resource; inject into views via `initialize()`; draw once, then on change.
**Trade-offs**: shared references mutate everywhere.

## Resource Strategy (Ch 2, 4, 7)

**When to use**: same task, swappable algorithm; designer-made variants.
**How**: abstract Resource base, subclasses, `.tres`, `@export` slot, host delegates.
**Trade-offs**: more files; `duplicate()` or Local to Scene for mutable data.

## Node State Machine (Ch 7)

**When to use**: exclusive phases with rule-based transitions.
**How**: `State` base (`enter/exit/update/physics_update`, `transition_requested`), `StateMachine` parent, one child per state, `initial_state`.
**Trade-offs**: too costly for mass entities; overkill for binary toggles.

## Component + Relay (Ch 8)

**When to use**: behaviour shared across class branches.
**How**: `class_name` component nodes; parent wires signals and re-emits globally relevant ones.
**Trade-offs**: denser tree, harder data passing.

## Factory / Spawner (Ch 9)

**When to use**: second or third copy of spawn code; many objects.
**How**: export `product_scene`, `parent_container`; `spawn()` instantiates, parents, positions, emits `product_created`; defer inside physics callbacks.
**Trade-offs**: needless for a unique object.

## Builder / Configuration Object (Ch 9)

**When to use**: one object with many optional parts.
**How**: `RefCounted` builder, each method `return self`, `build()`. Try a config object first.
**Trade-offs**: ceremony for simple objects.

## Command and Queue (Ch 10)

**When to use**: remapping, AI sharing an actor, replay, undo, ordered actions.
**How**: `Command extends RefCounted`, `execute(actor)`; Invoker returns, controller applies; queue with lock, history cap, `is_instance_valid()`; undo caches state in `execute()`.
**Trade-offs**: a hung `await` freezes the queue; do not queue real-time actions.

## Service (Ch 5, 10)

**When to use**: cross-cutting concern (audio, scene loading, network).
**How**: stateless Autoload; `get_node_or_null("/root/Name")` or typed injected variable; dummy in tests.
**Trade-offs**: global coupling if abused.

## Prototype + Data-Driven Config (Ch 11)

**When to use**: many instances sharing stats; balancing; modding.
**How**: static data in Resource/JSON, state on node; validate external files; mods from `user://mods/`.
**Trade-offs**: JSON has no type safety; `.tres` is editor-bound.

## Context Layers (Ch 12)

**When to use**: long-lived, multi-developer, data-heavy projects.
**How**: Presentation / Domain / Persistence; Context creates Pure Data Objects and injects them.
**Trade-offs**: overkill for jams and prototypes.
