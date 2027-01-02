# Chapter 1: Applying SOLID Principles in Godot

## Core Idea

Treat scenes and scripts as classes, and apply SOLID so a project does not collapse under its own weight. The principles guide decisions; they are not laws, and good code serves the game.

## Frameworks Introduced

- **Single Responsibility Principle (SRP)**: a script has only one reason to change.
  - When to use: a script mixes logic and presentation, `_process`/`_physics_process` is a dumping ground, or teammates collide on one file.
  - How: make `_physics_process` a manager that delegates; emit signals instead of touching UI/audio; move behaviour into child nodes with their own scripts (`AudioManager.gd`, `HealthComponent`); inject dependencies with `@export`.
- **Open/Closed Principle (OCP)**: add features without rewriting existing code.
  - When to use: an `if`/`match` on enemy type or node name keeps growing.
  - How: base class + `extends` + overridden methods; or custom Resources (`.tres` variants tuned in the Inspector).
- **Liskov Substitution Principle (LSP)**: a subclass works anywhere its parent is expected.
  - When to use: any override.
  - How: keep method signatures and return types; put extra information in new methods; callers check `has_method` before using them.
- **Interface Segregation Principle (ISP)**: don't force a class to carry methods it doesn't use.
  - When to use: a base class is filling with methods most subclasses never call.
  - How: minimal base class (shared state, `take_damage()`, `_die()`); specific attacks in subclasses; focused signals (`health_depleted`, `ammo_changed`) over `player_updated(data_dict)`; attach a `FlyComponent` only to things that fly.
- **Dependency Inversion Principle (DIP)**: high-level and low-level code both depend on abstractions or signals.
  - When to use: a script reaches into another system through a hard-coded path.
  - How: `@export var target: Node2D` instead of `get_node("../Player")`; children emit signals, parents listen.
- **Signal Bus Pattern**: an Autoload (`Events.gd`) holds the signals; senders emit, receivers connect, neither knows the other.
  - When to use: global communication where calling `AudioManager.play_sound()` directly would couple to one implementation.
- **Feature-based organization**: group files by what they are (`res://Player/`, `res://Enemies/Goblin`, `res://UI/HUD/`), not by file type, so a folder can be moved to a sequel with its dependencies.

## Key Concepts

- **Contract**: the methods and signals other objects rely on, established by a script's class definition.
- **Composition (scenes)**: a scene assembles small single-purpose pieces (HealthBar, HitBox, Inventory) into an encapsulated entity.
- **Dependency injection (DI)**: a script receives its tools from outside instead of creating them with `new()` or `load()`.
- **Duck Typing**: calling whatever has the method (`has_method("attack")`); flexible, less safe.
- **Explicit Typing**: checking `body is Enemy`; type safety and autocomplete, but rejects an unrelated `SpikeTrap` that can attack.
- **Refactoring**: improving design without changing external behaviour.
- **`_get_configuration_warnings()`**: shows a yellow warning triangle in the Scene dock for missing dependencies (with `@tool`).

## Mental Models

- Use the remote-control-and-batteries picture for DI: the remote does not build its batteries.
- Use the "socket, not device" model for DIP: emit `health_changed`; the UI decides how to plug in.
- Use explicit types when you want safety as the project scales; use duck typing when unrelated objects must share one behaviour.
- Use SOLID rigor for long-term or team projects; for prototypes and game jams, get something playable first.

## Anti-patterns

- **Monolithic `Player.gd`** (input, movement, health, HUD, audio): brittle, not reusable for NPCs, causes Git merge conflicts.
- **Type/name checks** (`body.name == "Archer"`, `collider.name == "Door"`): every new type forces editing the Player.
- **Changing an override's return type or arguments**: runtime crash the editor may not warn about.
- **Bloated base class** with shoot, spear and torch methods: dead stubs, misleading API, and every new attack edits the base.
- **Hard-coded paths plus writing internals** (`player.health -= 10`, updating the HUD from an enemy).
- **Type-based folders** (`Scripts/`, `Scenes/`, `Sprites/`): one feature is spread over three places.
- **Over-engineering early**: as harmful as messy code.

## Code Examples

```gdscript
func _physics_process(delta: float) -> void:
    _apply_gravity(delta)
    _handle_movement_input()
    _handle_jump_input()
    move_and_slide()
```

What it demonstrates: SRP at function level; the loop only delegates.

```gdscript
@tool # so the warning code runs in the Editor
extends CharacterBody2D

@export var audio_component: AudioComponent
@export var save_component: SaveComponent

func take_damage(amount: int) -> void:
    if audio_component:
        audio_component.play_sfx("hurt")

func _get_configuration_warnings() -> PackedStringArray:
    var warnings: PackedStringArray = []
    if audio_component == null:
        warnings.append("Audio Component is missing! Check Inspector.")
    return warnings
```

What it demonstrates: typed DI via the Inspector, guarded against forgotten assignment.

```gdscript
# Events.gd (Autoload)
extends Node
signal player_damaged(amount)
signal game_over

# Player.gd
func take_damage(amount):
    Events.player_damaged.emit(amount)

# HealthBar.gd
func _ready():
    Events.player_damaged.connect(_on_player_damaged)
```

What it demonstrates: Signal Bus; UI or audio can be replaced without touching the Player.

Note: the book's DIP anti-pattern defines `attack()` without the base `attack(target)` parameter. Its LSP health percentage `body.get_health() / 50 * 100` divides two ints, so it truncates; divide by `50.0`. Its Resource declaration "class_name extends WeaponStats extends Resource" is garbled; the intent is `class_name WeaponStats extends Resource`.

## Reference Tables

| Principle | Smell                             | Godot tool                       |
| --------- | --------------------------------- | -------------------------------- |
| SRP       | many reasons to change            | child nodes, components, signals |
| OCP       | growing type checks               | `extends`, Resources             |
| LSP       | override changes signature/return | static typing, new methods       |
| ISP       | stub methods, data-blob signals   | components, focused signals      |
| DIP       | `get_node()` hard paths           | `@export`, signals, Autoload bus |

## Worked Example

Extensible interaction system (OCP + ISP). Bad: `if collider.name == "Door": collider.open()`.

1. Define the contract:

```gdscript
# Interactable.gd
class_name Interactable extends Area2D
func interact(user: Node):
    push_warning("Interact not implemented")
```

2. Implement specifics:

```gdscript
# Chest.gd
extends Interactable
func interact(user: Node):
    print("You found gold!")
    queue_free()
```

3. Close the Player:

```gdscript
extends CharacterBody2D
@export var interaction_area: Area2D

func _unhandled_input(event):
    if event.is_action_pressed("interact"):
        var overlapping = interaction_area.get_overlapping_areas()
        for area in overlapping:
            if area is Interactable:
                area.interact(self)
                return
```

Doors, NPCs, Levers and Save Points can now be added without opening the Player script.

## Key Takeaways

1. A scene plus script works as a class; object-oriented design rules apply.
2. Keep process loops as delegators and push responsibilities into child components.
3. Extend with subclasses or Resources instead of type checks.
4. Overrides keep the parent's signature and return type.
5. Keep base classes and signals narrow.
6. Inject with `@export` or signals; don't depend on tree paths.
7. Organize folders by feature, and apply SOLID only where it adds clarity.

## Connects To

- Ch 2: scenes vs scripts, composition vs inheritance.
- Ch 3: loose coupling, signals and folder organization.
