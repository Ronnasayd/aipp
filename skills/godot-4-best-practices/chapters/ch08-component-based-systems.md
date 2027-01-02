# Chapter 8: Creating Component-Based Systems

## Core Idea

Define entities by what they _have_, not what they _are_: an empty container with single-purpose child nodes, wired by signals in the parent.

## Frameworks Introduced

- **Entity-Component (EC) Pattern**: composition over inheritance; entity = container (`Node2D`/`CharacterBody2D`), components = children with isolated data and behavior.
  When: complex entities with overlapping behaviors, universal mechanics, interactive environments.
  How: write components with `class_name`, add via Add Node, export tunables, wire signals in the parent's `_ready()`.
- **Motherboard approach**: the parent has almost no logic; it connects and routes component signals.
- **Component-Based Design (CBD)**: chop a monolith into single-purpose pieces; EC is how the book does it.
- **Event Relay Pattern** (Event Bubbling / Signal Bubbling): a middleman hears a low-level child event and emits a broader one.
  When: distant systems (score, HUD) need a child's event without coupling.
  How: component emits; parent/spawner connects and re-emits; level script updates global state.
- **YAGNI / DRY**: do not build generic components early; extract when the same logic is needed again.

## Key Concepts

- **Deep inheritance trap**: rigid family tree; a script extends only one parent.
- **God class**: every feature in one class, toggled by flags.
- **Pure component**: one responsibility, zero external dependencies.
- **HealthComponent**: extends `Node`; emits `health_changed` and `died`.
- **HitboxComponent**: extends `Area2D`; only emits `hit_received`.
- **Duck Typing**: `has_method("damage")`, no class knowledge.
- **Groups**: `is_in_group("enemy")` tells friend from foe.
- **Magic strings**: hardcoded names that fail silently when mistyped.

## Mental Models

- Components are LEGO bricks: variants come from adding/removing nodes and tweaking exports.
- Inheritance suits simple hierarchies; switch when features must cross branches (turret, healing drone, splitting asteroid).
- Health is the brain (data), hitbox the skin (physics). Several hitboxes can feed one pool: armor halves, weak spot doubles.
- Make the projectile the active agent so the hitbox never asks what hit it.

## Anti-patterns

- **`EventBus.emit()` inside a component**: couples to the project Autoload and floods global channels; let the parent relay.
- **`queue_free()`, particles, loot inside health**: it must not know its owner.
- **Hitbox with an exported HealthComponent**: rigid; a forgotten assignment only warns and drops damage.
- **Enemy calling `GameManager.add_score(10)`**: crashes without a GameManager.
- **Enemy spawned as child of spawner**: dragged when the spawner moves.
- **Components "for the future"**: wasted; one enemy type can keep `health` in its script.

## Code Examples

```gdscript
# health_component.gd
class_name HealthComponent extends Node

signal died
signal health_changed(new_health: float, max_health: float)

@export var max_health: float = 100.0
var current_health: float

func _ready() -> void:
    current_health = max_health

func take_damage(amount: float) -> void:
    current_health -= amount
    health_changed.emit(current_health, max_health)
    if current_health <= 0:
        died.emit()
```

What it demonstrates: dependency-free component.
Note: as written, `died` re-emits on every hit after health reaches 0.

```gdscript
# hitbox_component.gd
class_name HitboxComponent extends Area2D

signal hit_received(damage_amount: float)

func damage(amount: float) -> void:
    hit_received.emit(amount)
```

What it demonstrates: the refactored, blind hitbox.

```gdscript
# player_ship.gd: relay local signal to the EventBus
@onready var health_component: HealthComponent = $HealthComponent

func _ready() -> void:
    health_component.health_changed.connect(_on_health_changed)

func _on_health_changed(current: float, max: float) -> void:
    EventBus.player_health_updated.emit(current, max)
```

```gdscript
# laser.gd
var damage_payload: float = 10.0

func _on_area_entered(area: Area2D) -> void:
    if area.is_in_group("enemy"):
        if area.has_method("damage"):
            area.damage(damage_payload)
            queue_free()
```

What it demonstrates: Groups plus Duck Typing; new enemies never require laser edits. Prefer `const GROUP_ENEMY = "enemy"` in `GameGlobals.gd`.

```gdscript
# EnemySpawner.gd
class_name EnemySpawner extends Marker2D
@export var enemy_scene: PackedScene
@export var spawn_interval: float = 2.0
@export var spawn_container: Node
signal enemy_defeated(score_value: int)

func _ready() -> void:
    var timer = Timer.new()
    timer.wait_time = spawn_interval
    timer.timeout.connect(spawn_enemy)
    add_child(timer)
    timer.start()

func spawn_enemy() -> void:
    var new_enemy = enemy_scene.instantiate()
    var health = new_enemy.get_node_or_null("HealthComponent")
    if health:
        health.died.connect(_on_spawned_enemy_died)
    var parent_node: Node
    if spawn_container:
        parent_node = spawn_container
    else:
        parent_node = get_parent()
    parent_node.add_child(new_enemy)
    new_enemy.global_position = global_position

func _on_spawned_enemy_died() -> void:
    enemy_defeated.emit(100)
```

What it demonstrates: signal relay; `LevelManager` hears `enemy_defeated` and calls `GameManager.add_score(score)`.

## Reference Tables

| Benefits of CBD              | Trade-offs                                   |
| ---------------------------- | -------------------------------------------- |
| Logic written once, reused   | Denser Scene Tree                            |
| Bugs quarantined             | Passing data gets harder                     |
| Team works in separate files | Time lost on generic components never reused |

| Use composition                         | Do not                        |
| --------------------------------------- | ----------------------------- |
| Complex entities, overlapping behaviors | Simple single-purpose objects |
| Universally shared mechanics            | One-off object                |
| Highly interactive environment          | Only "might need it later"    |

| Relay advantage             | Effect                                  |
| --------------------------- | --------------------------------------- |
| Translation                 | Technical events become contextual ones |
| Encapsulation               | Middleman gateway keeps parent clean    |
| Decoupling                  | Only neighbors talk; parts replaceable  |
| Scalability and maintenance | Hierarchical chain is traceable         |

## Worked Example

**Shielded Stun Cruiser.** Six components: Movement, Hitbox, Shield, Health, Stun, Flash.

```gdscript
func _ready() -> void:
    hitbox.hit_received.connect(_route_incoming_damage)
    shield.shield_broken.connect(stun.trigger_stun)
    shield.shield_broken.connect(flash.trigger_flash)

func _route_incoming_damage(amount: float) -> void:
    if shield.current_health > 0:
        shield.take_damage(amount)
    else:
        health.take_damage(amount)
```

**Alien Drone**: `CharacterBody2D` with `Sprite2D`, `CollisionShape2D`, `HealthComponent`, `HitboxComponent` (own shape, group "enemy"). The script connects `health_component.died` to `on_death()`, which frees the node.
Note: the text also says to connect `hit_received` to `take_damage`, but the printed script omits it; without it the drone takes no damage.

## Key Takeaways

1. Use composition once features cross class branches.
2. Components know little; parents wire.
3. Signals stay local; relay only globally relevant data.
4. Separate damage detection from health data.
5. Spawners connect to spawns and re-emit broader events.
6. YAGNI first, DRY when tempted to copy and paste.

## Connects To

- Ch 5: `BaseEnemy`/`KamikazeEnemy` inheritance.
- Ch 6: Event Bus. Ch 7: FSM and Strategy.
- Ch 9: Factory and Builder automate assembly.
