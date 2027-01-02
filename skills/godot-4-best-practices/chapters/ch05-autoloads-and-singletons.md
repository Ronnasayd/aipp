# Chapter 5: Using Autoloads and Singletons

## Core Idea

Autoloads are Godot's Singleton Pattern: persistent, global, single-instance. Use them to manage systems, not data, and keep consumers decoupled through signals or injection.

## Frameworks Introduced

- **Autoloads should manage systems, not data**: the chapter's strict rule.
  - When to use: every time you are about to register an Autoload.
  - How: DON'T autoload `PlayerStats` (player data belongs to the Player node or a Resource); DO autoload `AudioService` (a game-wide service). Keep managers small and single-purpose.
- **Service Locator Pattern**: a central registry objects query for services; an Autoload serves as a native one. A lighter alternative to pure dependency injection.
  - How: use the Autoload as a service provider while local code stays modular.
- **Signal wiring by the context**: the object emits; the enclosing Level or spawner connects it to the global.
  - When to use: fire-and-forget events (coin collected).
  - How: declare signal, emit, connect in the Level's `_ready()`.
- **Setter Injection**: hold the service in a typed variable, default it to the Autoload, allow override.
  - When to use: continuous queries (audio, save manager) where signals get convoluted.
  - How: `@abstract` interface, Autoload extends it, consumer types its var with it, tests assign a dummy.

## Key Concepts

- **Singleton Pattern**: exactly one instance with a single global access point.
- **Autoload**: existing script or scene registered in Project Settings (Globals tab), instantiated as a direct child of the root, beside the Level (`/root/AudioManager` vs `/root/MainLevel`).
- **God Object anti-pattern**: one global that knows too much and does too much.
- **Tight coupling**: an unbreakable required dependency between two pieces of code.
- **Event Bus / Signal Bus / Signal Hub**: an Autoload that only relays global signals.
- **Dependency injection**: dependencies are handed in from outside instead of fetched.
- **Static func**: stateless function on a `class_name` script, callable without a node.
- **Collision Layers and Collision Masks**: what an object is vs what it interacts with.

## Mental Models

- Ask "Does this really need to be global?" before creating an Autoload; the answer is often no.
- Use an Autoload when a system must survive `change_scene_to_file()` / `change_scene_to_packed()`.
- Global accessibility is not global storage.
- Use groups for one-to-many (player death triggering many reactions); a Singleton call is usually one-to-one.

## Anti-patterns

- **Player or level state in an Autoload**: persists after returning to the menu, needs manual reset, collapses with local multiplayer.
- **Heavy visual scenes in an Autoload** (3D pause menu, particles): loaded in memory forever.
- **God Object `GameManager`/`Global.gd`**: race conditions, memory bloat, refactoring across many scripts, untestable systems.
- **Leaf object calling a global directly** (`GameManager.add_score(10)` in Coin): crashes in isolated tests or other projects.
- **Hardcoded `preload("res://...")` for spawnables**: magic strings, programmer bottleneck, rigid scaling.
- **Everything on Layer 1 / Mask 1**: physics computes and reports useless overlaps.

## Code Examples

```gdscript
class_name Coin extends Area2D

signal coin_collected(amount: int)

func _on_body_entered(body: Node2D) -> void:
    coin_collected.emit(10)
    queue_free()
```

```gdscript
class_name level extends Node2D

func _ready() -> void:
    $Coin.coin_collected.connect(GameManager.add_score)
```

What it demonstrates: the reusable object knows nothing; the context wires it to the global.

```gdscript
# AudioServiceInterface.gd
@abstract
class_name AudioServiceInterface extends Node

@abstract
func play_sfx(sound_name: String) -> void:
    pass
```

Note: the book gives an `@abstract` method a `pass` body. This contradicts Chapter 4, where the abstract method has no body; declare it without `:` and `pass`.

```gdscript
class_name Player extends CharacterBody2D

var audio_service: AudioServiceInterface

func _ready() -> void:
    audio_service = AudioManager  # default, override allowed

func jump() -> void:
    audio_service.play_sfx("jump")
```

