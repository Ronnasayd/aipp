# Chapter 11: Adopting Data-Driven Design

## Core Idea

Code dictates _how_ the game works; external data dictates _what_ the game is. Move configuration into Resources or JSON, validate anything from outside, and modding becomes nearly free.

## Frameworks Introduced

- **Data-Driven Design (DDD)**: separate logic from configuration.
  - When to use: balancing, many content variants, designer/writer workflows, modding.
  - How: programmers write generic logic ("deal X damage at Y speed"); designers fill X and Y via JSON, CSV or custom Resources in the Inspector.
- **Hard architecture / soft architecture**: hard = low-level universal systems that rarely change (physics, rendering server, core input handlers); soft = game-specific logic (power-ups, inventory). Soft architecture holds no hardcoded numbers.
- **Prototype Pattern**: create objects by copying or referencing a master object.
  - When to use: many instances sharing stats.
  - How: **Prototype** (shared static data, a Custom Resource `.tres`) + **Instance** (node holding only unique state) ; sub-prototypes nest for variation (movement, weapon).
- **Zero-Trust policy**: "Never trust, always verify" for any external file.
  - How: existence, readability, syntax, root structure, key, type checks; abort safely at the first failure.
- **Mod Loading Pipeline** (5 steps): discovery in `user://mods/`, parsing and validation, texture loading, dynamic prototype creation, injection into a central Autoload.

## Key Concepts

- **Data-Oriented Design (DOD)**: hardware-level memory-layout optimization for CPU cache, not the same as DDD; in Godot generally left to the C++ servers.
- **Logic vs Configuration**: rules of the game vs the numbers, text and assets filling them.
- **Resource as stateless calculator**: a sub-prototype method receives physical state and returns a result, storing nothing.
- **Shared reference**: all instances see the same Resource in memory.
- **`@export`**: creates the Inspector slot that bridges programmer and designer.
- **`.pck`**: Godot's Project Pack archive of exported content; by default an open archive, encryption optional, but not easy for players to edit.
- **`user://`**: writable folder on the player's OS, outside the packed archive.
- **Live reload**: a hotkey (F5) re-reads JSON while the game runs.

## Mental Models

- Think of code as the engine and configuration as the fuel.
- Use Resources (`.tres`) when editors work inside Godot; use JSON when writers, freelancers, translators or modders work outside it.
- Prefer plain text over binary when humans must debug and edit.
- Static data in the Resource, current state on the Node.

## Anti-patterns

- **Subclass per content item** (`FireSword` with `damage = 50`): data trapped in logic; change requires code edit and recompile.
- **Hardcoded values in behavior scripts**, even as constants: designers must dig through GDScript.
- **Mutable state in a shared Resource**: shooting one enemy drains the health of all 50.
- **Per-instance copies of shared stats**: wasted memory and 50 places to update.
- **Blindly injecting JSON**: typos crash, missing sections cause null errors, hostile values can overflow memory or break logic.

## Code Examples

```gdscript
class_name LevelLoader extends Node

func load_level_data(file_path: String) -> Dictionary:
    if not FileAccess.file_exists(file_path):
        push_error("Level file not found: ", file_path)
        return {}
    var file: FileAccess = FileAccess.open(file_path, FileAccess.READ)
    var json_text: String = file.get_as_text()
    var json: JSON = JSON.new()
    var error: Error = json.parse(json_text)
    if error != OK:
        push_error("JSON Parse Error at line ", json.get_error_line(), ": ", json.get_error_message())
        return {}
    var data = json.get_data()
    if typeof(data) != TYPE_DICTIONARY:
        push_error("Invalid JSON format: Expected a base object/dictionary.")
        return {}
    if not data.has("waves") or typeof(data["waves"]) != TYPE_ARRAY:
        push_error("Level data is missing a valid 'waves' array.")
        return {}
    return data
```

What it demonstrates: a staged checkpoint that fails gracefully with `{}`.
Note: the text lists a readability check, but the code never checks whether `FileAccess.open` returned null. Wave entries are not validated either.

