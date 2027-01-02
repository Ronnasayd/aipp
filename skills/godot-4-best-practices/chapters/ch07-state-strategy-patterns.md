# Chapter 7: Implementing State and Strategy Patterns

## Core Idea

Behavioral patterns replace tangled conditionals and Boolean flags with modular, swappable objects: State governs _what_ an object is doing (Nodes), Strategy governs _how_ it does a task (Custom Resources). The main script becomes a manager that delegates.

## Frameworks Introduced

- **State Pattern**: object-oriented Finite State Machine (FSM): a strictly limited set of states, exactly one active, moving through defined transitions.
  When: distinct, mutually exclusive phases with frequent rule-based transitions (Patrol, Chase, Attack).
  How: (1) `State` base class with `enter`, `exit`, `update`, `physics_update`, `transition_requested`; (2) `StateMachine` parent indexing `State` children and delegating the loops; (3) one child node per state; (4) assign `initial_state`.
- **Strategy Pattern**: a family of algorithms, each encapsulated, interchangeable at runtime; in Godot 4 via Custom Resources.
  When: same task, swappable algorithm. Strategies rarely manage transitions; a parent calls them.
  How: (1) abstract `Resource` base with shared data and a virtual method; (2) one subclass per variant; (3) save as `.tres`; (4) export slots and delegate.
- **Refactoring quick check** (Table 7.1): State, Strategy, refactor, or plain Booleans.

## Key Concepts

- **Prototype wall**: fast start, then a monolithic script (e.g. 1,500 lines) turns each fix into days.
- **Design pattern**: proven, standardized solution to an architectural problem, not a specific piece of code.
- **Behavioral patterns**: communication and responsibility between objects (creational = how made; structural = how organized).
- **Virtual base class**: empty functions forming a strict contract, so the manager can call any state safely.
- **Ghost transition**: a deactivated state emitting a late transition; blocked by `if state != current_state: return`.
- **`state_id`**: exported ID decoupling transition requests from node names.
- **Strategy Resource**: data (`fire_rate`, `energy_cost`) plus algorithm (`fire()`), outside the Scene Tree.
- **Resource isolation problem**: Resources lack `add_child()`/`get_tree()`; the Node must pass a container.
- **Relative Movement Problem**: a projectile parented to the shooter slides with it.

## Mental Models

- Use State for "what is it doing now?", Strategy for "how does it do this?".
- The host script is a manager: it routes, it does not compute.
- Emit a signal instead of `get_parent().change_state()`; the state need not know the manager.
- Nodes for an FSM are structure, not logic: visual organization, native loops, Remote Scene Tree debugging.

## Anti-patterns

- **Giant if/elif in `_physics_process`**: each feature bloats one fragile function.
- **Boolean trap / Boolean soup**: every flag doubles conditional complexity.
- **enum + match movement**: a bad hand-written state machine.
- **Shotgun surgery**: one change, edits everywhere; encapsulate in a Strategy Resource.
- **`add_child(laser)` on the shooter**: lasers move with the ship.
- **State machine for an open/closed door**: over-engineering.
- **StateMachine on 5,000 debris particles**: drains performance.
- **File fragmentation**: dozens of tiny files without folder discipline slow you down.

## Code Examples

```gdscript
# state.gd
class_name State extends Node

@export var state_id: String = ""
signal transition_requested(state: State, new_state_name: String)

func enter() -> void:
    pass
func exit() -> void:
    pass
func update(_delta: float) -> void:
    pass
func physics_update(_delta: float) -> void:
    pass
```

```gdscript
# state_machine.gd
class_name StateMachine extends Node

@export var initial_state: State
var current_state: State
var states: Dictionary[String, State] = {}

func _ready() -> void:
    for child in get_children():
        if not child is State:
            continue
        var key: String = child.name
        if child.state_id != "":
            key = child.state_id
        states[key.to_lower()] = child
        child.transition_requested.connect(on_state_transition_requested)
    if initial_state:
        initial_state.enter()
        current_state = initial_state

func _process(delta: float) -> void:
    if not current_state:
        return
    current_state.update(delta)

func _physics_process(delta: float) -> void:
    if not current_state:
        return current_state.physics_update(delta)

func on_state_transition_requested(state: State, new_state_id: String) -> void:
    if state != current_state:
        return
    var new_state: State = states.get(new_state_id.to_lower())
    if not new_state:
        push_warning("State does not exist: ", new_state_id)
        return
    current_state.exit()
    new_state.enter()
    current_state = new_state
```

