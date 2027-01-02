# Chapter 6: Applying Event-Driven Patterns

## Core Idea

Objects broadcast what happened instead of pushing data to specific targets. Signals, an Event Bus, Notifications and Observable Resources replace brittle node paths.

## Frameworks Introduced

- **Call Down, Signal Up, Event Out**: the expanded golden rule.
  - Call Down: parent calls children directly (`hitbox.enable()`).
  - Signal Up: child never knows its parent; it emits (`health_depleted`) and whoever cares reacts.
  - Event Out: unrelated branches communicate through a Global Event Bus (`player_died`).
- **Event Bus Pattern (publisher/subscriber)**: an Autoload holding only signal definitions.
  - When to use: sender and receiver are in distant branches and Signal Up would mean relay chains and plumbing in the Level.
  - How: `extends Node` script, typed signals, register as Autoload, emitters `.emit()`, listeners connect in `_ready()`.
- **One-Hop Rule**: an event triggers a final reaction (UI, sound, single state change), not more events. Strict chains go to a Manager that listens once and calls the steps directly.
- **Namespacing and Event Objects**: inner classes group signals (channel); a data object is the single signal argument (payload).
- **Observable Resources** (Observer Pattern): a Resource whose setters emit signals.
  - When to use: persistent state read by several systems.
- **Push/Pull**: subscribe to future changes (push) and read the current value in `_ready()` (pull).

## Key Concepts

- **Callable**: a function passed by reference (`_on_enemy_died`, no parentheses).
- **await**: pauses a function until a signal fires.
- **Notifications**: integer engine messages handled in `_notification(what)`.
- **Polling**: checking state every frame.
- **Event Object**: lightweight class or Dictionary bundling event data.
- **Duck Typing**: `has_method()` check before calling.
- **Static Typing**: restrict by class (`is PlayerShip`, `player: PlayerShip`).
- **Race condition**: logic depends on unpredictable timing, e.g. a signal fires before the listener connects.
- **Sentinel value**: an impossible value with a meaning (`ammo = -1` means infinite).

## Mental Models

- Use the Event Bus for actions (verbs: jumped, boss died) and Observable Resources for state (nouns: health, ammo, master volume).
- Use Namespacing when there are too many signals; Event Objects when one signal carries complex or changing data. Professional projects almost always use both.
- Use the Event Bus only for parallel reactions where order does not matter.
- Use `has_method` for flexibility across unrelated types; Static Typing for safety, autocomplete and speed, at the price of tighter coupling.

## Anti-patterns

- **`get_node("../CanvasLayer/HealthBar")` / `get_parent().add_score()`**: breaks on move, rename or isolated testing.
- **Cascading events**: A emits B emits C; unreadable and can loop forever.
- **Event Bus for sequential logic** (score must update before victory check): race conditions.
- **Anonymous global critical events**: any script can fire `level_completed`; require a `source`/`sender` (and `reason`) argument.
- **Growing signal argument lists**: changing `enemy_destroyed(points)` to add `pos` breaks every listener.
- **Stateless bus with no way to pull**: late subscribers miss the value (HUD shows 0 lives).

## Code Examples

```gdscript
# Player.gd
signal health_changed(new_value)

func take_damage(amount: int) -> void:
    health -= amount
    health_changed.emit(health)
```

What it demonstrates: inversion of responsibility; the UI listens.

```gdscript
func spawn_enemy() -> void:
    var enemy = enemy_scene.instantiate()
    add_child(enemy)
    enemy.died.connect(_on_enemy_died)

func play_cutscene() -> void:
    animation_player.play("intro")
    await animation_player.animation_finished
    start_game()
```

What it demonstrates: connecting runtime-spawned objects; linear sequencing.

```gdscript
# EventBus.gd (Autoload)
extends Node

signal score_changed(new_amount: int)
signal player_lives_changed(current_lives: int)
signal weapon_changed(weapon_name: String, ammo: int)
```

```gdscript
# BaseEnemy.gd
func die() -> void:
    EventBus.score_changed.emit(score_value)
    queue_free()

# HUD.gd
func _ready() -> void:
    EventBus.score_changed.connect(update_score)
```

What it demonstrates: publisher and subscriber never touch. Suppress "unused signal" warnings with `@warning_ignore("unused_signal")`.
Note: the signal parameter is `new_amount`, but the enemy emits a delta (`score_value`) and the HUD does `score += amount`.

