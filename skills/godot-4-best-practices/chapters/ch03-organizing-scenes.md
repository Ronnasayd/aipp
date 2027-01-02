# Chapter 3: Organizing Scenes for Scalability

## Core Idea

Build shallow, self-contained, loosely coupled scenes that run alone (F6). Clarity, not minimal node count, is the goal.

## Frameworks Introduced

- **Rule number 1: Keep scenes shallow**
  - When to use: gameplay objects; UI Container chains are the justified exception.
  - How: split into sub-scenes (an `Engine` scene with thruster sprites and sounds); reference internals with Scene Unique Nodes (`%ShieldBar`) or `@export`.
- **Rule number 2: Instancing is best for reuse**
  - When to use: the same node structure appears twice (Fuel Canister, Pause Menu).
  - How: one authoritative scene; `preload` + `instantiate()` + `add_child()` for runtime spawns (projectiles, loot, waves).
- **Rule number 3: Loose coupling between scenes**
  - When to use: communication across unrelated scenes (Player to UI or Game Manager).
  - How: signals; wire the listener with an `@export` reference to the emitter, `connect` in `_ready()`.
- **Call Down, Signal Up**: parents call children's methods; children emit signals. Siblings never reference each other: `WeaponComponent` signals up, the ship calls down to `MovementComponent`.
- **Groups**: logical tags independent of hierarchy. How: `add_to_group("Destructible")`, then `get_tree().call_group("Destructible", "take_hit", 100)`. Keep names semantic, one concept per group.
- **Naming conventions**: role prefixes (`UI_`, `Enemy_`, `Menu_`, `Btn_`, `Lbl`); snake_case files; PascalCase root node; `enemy_controller.gd` defines `class_name EnemyController`.
- **Type-Based Organization**: `Assets/`, `Scenes/`, `Scripts/` (Scripts mirroring Scenes). Type or Feature both work; the rule is that the whole team follows one (Predictability over Preference). Note: Ch 1 argued for feature-based folders.

## Key Concepts

- **Modular scene**: self-contained unit that does not depend on a specific parent.
- **Scene Unique Node**: "Access as Unique Name"; `%Name` survives moves within the scene.
- **Runtime Instancing**: creating scene copies in code for dynamic content.
- **Inherited Scene**: linked variation of a base (`BaseEnemy.tscn` → `KamikazeDrone.tscn`); children show in orange.
- **Scene Tree bloat**: too many or needlessly complex active nodes; slows development and runtime.
- **EventBus**: Autoload holding global signals; type-safe alternative to string-based group calls.
- **`queue_free()`**: safe deletion at end of frame.

## Mental Models

- Use hierarchy to build objects (spatial ownership); use groups to organize them logically.
- Use a direct reference when the child is intrinsic to the scene (`blaster.fire()`); use signals across scenes.
- Use `%Name` for private internals; too many `@export`s clutter the Inspector and let designers clear essential references.
- Use an EventBus for broadcasts; keep `call_group` for simple states such as pausing all enemies.

## Anti-patterns

- **One giant scene**: merge conflicts and fragile paths.
- **Hard-coded cross-scene paths** (`get_node("../CockpitUI/HealthBar")`): break on moves, block isolated testing.
- **Children calling parents** or siblings calling each other.
- **Copy-pasting node structures** into many levels: every change repeats per copy.
- **`call_group` for anything strict**: magic string, assumed signature, no IDE tracing.
- **Nodes used only to store data** (stats, inventory, settings): use Resources.
- **Bullet added as a child of the ship**: it moves with the ship.

## Code Examples

```gdscript
class_name PlayerShip extends CharacterBody2D

signal hull_damaged(amount)
var health: int = 50

func take_damage(amount: int) -> void:
    health -= amount
    hull_damaged.emit(health)
```

```gdscript
extends Control
@export var player_node: Node2D # set in the Inspector

func _ready() -> void:
    if player_node:
        player_node.hull_damaged.connect(_on_player_hull_damaged)

func _on_player_hull_damaged(new_health: int) -> void:
    pass # update the bar
```

What it demonstrates: Signal Up with no node paths; more listeners (alarm sound) need no Player change.

## Reference Tables

| Strategy         | Best used for                    | Example                                        |
| ---------------- | -------------------------------- | ---------------------------------------------- |
| Instancing       | Composition, multiple copies     | Asteroids; Laser Cannon on PlayerShip          |
| Inherited Scenes | Specialization with shared logic | Fast Interceptor / Heavy Bomber from BaseEnemy |

| Symptom                             | Fix                                             |
| ----------------------------------- | ----------------------------------------------- |
| Endless scrolling in Scene Tree     | Modularize into `.tscn` files and instance      |
| Broken paths / null instance errors | `%Bar` or signals                               |
| Copy-paste fatigue                  | Base scene + Inherited Scenes                   |
| Slow load times                     | Runtime Instancing of heavy objects when needed |

## Worked Example

Void Defenders (modular space shooter):

1. `event_bus.gd` as Autoload: `score_changed(new_amount: int)`, `player_lives_changed(current_lives: int)`, `weapon_changed(weapon_name: String, ammo: int)`, each under `@warning_ignore("unused_signal")`.
2. `laser.tscn`: Area2D + Sprite2D, CollisionShape2D, VisibleOnScreenNotifier2D. Exports `speed = 1000.0`, `damage = 10`; moves along `Vector2.UP.rotated(rotation)`; frees itself off screen; on `area_entered`, if `has_method("take_damage")`, damages and frees.
3. `plasma_blaster.tscn`: Inherited Scene with speed 1250.0, damage 50, new texture (a `WeaponStats` Resource is recommended for larger games).
4. `Blaster` scene: Muzzle (Marker2D), CooldownTimer (0.5s, One Shot), FireSound. It holds `Array[PackedScene]`:

```gdscript
func fire() -> void:
    if not cooldown_timer.is_stopped():
        return
    if projectile_scenes.is_empty():
        return
    var shot = projectile_scenes[current_weapon_index].instantiate()
    get_tree().root.add_child(shot)
    shot.global_position = muzzle.global_position
    shot.rotation = global_rotation
    fire_sound.play()
    cooldown_timer.start()
```

Special ammo (5 shots after `upgrade_weapon()`) counts down, reverts to index 0, and emits `EventBus.weapon_changed`.

5. `PlayerShip` (CharacterBody2D, group `Player`) instances the Blaster:

```gdscript
if Input.is_action_pressed("fire_weapon"):
    blaster.fire() # Call Down

func lose_life() -> void:
    current_lives -= 1
    EventBus.player_lives_changed.emit(current_lives) # Signal Up
    if current_lives <= 0:
        get_tree().call_deferred("reload_current_scene")
```

`take_damage` lets a shield absorb one hit, else reduces `current_health` and calls `lose_life()` at 0. The scene runs in an empty test level.

Note: the book's `lose_life()` never resets `current_health`, so after the first death every further hit costs a life.

## Key Takeaways

1. A scene should have one purpose and run on its own.
2. Keep gameplay trees shallow; nest deeply only for UI layout.
3. Instance what repeats; inherit what specializes.
4. Call Down, Signal Up.
5. Prefer EventBus signals over `call_group` for complex broadcasts.
6. Agree naming and folder conventions as a team.
7. Fight bloat with dynamic load/free, Resources for data, and regular refactoring.

## Connects To

- Ch 1: SRP, DIP, Signal Bus.
- Ch 2: instancing, Inherited Scenes, preload.
- Ch 4: When Not to Use Nodes (Resources, data-driven patterns).