```gdscript
func load_external_texture(path: String) -> ImageTexture:
    if not FileAccess.file_exists(path):
        push_warning("Mod asset missing: ", path)
        return null
    var image: Image = Image.new()
    var error: Error = image.load(path)
    if error != OK:
        push_warning("Failed to load mod image: ", path)
        return null
    return ImageTexture.create_from_image(image)
```

What it demonstrates: runtime loading of player `.png`/`.jpg`; raw `Image` must become a texture before a `Sprite2D` or UI node can use it.

```gdscript
func create_and_inject_mod(mod_id: String, parsed_json: Dictionary, custom_texture: Texture2D) -> void:
    var new_prototype: EnemyPrototype = EnemyPrototype.new()
    new_prototype.display_name = parsed_json["display_name"]
    new_prototype.base_health = parsed_json["base_health"]
    new_prototype.base_speed = parsed_json["speed"]
    new_prototype.sprite_texture = custom_texture
    if not EnemyDatabase.has_enemy(mod_id):
        EnemyDatabase.register_enemy(mod_id, new_prototype)
```

What it demonstrates: building a Resource from JSON and registering it so built-in and modded enemies look identical to the game.
Note: keys are read without validation here; the chapter assumes they were checked earlier.

## Reference Tables

| Approach             | Concern                                               |
| -------------------- | ----------------------------------------------------- |
| Data-Driven Design   | architecture: logic vs config, tweakable and moddable |
| Data-Oriented Design | performance: memory layout, cache efficiency          |

| Storage          | Strength                              | Limit                            |
| ---------------- | ------------------------------------- | -------------------------------- |
| Resource `.tres` | native, Inspector editing, nesting    | tied to the Godot editor         |
| JSON             | editable anywhere, mirrors Dictionary | no type safety, needs validation |
| Binary           | smaller, faster                       | hard to debug or edit            |

## Worked Example

Void Defenders enemy, refactored:

1. Start: `BruiserEnemy` with `var speed: float = 150.0` inside `_physics_process`.
2. Generic `EnemyController` with `@export var stats: EnemyData`; `velocity = Vector2.RIGHT * stats.speed`.
3. Prototype:

```gdscript
class_name EnemyPrototype extends Resource
@export var display_name: String
@export var base_health: int
@export var base_speed: float
@export var movement_logic: MovementPrototype
@export var weapon_loadout: WeaponPrototype

# movement_prototype.gd
class_name MovementPrototype extends Resource
func calculate_velocity(current_pos: Vector2, target_pos: Vector2, speed: float) -> Vector2:
    return Vector2.ZERO

# kamikaze_movement.gd
class_name KamikazeMovement extends MovementPrototype
func calculate_velocity(current_pos: Vector2, target_pos: Vector2, speed: float) -> Vector2:
    return (target_pos - current_pos).normalized() * speed
```

4. `EnemyInstance` (`CharacterBody2D`) copies `base_health` into its own `current_health` in `_ready`, and in physics calls `stats.movement_logic.calculate_velocity(global_position, player.global_position, stats.base_speed)` if non-null.
5. Drag a different movement `.tres` into the slot to change behavior, no new script.

Note: the chapter's first `EnemyPrototype` has `prototype_id`, `movement_speed` and `sprite_texture`; the nested version drops them and uses `base_speed`, yet the mod code still sets `sprite_texture`. `player` is never declared.

External wave file: `{"level_name", "base_difficulty", "waves": [{"enemy_id": "scout", "count": 5, "delay": 1.0}]}`.

## Key Takeaways

1. DDD is not DOD.
2. No hardcoded numbers in soft architecture.
3. Share static data through prototypes; keep mutable state per instance.
4. Nest Resources to compose behavior without deeper node trees or inheritance.
5. Validate every external file and fail gracefully.
6. Live-reload JSON to shorten balance iteration.
7. Modding = `user://mods/` + validation + runtime prototypes + a database Autoload.

## Connects To

- Ch 10: Services/Autoloads as the home for `EnemyDatabase`.
- Earlier chapters: Resources for stats and weapon strategies.
- Ch 12: orchestrating moment-to-moment game flow (waves).
