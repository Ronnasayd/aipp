# Chapter 4: When Not to Use Nodes

## Core Idea

"Everything is a Node" refers to the Scene Tree, not the whole codebase. Nodes are for simulation and presentation; data belongs in Resources and pure logic in RefCounted/Object scripts.

## Frameworks Introduced

- **Three questions for the Scene Tree**: Does the object need to draw something on screen? Does it need to collide physically? Does it need to exist in the spatial hierarchy (parent/child transforms)?
  - When to use: before making any new system a node.
  - How: three "No" answers mean it likely should not be a node. Exception: utility nodes that depend on Scene Tree internals (Timer, AudioStreamPlayer, AnimationPlayer). Pure data, math or abstract logic goes in a Resource or plain Object.
- **The hierarchy of lightweight objects**: Object, then RefCounted, then Resource, each adding capability; Node is the heavy tier.
  - When to use: choosing a base class.
  - How: pick the lowest tier that has the features you need (see table).
- **Model-View-Controller (MVC) Pattern**: Model is a pure Resource, View is the UI nodes, Controller is a script that listens to the model's signals and tells the view what to draw.
  - When to use: inventory, cargo and other UI over persistent data.
  - How: inject the model at runtime through `initialize()`, connect `changed`, draw once, then redraw on change.
- **Strategy Pattern with Resources** (Data-Driven Design): behaviors are swappable Resource assets instead of `if/else` chains.
  - When to use: enemy attacks, abilities, items that designers should create without code.
  - How: `@abstract` base Resource with an abstract method, concrete subclasses, exported slot on the node, node just calls the method.

## Key Concepts