```gdscript
# AudioDummy.gd
class_name AudioDummy extends AudioServiceInterface

func play_sfx(sound_name: String) -> void:
    pass
```

```gdscript
func test_player_jump() -> void:
    var player = Player.new()
    player.audio_service = AudioDummy.new()
    player.jump()
```

What it demonstrates: testing without the audio engine. Note: `Player` and `AudioDummy` are Nodes, so a real test should free them.

```gdscript
func die() -> void:
    get_tree().call_group("game_listeners", "on_player_died")
```

What it demonstrates: group broadcast that does nothing, rather than crashing, if no one listens.

## Reference Tables

Table 5.1:

| Approach               | Best for                                                            | Advantages                                       | Drawbacks                                                            |
| ---------------------- | ------------------------------------------------------------------- | ------------------------------------------------ | -------------------------------------------------------------------- |
| Autoloads (Singletons) | Persistent background systems (audio, event buses, network sockets) | Survive scene changes; global without node paths | God Objects; tight coupling if used for local logic                  |
| Custom Resources       | Static data, item stats, inventory states, config                   | Decoupled from Scene Tree; lightweight; reusable | No continuous logic (`_process`); manual save/load for dynamic state |
| Groups                 | Batch operations, semantic tagging ("Enemies", "Destructibles")     | Loose coupling; commands many nodes              | Magic strings, no autocomplete, silent failures                      |
| Static Functions       | Stateless utilities and math (custom RNG)                           | No node needed; organized                        | No active state or lifecycle functions like `_ready`                 |

Note: the table also says static functions cannot interact with the Scene Tree, but the prose says they can if you pass in a Node or query `Engine.get_main_loop()`, and that `static var` can hold class-level state.

Sound Autoload use cases: Audio Managers, Scene Loaders/SceneManager (fade, progress bar, `ResourceLoader`), Network Managers (ENet peer survives scene swaps), Event Bus, application-level configuration (resolution, volume).

## Worked Example

Coin refactor:

1. Naive: `GameManager` Autoload with `score`, `is_paused`, `add_score(points)`, `toggle_pause()` (sets `get_tree().paused`). Coin calls `GameManager.add_score(10)`. Explicitly marked as not for production.
2. Problem: Coin cannot run without that exact Autoload.
3. Fix: Coin emits `coin_collected(10)`; Level connects it to `GameManager.add_score`.

Data-driven spawning in Void Defenders:

```gdscript
class_name MainLevel extends Node2D

@export var enemy_spawner: Timer
@export var enemy_scenes: Array[PackedScene]

func _ready() -> void:
    enemy_spawner.timeout.connect(_on_spawn_timer)
    enemy_spawner.start()

func _on_spawn_timer() -> void:
    var enemy: Node2D = enemy_scenes.pick_random().instantiate()
    add_child(enemy)
    var screen_width: float = get_viewport_rect().size.x
    enemy.global_position = Vector2(randf_range(50.0, screen_width - 50.0), -50.0)
```

(Condensed: the book stores the picked scene in a typed temporary.) Exported references survive renames and moves (scenes are saved by UID), designers edit the list in the Inspector, and the same script could drive an `AsteroidSpawner`.

Layers: 1 Player, 2 Projectiles, 3 Enemies. Laser: layer 2, mask 3. Player: layer 1. Enemies: layer 3, mask 1 and 2. Filtering happens in C++ before GDScript is alerted and enables friendly fire, ghost walls or liquid zones by checkbox.

## Key Takeaways

1. Autoloads give persistence, global access and a guaranteed single instance.
2. Restrict them to services; player state goes in nodes or shared Resources.
3. Wire leaf objects to globals from the Level, via signals.
4. Inject services through a typed variable so tests can swap a dummy.
5. Prefer static functions for stateless utilities and shared Resources for shared state.
6. The summary favors a signal-only Event Bus over Groups: autocomplete and type safety instead of magic strings.
7. Export scene arrays instead of hardcoding paths.

## Connects To

- Ch 3: Event Bus first built for Void Defenders.
- Ch 4: Resources, static functions, `@abstract`, the enemies now spawned.
- Ch 6: Event Bus in depth, Observable Resources.
