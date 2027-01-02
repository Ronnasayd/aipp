# Chapter 12: Structuring Gameplay Logic

## Core Idea

Apply **Separation of Concerns** at macro level: game rules live independently of the Scene Tree, visuals stay dumb, state lives in pure data objects held by Contexts. This removes God classes.

## Frameworks Introduced

- **Three-layer architecture**:
  - **Presentation Layer**: rendering, animation, audio; entirely dumb, a two-way translator between player and math.
  - **Domain Layer**: rules, state machines, mechanics; blind to the Scene Tree; works on raw data.
  - **Persistence Layer**: saves and loads state between sessions.
  - When to use: commercial titles, data-heavy RPGs, multi-developer long-lived codebases.
- **Context-based hierarchical architecture**: a Context is a major game state with secure boundaries. `RootContext` (global systems) over `MainMenuContext` and `GameplayContext` (level, wave controllers, UI, the match's Pure Data Object).
- **Pure Data Objects**: `RefCounted` or `Resource` structs with variables and no functional code.
- **Dependency Injection** (macro-level): the Context creates the data and passes it to those who need it.
- **Save pipeline** (5 stages): Gameplay, LevelState, GameplayContext (catches the signal), Persistence Manager, JSON file.
- **God class refactor**: (1) enforce static typing, (2) extract state, (3) create Domain controller, (4) create passive renderer, (5) bind with Dependency Injection in the Context.

## Key Concepts

- **Concern**: a single job, such as physics, audio, UI or saving.
- **God class**: one script managing every aspect of the game.
- **Blast radius**: a change in one place breaking unrelated systems.
- **Call Down, Signal Up** (Ch 6): parents call children; children emit signals and never know their parent.
- **Glue**: the Context wires Domain output to Presentation input; those two never know each other.
- **Persistence Manager**: global Autoload service for read/write only; gameplay state is not global.
- **Enum storage**: save an enum as an int; restore via its `.values()` array.

## Mental Models

- Think of the architecture as a waterfall: pure data on top, rules in the middle, graphics at the bottom.
- Think of Presentation as skin and Domain as brain.
- Use quick `@onready` coupling for jam games, small puzzle games and prototypes; full layering there is overkill.
- Use a global Autoload for utilities (file I/O), not for match state.

## Anti-patterns

- **God class** checklist (multiple hits means refactor): many hundreds or thousands of lines; handles several domains (damage, health bar, high-score file); a dozen unrelated `@onready` refs; universal signal hub or global state holder.
- **Domain math in the HUD**: breaks headless use and rule changes.
- **State in UI nodes** (health in `ProgressBar.value`, score in a `Label`): deleting the node crashes mechanics.
- **Reading game rules from visuals** (sprite position, node Timer cooldowns).
- **Global Events Autoload for level logic**: another level or a test scene can change the score.
- **Global data Singleton** (`GlobalVars`): any script can corrupt it.
- **Saving node paths**: break when the project is reorganized.
- **Untyped code during a refactor**: wrong data crosses layers and fails only at runtime.

## Code Examples

```gdscript
# score_manager.gd (Domain)
extends Node
var current_score: int = 0
signal score_changed(new_score: int)
func add_points(base_points: int, combo_multiplier: float) -> void:
    current_score += (base_points * combo_multiplier)
    score_changed.emit(current_score)

# hud.gd (Presentation)
extends CanvasLayer
@onready var score_label = $ScoreLabel
func update_score_display(new_score: int) -> void:
    score_label.text = "Score: " + str(new_score)

# gameplay_context.gd (Glue)
extends Node
@export var score_manager: Node
@export var hud: CanvasLayer
func _ready() -> void:
    score_manager.score_changed.connect(hud.update_score_display)
```

What it demonstrates: Domain, Presentation and wiring in three scripts.
Note: `int += int * float` truncates the fraction.

```gdscript
extends Node
# PersistenceManager.gd (Autoload)
signal pre_save_path_changed
const BASE_SAVE_DIR: String = "user://game_saves/"
const MASTER_FILE_NAME: String = "void_defenders_save.json"

func _ready() -> void:
    if not DirAccess.dir_exists_absolute(BASE_SAVE_DIR):
        DirAccess.make_dir_recursive_absolute(BASE_SAVE_DIR)

func write_save_data(save_dict: Dictionary) -> void:
    var file = FileAccess.open(BASE_SAVE_DIR + MASTER_FILE_NAME, FileAccess.WRITE)
    if file:
        file.store_string(JSON.stringify(save_dict))
        file.close()
```

What it demonstrates: a save service that only ensures the folder and writes what it is handed. The Context connects to `pre_save_path_changed`, builds `{"score", "wave", "health"}` from `LevelState`, and calls `write_save_data` before the level unloads.
Note: the chapter never shows the signal being emitted or `read_save_data()` being defined.

## Reference Tables

| Feature           | God class                           | Layered                                       |
| ----------------- | ----------------------------------- | --------------------------------------------- |
| Responsibilities  | math, UI and audio in one script    | Presentation nodes vs pure Domain controllers |
| Data storage      | variables trapped in logic scripts  | serializable Pure Data Objects                |
| Data flow         | hidden global Autoload dependencies | Context injects explicitly                    |
| Testability       | needs full tree, UI, graphics       | headless with fake data                       |
| File organization | by type (`/Scripts`)                | by feature (`/Features/LevelManagement/`)     |

## Worked Example

Before: `LevelManager.gd` holds `@onready` HUD and audio refs, `current_score`, `current_wave`, `player_health`, `is_game_over`, listens to `Events`, raises the wave when `current_score > current_wave * 1000`, plays audio and toggles UI. Deleting `$ExplosionPlayer` makes `explosion_audio.play()` fail, so `update_ui()` never runs.

After:

```gdscript
class_name LevelState extends RefCounted
var current_score: int = 0
var current_wave: int = 1
var player_health: int = 100
var is_game_over: bool = false

class_name LevelController extends Node
signal score_changed(new_score: int)
signal game_over
var state: LevelState
func _init(initial_state: LevelState) -> void:
    state = initial_state
func enemy_destroyed(point_value: int) -> void:
    if state.is_game_over:
        return
    state.current_score += point_value
    score_changed.emit(state.current_score)
func player_took_damage(amount: int) -> void:
    state.player_health -= amount
    if state.player_health <= 0:
        state.is_game_over = true
        game_over.emit()

class_name HUDManager extends CanvasLayer
@onready var score_label: Label = $MarginContainer/ScoreLabel
@onready var game_over_screen: Control = $GameOverScreen
func update_score_display(new_score: int) -> void:
    score_label.text = "SCORE: %d" % new_score
func show_game_over() -> void:
    game_over_screen.visible = true

class_name GameplayContext extends Node
@onready var hud_manager: HUDManager = $HUDManager
var level_controller: LevelController
var level_state: LevelState
func _ready() -> void:
    var saved_data: Dictionary = PersistenceManager.read_save_data()
    level_state = LevelState.new()
    if not saved_data.is_empty():
        level_state.current_score = saved_data.get("score", 0)
        level_state.current_wave = saved_data.get("wave", 1)
        level_state.player_health = saved_data.get("health", 100)
    level_controller = LevelController.new(level_state)
    add_child(level_controller)
    level_controller.score_changed.connect(hud_manager.update_score_display)
    level_controller.game_over.connect(hud_manager.show_game_over)
```

Testable by passing `LevelController` a fake `LevelState`, no HUD needed.
Note: the refactor drops the wave-advance rule, wave label and explosion audio; the HUD also gets no initial refresh after loading a save.

## Key Takeaways

1. One script, one concern.
2. Rules must not depend on visual nodes.
3. Keep state in `RefCounted`/`Resource` data objects.
4. Contexts own state; no global gameplay variables.
5. Inject dependencies and wire signals in the Context.
6. Type everything before splitting a monolith.
7. Scale the architecture to the project.

## Connects To

- Ch 6: Call Down, Signal Up.
- Ch 10: Command and Service patterns; isolated testing.
- Ch 11: JSON files and `user://`.