What it demonstrates: child discovery, delegation, guarded exit/enter/assign transition.
Note: `_physics_process` as printed is wrong (calls `physics_update` only when there is no state). Mirror `_process`.

```gdscript
# weapon_strategy.gd
class_name WeaponStrategy extends Resource

@export var fire_rate: float = 0.5
@export var energy_cost: int = 10

func fire(spawn_location: Vector2, direction: Vector2, parent_container: Node) -> void:
    push_error("Abstract method fire() must be overridden!")
```

```gdscript
class_name SpreadShotStrategy extends WeaponStrategy

@export var laser_scene: PackedScene
@export var spread_angle: float = 15.0

func fire(spawn_location: Vector2, direction: Vector2, parent_container: Node) -> void:
    for angle in [-spread_angle, 0, spread_angle]:
        var laser = laser_scene.instantiate()
        laser.global_position = spawn_location
        var rotated_dir = direction.rotated(deg_to_rad(angle))
        laser.rotation = rotated_dir.angle() + PI/2
        if parent_container:
            parent_container.add_child(laser)
        else:
            push_warning("SpreadShotStrategy fired without a valid container!")
```

What it demonstrates: same contract, vector math hidden from the caller. `PI/2` aligns up-facing sprites with Godot's right-facing 0 degrees.

## Reference Tables

| Scenario                      | Common examples                    | Recommended solution |
| ----------------------------- | ---------------------------------- | -------------------- |
| Tracking moods or phases      | Idle, Chase, Attack                | State Pattern        |
| Tracking variations of a tool | Lasers, Missiles, Shields          | Strategy Pattern     |
| Massive conditional blocks    | If/else or match blocks > 50 lines | Refactor             |
| Simple, binary toggles        | Open/Closed door                   | Booleans             |

| Other use case                                  | Pattern  |
| ----------------------------------------------- | -------- |
| Status effects (`active_status.apply_effect()`) | Strategy |
| Multi-phase boss (below 50% health)             | State    |
| Interactables (`target.interact()`)             | Strategy |

## Worked Example

**Elite Cruiser and Blaster.** `CharacterBody2D` with `Sprite2D`, `CollisionShape2D`, `StateMachine` with children `Patrol`, `Chase`, `Attack`; `initial_state` = Patrol.

`Chase` exports `actor`, `speed` 150, `attack_range` 200, `rotation_speed` 3.0. `enter()` takes the first node in group "Player". `physics_update`:

1. No target: emit `transition_requested(self, "Patrol")`, return.
2. Distance <= `attack_range`: emit "Attack", return.
3. `actor.rotation = lerp_angle(actor.rotation, direction.angle() + PI/2, rotation_speed * delta)`.
4. `actor.velocity = Vector2.UP.rotated(actor.rotation) * speed`; `actor.move_and_slide()`.

`Blaster` exports `basic_weapon`, `upgraded_weapon`; holds `current_strategy`. `fire()` checks cooldown and strategy, calls `current_strategy.fire(muzzle.global_position, Vector2.UP.rotated(global_rotation), get_tree().current_scene)`, then `cooldown_timer.start(current_strategy.fire_rate)`. `upgrade_weapon()` swaps the resource with `special_ammo = 5`; at 0 it downgrades. No mode flag. `basic_laser.tres` and `spread_shot.tres` go into the Inspector slots.

## Key Takeaways

1. One active state removes flag combinations.
2. States hold behavior and exit conditions; the manager holds no game logic.
3. Guard clauses (transitions) before movement code.
4. A new weapon needs no Player or Blaster edits (Open-Closed).
5. Pass the projectile container into `fire()`.
6. Smells: Boolean trap, match over 50 lines, one small change breaking other features.
7. Reserve patterns for complex entities; a Boolean suits binary toggles.

## Connects To

- Ch 5: code for logic, Nodes for structure.
- Ch 6: Autoloads and Event Bus.
- Ch 8: splitting what entities _are_ into components.