```gdscript
class PlayerEvents:
    signal health_changed(new_health: int)
    signal died

var Player = PlayerEvents.new()
# EventBus.Player.health_changed.emit(health)
```

```gdscript
# enemy_death_event.gd
class_name EnemyDeathEvent extends RefCounted

var points: int
var position: Vector2
var enemy_type: String
```

```gdscript
var death_event = EnemyDeathEvent.new()
death_event.points = 100
death_event.position = global_position
EventBus.enemy_destroyed.emit(death_event)
# signal enemy_destroyed(event: EnemyDeathEvent)
```

```gdscript
func _notification(what: int) -> void:
    match what:
        NOTIFICATION_WM_FOCUS_OUT:
            get_tree().paused = true
        NOTIFICATION_WM_CLOSE_REQUEST:
            save_game()
```

What it demonstrates: engine events without custom signals (auto-pause, save on quit).

```gdscript
extends Resource
class_name PlayerStats

signal shield_capacity_changed(new_capacity: int)

@export var max_shield: int = 50:
    set(value):
        max_shield = value
        shield_capacity_changed.emit(max_shield)
```

What it demonstrates: Observable Resource; `stats.max_shield = 100` updates all subscribers.

## Reference Tables

Table 6.1:

| Feature       | Signals                                    | Notifications                                                     |
| ------------- | ------------------------------------------ | ----------------------------------------------------------------- |
| Direction     | One object speaks, many listen             | Engine tells a specific object                                    |
| Customization | Your names and arguments                   | Only Godot's integer constants                                    |
| Performance   | Slightly slower (parsing overhead)         | Extremely fast (C++ level calls)                                  |
| Best used for | Gameplay logic, UI updates, quest triggers | Memory management, OS interactions, object cleanup (`_exit_tree`) |

## Worked Example

Void Defenders power-ups:

1. `BasePowerup` scene: Area2D with Sprite2D, CollisionShape2D, VisibleOnScreenNotifier2D; layer 5 (Powerups), mask 1 (Player).
2. Base script moves down at `speed = 100.0`, frees itself off screen, and exposes a virtual function:

```gdscript
class_name BasePowerup extends Area2D

func _on_body_entered(body):
    if body is PlayerShip:
        apply_powerup(body as PlayerShip)
        queue_free()

func apply_powerup(player: PlayerShip) -> void:
    pass
```

3. Inherited scenes use "Extend Script..." and override only `apply_powerup`: `player.activate_shield()`, `player.activate_speed_boost()`, `player.upgrade_weapon()`.
4. The safety evolves in three steps: blind direct call, then `has_method("activate_shield")` (magic string, silent typo), then `is PlayerShip`.
5. `MainLevel` gets a `PowerupSpawner` Timer and `@export var powerup_scenes: Array[PackedScene]`, mirroring enemy spawning; it never learns what a power-up is.
6. HUD (CanvasLayer > Control) subscribes to the three bus signals, pulls initial values, rebuilds score digits from `digit_textures` (indices 0-9) and life icons (`custom_minimum_size = Vector2(32, 32)`). A preconfigured `life_icon.tscn` is the noted alternative.
7. State goes in `PlayerStats` with setters that emit on the bus:

```gdscript
@export var current_lives: int = 3:
    set(value):
        current_lives = value
        EventBus.player_lives_changed.emit(current_lives)
```

Note: the book is inconsistent here. The HUD reads `EventBus.current_lives` while calling it a "GameState Autoload"; a paragraph says the bus became stateful; the listings keep the bus stateless with state in `PlayerStats`. Follow the latter and pull from the Resource.

## Key Takeaways

1. Call Down, Signal Up, Event Out.
2. The Event Bus holds signals only; keep event chains to one hop.
3. Never rely on listener order; use direct calls for dependent steps.
4. Use typed signals, namespaces and Event Objects to scale the bus.
5. Use Notifications for engine and lifecycle events, signals for gameplay.
6. Signals have no history: pair push with pull.
7. Observable Resources for state, Event Bus for actions.

## Connects To

- Ch 3: Call Down, Signal Up and the first Event Bus.
- Ch 4: Resources, RefCounted, virtual methods, inheritance.
- Ch 5: Autoload rules and data-driven spawning reused here.
- Ch 7: State and Strategy Patterns build on this decoupling.
