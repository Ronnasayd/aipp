# Chapter 9: Using Factory and Builder Patterns

## Core Idea

Move creation out of the scripts that need objects. A Factory delivers ready-to-use objects in one call; a Builder assembles one complex object through chained steps.

## Frameworks Introduced

- **Factory Pattern** (a "Spawner" in Godot, interchangeable terms): a `Node2D` component that instantiates a `PackedScene`, picks the container, positions and announces it.
  When: several scripts spawn the same type, setup is multi-step, or product varies by data.
  How: export `product_scene`, `parent_container`; `spawn()` validates, instantiates, parents, positions, emits `product_created`, returns.
- **Builder Pattern**: separates construction from final representation via method chaining.
  When: many optional parts or nested children (tooltips, shop menus, editor plugins).
  How: hold product in a `RefCounted`; each `add_*` ends in `return self`; `build()` returns it.
- **Configuration Object** (Parameter Object Pattern): pass a class or Resource of defaults into `spawn()`.
  When: many optional parameters, Builder is overkill.
- **Procedural generation with Factories**: a component listens to `product_created` and modifies the product.

## Key Concepts

- **Scattered instantiation**: duplicated instantiate/position/add_child code; violates DRY.
- **Product**: the `PackedScene` built.
- **Method chaining**: each call returns the builder.
- **Line continuation** (`\`): statement continues on the next line.
- **`@tool`**: runs in the editor, previewing without Play.
- **Constructor telescoping**: growing argument list (`spawn(10.0, Color.RED, 2.0, 50)`).
- **`call_deferred("add_child", product)`**: insertion waits for the physics step to finish.

## Mental Models

- Factory is a vending machine; Builder is a sandwich shop.
- 100 of something now: Factory. 1 thing needing 10 setup steps: Builder.
- A Builder is a specialized Factory; they combine.
- Spawn directly first; refactor at the second or third copy.
- Factory creates; manager does gameplay. Swap `product_scene` to change hazards, or a placeholder to test wave logic.

## Anti-patterns

- **`instantiate()`/`add_child()` copied everywhere**: a container change touches twenty scripts.
- **BossFactory for a unique boss**: clutter.
- **Builder for one or two properties**: use Factory or direct instantiation.
- **Direct spawn in a physics callback**: may error; defer.
- **Ten arguments into `_init()`**: unreadable.
- **Micro-fragmentation**: one laser traced through five scripts and three Factories.

## Code Examples

```gdscript
# spawner.gd
class_name Spawner extends Node2D

@export var product_scene: PackedScene
@export var parent_container: Node
signal product_created(product: Node)

func spawn() -> Node:
    if not product_scene:
        push_error("No product_scene assigned!")
        return null
    var product = product_scene.instantiate()
    var container: Node
    if parent_container:
        container = parent_container
    else:
        container = get_tree().current_scene
    container.add_child(product)
    if product is Node2D:
        product.global_position = global_position
        product.global_rotation = global_rotation
    product_created.emit(product)
    return product
```

What it demonstrates: one choke point; callers just `$LaserSpawner.spawn()`.
Note: the text says this Spawner uses `call_deferred`, but the listing calls `add_child` directly. Defer if spawning from physics callbacks.

```gdscript
# menu_builder.gd
class_name MenuBuilder extends RefCounted

var _menu_root: VBoxContainer

func _init():
    _menu_root = VBoxContainer.new()
    _menu_root.alignment = BoxContainer.ALIGNMENT_CENTER

func add_title(text: String) -> MenuBuilder:
    var label = Label.new()
    label.text = text
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _menu_root.add_child(label)
    return self

func add_button(text: String, callable: Callable) -> MenuBuilder:
    var btn = Button.new()
    btn.text = text
    btn.pressed.connect(callable)
    _menu_root.add_child(btn)
    return self

func build() -> Control:
    return _menu_root
```

```gdscript
# autoshop_terminal.gd
@tool
extends Control

@export var generate_preview: bool = false:
    set(value):
        _build_shop_ui()

func _build_shop_ui() -> void:
    for child in get_children():
        child.queue_free()
    var upgrade_menu = MenuBuilder.new() \
        .add_title("Ship Upgrades") \
        .add_button("Upgrade Shields ($500)", _on_shield_upgrade) \
        .add_button("Upgrade Lasers ($800)", _on_laser_upgrade) \
        .build()
    add_child(upgrade_menu)
```

What it demonstrates: chained construction with live editor preview.

```gdscript
# ProjectileConfig.gd
class_name ProjectileConfig extends RefCounted
var speed: float = 500.0
var color: Color = Color.WHITE
var scale: float = 1.0
var damage: int = 10

# Weapon.gd
func fire_heavy_shot() -> void:
    var config = ProjectileConfig.new()
    config.color = Color.RED
    config.damage = 50
    ProjectileFactory.spawn(config)
```

What it demonstrates: override only what you need; one `spawn()`.

## Reference Tables

| Decision factor        | Direct spawning            | Factory Pattern                                |
| ---------------------- | -------------------------- | ---------------------------------------------- |
| Complexity of creation | One or two lines           | Multi-step init, data injection, randomization |
| Scale of use           | One script                 | Many scripts                                   |
| Object variety         | Same scene always          | Varies by data, chance, arrays                 |
| Hierarchy management   | Child of creator           | Separate container                             |
| Coupling               | Must know how object works | Needs only the product                         |

| Decision factor | Factory                              | Builder                         |
| --------------- | ------------------------------------ | ------------------------------- |
| Primary goal    | Fully formed objects, quickly        | Stepwise assembly of one object |
| Construction    | One `spawn()`/`create()`             | Chain then `build()`            |
| Complexity      | Mostly identical                     | Optional parts, nested children |
| Hides           | Allocation, hierarchy, instantiation | Injection, linking, layout      |
| Use cases       | Enemies, particles                   | Procedural levels               |
| Common mistake  | Factory for unique object            | Builder for simple object       |

## Worked Example

**Asteroid ring.** A looping `Timer` calls `Spawner.spawn()`; a plain `Node` reacts:

```gdscript
# radial_randomizer.gd
extends Node
@export var spawner: Spawner
@export var min_radius: float = 100.0
@export var max_radius: float = 300.0

func _ready() -> void:
    spawner.product_created.connect(_on_product_created)

func _on_product_created(product: Node) -> void:
    if product is Node2D:
        var random_angle = randf() * TAU
        var random_distance = randf_range(min_radius, max_radius)
        var offset = Vector2(cos(random_angle), sin(random_angle)) * random_distance
        product.global_position += offset
```

Related: `AsteroidManager` calls `asteroid_factory.spawn()`, returns if null, then sets `velocity = Vector2.DOWN * randf_range(base_speed * 0.8, base_speed * 1.5)` and `angular_velocity = randf_range(-3.0, 3.0)`.

## Key Takeaways

1. Centralized creation: one source of truth, one place to debug.
2. Let duplication trigger a Factory.
3. `product_created` extends creation without editing the Spawner.
4. `return self` plus `build()` is the Builder recipe.
5. Try a Configuration Object before a Builder.
6. Do not fragment into a maze of tiny files.

## Connects To

- Ch 7: Custom Resources. Ch 8: composition, `EnemySpawner` relay.
- Ch 10: Command and Service patterns.