- **Inventory Node anti-pattern**: using Scene Tree nodes to represent abstract data such as inventory or cargo items.
- **Object**: lowest base class; fast, manual `free()`, dangling-reference risk (Godot's `Tree` control uses `TreeItem` objects for rows).
- **RefCounted**: deletes itself when the reference count reaches zero; default base when `extends` is omitted (formerly `Reference` in Godot 3).
- **Resource**: extends RefCounted with serialization (`.tres`/`.res`) and Inspector support.
- **emit_changed()**: built-in Resource method that broadcasts the `changed` signal.
- **@abstract**: prevents instantiating the class and forces subclasses to implement abstract methods.
- **Polymorphism**: different subclasses used through one shared interface.
- **Inherited Scene**: a scene built from a base scene; inherited child nodes show in orange.

## Mental Models

- Use a Resource when data is configured by a designer, saved to a file, or shared between objects.
- Use RefCounted when logic or state needs no Scene Tree and no disk persistence (calculators, state machines, combo trackers).
- Use a `static func` when the operation needs no instance data; use an instantiated RefCounted when it must remember something.
- Treat the Scene Tree as a renderer, not a database.

## Anti-patterns

- **Items as child nodes** (`add_child()` to store, `get_children()` to read): memory overhead per item, complex saving (serialize children and re-instantiate), tangled `get_node()` dependencies, data lost if the UI nodes are deleted.
- **Manager node for pure math** (combat, loot): inherits tree machinery it never uses.
- **Damage formula inside Player**: violates the Single Responsibility Principle.
- **Exporting runtime player data into the UI** in production: risk of data bleed between save files; inject it instead.
- **Monolithic Enemy.gd with thousands of lines of `if/else`**: use attack Resources.

## Code Examples

```gdscript
# ItemData.gd
class_name ItemData extends Resource

@export var name: String = "Ship Item"
@export_multiline var description: String = ""
@export var icon: Texture2D
@export var stackable: bool = false
@export var trade_value: int = 10
```

```gdscript
# CargoData.gd
class_name CargoData extends Resource

@export var items: Array[ItemData] = []

func add_item(new_item: ItemData):
    items.append(new_item)
    emit_changed()

func remove_item(index: int):
    items.remove_at(index)
    emit_changed()
```

What it demonstrates: data as Resources with a typed array and change notification.

```gdscript
@abstract class_name AttackPattern extends Resource

@export var damage: int = 10
@export var cooldown: float = 1.0

@abstract func execute(user: Node2D, target: Node2D) -> void
```

```gdscript
# PlasmaBurst.gd
extends AttackPattern

@export var fire_speed: float = 500.0
@export var projectile_scene: PackedScene

func execute(user: Node2D, target: Node2D) -> void:
    var plasma = projectile_scene.instantiate()
    plasma.position = user.position
    plasma.direction = (target.position - user.position).normalized()
    user.get_parent().add_child(plasma)
```

```gdscript
class_name EnemyDrone extends CharacterBody2D

@export var attack_pattern: AttackPattern
@export var target: Node2D

func _on_attack_timer_timeout() -> void:
    if target:
        attack_pattern.execute(self, target)
```

What it demonstrates: composition over inheritance; the drone knows when to attack, not how.
Note: the book's prose says `execute()` "contains the `pass` keyword", but the code has no body (correct for an abstract method). It also calls the script `PlasmaBurstAttack.gd` while the listing is `PlasmaBurst.gd`.

```gdscript
class_name DamageRoll extends RefCounted

var raw_damage: int
var armor_penetration: int

func _init(attacker_power: int, penetration: int) -> void:
    raw_damage = attacker_power
    armor_penetration = penetration

func calculate_against(target_armor: int) -> int:
    var effective_armor = max(0, target_armor - armor_penetration)
    var final_damage = raw_damage - (effective_armor / 2)
    return max(0, final_damage)
```

What it demonstrates: short-lived logic object; `DamageRoll.new(...)` is freed when it goes out of scope. A `ComboTracker` held as a class-level var (1.0 s combo window) lives and dies with its owner the same way.

```gdscript
class_name GameUtils extends RefCounted

const SCREEN_MARGIN: float = 50.0

static func get_screen_bounds(context_node: Node) -> Vector2:
    var world_size = context_node.get_viewport().get_visible_rect().size
    var camera = context_node.get_viewport().get_camera_2d()
    if camera:
        world_size = world_size / camera.zoom
    var x_limit = (world_size.x / 2) + SCREEN_MARGIN
    var y_limit = (world_size.y / 2) + SCREEN_MARGIN
    return Vector2(x_limit, y_limit)
```

What it demonstrates: stateless screen-wrap helper shared by player and enemies, no node or Autoload. (Condensed: the book also declares an `enum Size` and a `viewport_rect` temporary.)

## Reference Tables

Table 4.1, comparing object types:

| Class type | Use case                                         | Memory management        | Inspector support | Serializable |
| ---------- | ------------------------------------------------ | ------------------------ | ----------------- | ------------ |
| Object     | Extreme performance, temporary data              | Manual, `free()`         | No                | No           |
| RefCounted | Math calculators, logic managers, state machines | Automatic                | No                | No           |
| Resource   | Items, stats, configurable data, save files      | Automatic                | Yes               | Yes          |
| Node       | Rendering, physics, scene hierarchy              | Automatic `queue_free()` | Yes               | Partial      |

## Worked Example

Void Defenders enemy family:

1. `BaseEnemy` scene: Area2D root, Sprite2D, CollisionShape2D, group "Destructible".
2. Script: `class_name BaseEnemy extends Area2D` with `speed = 200.0`, `health = 50`, downward movement in `_physics_process`, `die()` calling `queue_free()`.
3. Right-click `base_enemy.tscn`, New Inherited Scene, name it `KamikazeEnemy`; set Health 20, Speed 400.0, new sprite; replace the script with one that `extends BaseEnemy`.
4. Add `rotation_speed = 5.0` and override movement:

```gdscript
func _physics_process(delta: float) -> void:
    var player = get_tree().get_first_node_in_group("Player")
    if player:
        var direction = (player.global_position - global_position).normalized()
        var target_rotation = direction.angle() + PI / 2.0  # sprite nose points up
        rotation = lerp_angle(rotation, target_rotation, rotation_speed * delta)
    var velocity = Vector2.UP.rotated(rotation) * speed
    global_position += velocity * delta

func _on_body_entered(body: Node2D) -> void:
    if body.is_in_group("Player"):
        if body.has_method("take_damage"):
            body.take_damage(50)
        die()
```

(The book writes the two movement lines in both the `if` and `else` branches.) `lerp_angle` is used instead of `look_at()` so the turn is smooth and dodgeable.

5. Build `MainLevel` (Node2D) with a Parallax2D background (Autoscroll 100.0 px/s) and instance the player and enemies.

Note: the book says every `BaseEnemy` is guaranteed to have `take_damage()`, but the listed `BaseEnemy.gd` only defines `die()`.

## Key Takeaways

1. Nodes for simulation and presentation, Resources for data and configuration, RefCounted/Object for logic and utilities.
2. Never store inventory or stats as child nodes.
3. Put shared data in Resources and let UI react to `changed`.
4. Default to RefCounted over Object unless you are willing to call `free()`.
5. Inject behavior as Resources so new content needs no new code in the host node.
6. Saving becomes `ResourceSaver.save()` on the data Resource, and the logic is unit-testable without UI.

## Connects To

- Ch 3: Event Bus and groups used by enemies.
- Ch 5: Autoloads vs static functions and Resources; dynamic enemy spawning.
- Ch 6: Observable Resources extend the signal-on-change idea.
- Ch 7: State and Strategy Patterns.
