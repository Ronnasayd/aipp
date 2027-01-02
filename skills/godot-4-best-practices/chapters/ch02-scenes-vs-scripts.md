# Chapter 2: Deciding Between Scenes and Scripts

## Core Idea

Scenes are declarative (what things are); scripts are imperative (what things do). Most projects need a hybrid, and composition generally scales better than deep inheritance.

## Frameworks Introduced

- **Scene vs script decision**: scene for structure and visuals (UI, Player, Enemy, Levels); stand-alone script for logic with no visual or tree presence (save systems, calculations, spawning, tool scripts).
  - When to use: at the start of every new system.
  - How: define constant structure in the Scene dock, not in `_ready()`; put behaviour in the script; for pure logic extend `RefCounted`, for pure data extend `Resource`.
- **Preload / load / threaded load**
  - When to use: `preload()` for static paths, to avoid a mid-gameplay stutter; `load()` for dynamic paths or rarely seen heavy assets; threaded loading for very large scenes.
  - How (three steps): `ResourceLoader.load_threaded_request()` → poll `load_threaded_get_status()` in `_process()` → `load_threaded_get()` and instantiate, then `set_process(false)`.
- **Three specialization tools**: Inherited Scenes for visual specialization; Script Inheritance for logic specialization; Composition (Components) for functional additions.
- **Resource-based components**: attack/health behaviour as Resources assigned through `@export`.
  - When to use: behaviour reused or tuned across many entities; skip for game jams or a one-off boss.
  - How: base `class_name AttackComponent extends Resource` → subclasses override `attack()` → save `.tres` → host calls `attack_component.attack()`.
- **Hybrid approach**: e.g. `assault_rifle.tscn` (Sprite2D, AudioStreamPlayer, Marker2D), `rifle_stats.tres` (fire rate, damage, rounds), `ballistics.gd` (bullet drop, wind formulae).
- **Prototype first, architect second**: "experimentation > refinement > code cleanup". Extract a component once the same proven behaviour is needed on many enemies (the author's cue: ten).

## Key Concepts

- **`.tscn` (text scene)**: human-readable file with three sections: header (`gd_scene`, uid), resources (`ext_resource`/`sub_resource`), node tree.
- **Instantiation cost**: every node allocates memory, sets properties and registers callbacks at once; deep trees can stutter.
- **RefCounted**: lightweight object freed automatically when no longer used.
- **Resource**: passive data container, saveable as `.tres`; no world position, no per-frame logic.
- **Inherited Scene**: a scene based on another; base changes propagate, properties can be overridden.
- **`@tool`**: runs the script in the editor, for visual debugging and configuration warnings.
- **`class_name`**: registers the type globally and lists it in Create New Node.
- **`@export_group` / `@export_subgroup` / `@export_category`**: collapsible Inspector headers.

## Mental Models

- Use Inheritance for "Is-A" (Goblin is an Enemy); use Composition for "Has-A" (Goblin has a HealthComponent).
- Think of Nodes as machinery and Resources as the fuel that powers them.
- Use a component for anything you plan to reuse or fine-tune; a single custom script only for truly unique behaviour.
- Use synchronous loading for scenes of a few dozen nodes; reach for threads only when you can feel the freeze.

## Anti-patterns

- **Building static structure in code** (`Node.new()`, `add_child()` in `_ready()`): unmaintainable and slower than a scene.
- **`load()` at the moment of firing**: frame stutter.
- **Volatile data or logic embedded in scene properties**: noisy version control diffs.
- **A subclass that changes nothing in behaviour**: should be a component.
- **Mutable Resource shared by reference**: damage to one Goblin damages all ten.
- **`$Path` to a swappable component**: breaks when renamed; `@export` stays linked.

## Code Examples

```gdscript
class_name SaverLoader extends RefCounted

static func save_game(player_health: int) -> void:
    var file = FileAccess.open("user://savegame.data", FileAccess.WRITE)
    file.store_var(player_health)
    file.close()

static func load_game() -> int:
    var file = FileAccess.open("user://savegame.data", FileAccess.READ)
    var player_health: int = file.get_var()
    file.close()
    return player_health
```

What it demonstrates: pure logic as a static script, no node overhead. Note: no check that `open` succeeded, so loading before any save would fail.

```gdscript
@tool
extends Node2D
@export var radius: float = 100.0:
    set(value):
        radius = value
        queue_redraw()

func _draw() -> void:
    if Engine.is_editor_hint():
        draw_circle(Vector2.ZERO, radius, Color(1, 0, 0, 0.3))
```

What it demonstrates: editor-only range visualization for level designers.

```gdscript
@export var base_stats: Resource # shared template
var current_stats: Resource

func _ready() -> void:
    current_stats = base_stats.duplicate()
```

What it demonstrates: per-instance mutable state. Editor alternative: tick **Local to Scene** on the resource. Share read-only data; duplicate gameplay state.

## Reference Tables

| Feature       | Scene (.tscn)                               | Script (.gd)                                                       |
| ------------- | ------------------------------------------- | ------------------------------------------------------------------ |
| Primary role  | Structure and visuals                       | Behavior and logic                                                 |
| Mental model  | Declarative                                 | Imperative                                                         |
| Best for      | UI, game objects, Levels                    | Data handling, calculations, save systems, state machines, tooling |
| Inheritance   | Visual (propagates to children)             | Logical (shared functions/variables)                               |
| Performance   | Higher memory overhead                      | Lightweight (Object/RefCounted) or standard (Node)                 |
| Key advantage | Visual composition, non-programmer friendly | Reusable logic, cleaner diffs                                      |

| Approach     | Inheritance (`extends`)            | Composition (Components/Resources)    |
| ------------ | ---------------------------------- | ------------------------------------- |
| Relationship | Is-A                               | Has-A                                 |
| Flexibility  | Rigid; base change affects chain   | Mix and match                         |
| Complexity   | Simple start, deep trees get messy | More setup, scales                    |
| Reusability  | One class hierarchy                | Player, Enemy or Crate                |
| When         | Strict shared identity             | Shared capability, different identity |

## Worked Example

Swappable enemy attacks:

```gdscript
# attack_component.gd
class_name AttackComponent extends Resource
func attack():
    print("Default attack")

# tnt_attack.gd
class_name TntAttackComponent extends AttackComponent
func attack():
    print("Throws dynamite")

# enemy script
class_name Enemy extends CharacterBody2D
@export var attack_component: AttackComponent

func perform_attack():
    attack_component.attack()

func _ready() -> void:
    perform_attack()
```

Save each variant as `.tres` (Create New | Resource) and drop it in the Inspector: TNT prints "Throws dynamite", `ArcherAttackComponent` prints "Shoots Arrow".

Note: the book's code-assignment variant calls `tnt_attack_component.new()`; with the class above it should be `TntAttackComponent.new()`.

## Key Takeaways

1. Declare structure in scenes, write behaviour in scripts.
2. Logic with no visual or tree presence is a script (`RefCounted`/`Resource`).
3. `preload()` what is static and needed; thread-load only when the freeze is felt.
4. Inherited Scenes for looks, `extends` for logic, components for added capability.
5. Duplicate (or Local to Scene) any Resource holding mutable state.
6. Prototype, prove the fun, then extract components.

## Connects To

- Ch 1: SRP/OCP motivate components.
- Ch 3: Inherited Scenes and Instancing at project scale.
- Ch 4: Resources and data-driven design.
