# Chapter 10: Applying Command and Service Patterns

## Core Idea

Separate _what happens_ from _who triggers it_: wrap each action in a `RefCounted` Command object, and route cross-cutting concerns (audio, saving, analytics) through stateless Services. Both make remapping, AI control, undo/redo and isolated testing straightforward.

## Frameworks Introduced

- **Command Pattern** (behavioral): encapsulate a request/action as a standalone object.
  - When to use: remappable input, AI driving the same actor as the player, action queues, replays/macros, undo/redo.
  - How: 4 roles. **Client** (generates the request), **Invoker** (routes it; never touches the ship), **Command** (encapsulated data object), **Receiver** (executes). Define `Command extends RefCounted` with `execute(actor)`; Invoker only _returns_ commands; a controller applies them to an actor.
- **Command Queue** (`CommandUnit`): sequential executor living on the receiver.
  - When to use: actions that must finish in order (turn-based, strategy, puzzle).
  - How: `command_q`, `history_q`, `awaiting_execution` lock, `MAX_HISTORY` cap; 5 steps: guard clause, grab and `await` execute, move to history, cap history, recurse.
- **Undo/Redo**: each command knows how to reverse itself.
  - How: cache starting state inside `execute()`; undo = pop from `history_q`, `await command.undo(actor)`, push to `redo_q`. Clear `redo_q` when a brand-new command is issued (design choice, industry standard).
- **Service Pattern** (often implemented as a **Service Locator**): decouple the service provider from its clients.
  - When to use: cross-cutting concerns used by nearly every object.
  - How: Autoload that does a job and keeps no game data; clients look it up with `get_node_or_null("/root/Name")` and `has_method()`.

## Key Concepts

- **Command**: lightweight data object holding one action; not a Scene Tree node.
- **Receiver (actor)**: passed into `execute()`, so one command works on any entity.
- **Command stream**: producer (input or AI) feeds commands, consumer (character or dispatcher) executes them; the consumer is blind to the source.
- **Coroutine**: using `await` inside a derived `execute()` makes it asynchronous, so the queue can wait for it.
- **Parallel execution**: real-time games run move and shoot commands on the same frame without a blocking queue.
- **Cross-cutting concern**: something almost every object needs (sound, save, logging).
- **Stateless service**: receives data as arguments, does the task, forgets it.
- **Audio pool**: fixed set of `AudioStreamPlayer` nodes (10) owned by the Autoload, so sounds survive the caller's `queue_free()`.
- **Mock actor / mock service**: stand-in (`MockShip`, `MockAudioService`) for testing without the real scene or audio engine.

## Mental Models

- Think of a class with a single `execute()` returning nothing as a probable Command.
- Use an awaiting queue when order matters (turn-based, puzzle); execute immediately in parallel when actions must overlap (action games).
- Use AI as just another Invoker: swap AI modules to change behavior, or give the player an AI controller for automated testing and demo reels.
- Use a Service when a per-entity node would bloat the tree or die with its owner.

## Anti-patterns

- **Direct input-to-method calls** (`if Input... : jump()`): fine for prototypes, blocks remapping, AI and confusion effects.
- **Commands that find the player or assume global functions**: useless for NPCs. Pass the receiver in.
- **Commands as Nodes**: a Node per button press is memory bloat.
- **Dangling references**: delayed commands may target freed actors; check `is_instance_valid()` before executing.
- **Uncapped history**: unbounded RAM growth; cap and `pop_back()`.
- **Blocking the queue**: a command whose `await` never resolves freezes the actor; guarantee an exit condition.
- **Stateful spaghetti global**: an Autoload holding health, score and inventory lets any script mutate them.
- **Per-entity `AudioStreamPlayer`**: wasteful, and the sound cuts off on `queue_free()`.
- **Hardcoded `Audio.play_sound()`**: script fails to compile in a project without that Autoload.

## Code Examples

```gdscript
class_name Command extends RefCounted
func execute(actor: Node) -> void:
    pass

class_name ShootCommand extends Command
func execute(actor: Node) -> void:
    if actor.has_method("fire_blaster"):
        actor.fire_blaster()

class_name PlayerInputHandler extends Node
func get_command() -> Command:
    if Input.is_action_pressed("fire_weapon"):
        return ShootCommand.new()
    elif Input.is_action_pressed("deploy_shield"):
        return ShieldCommand.new()
    return null
```

What it demonstrates: Invoker listens to InputMap logical actions and creates, never executes. Each `class_name` block is a separate file.

```gdscript
class_name CommandUnit extends Node2D
var command_q: Array[Command] = []
var history_q: Array[Command] = []
var awaiting_execution: bool = false
const MAX_HISTORY: int = 50

func add_command(c: Command) -> void:
    command_q.append(c)
    execute_next_command()

func execute_next_command() -> void:
    if awaiting_execution or command_q.is_empty():
        return
    awaiting_execution = true
    var c: Command = command_q.front()
    if is_instance_valid(self):
        await c.execute(self)
    command_q.pop_front()
    history_q.push_front(c)
    if history_q.size() > MAX_HISTORY:
        history_q.pop_back()
    awaiting_execution = false
    execute_next_command()
```

What it demonstrates: a locked, recursive, capped queue.

```gdscript
# audio_service.gd (Autoload named 'Audio')
extends Node
var _audio_pool: Array[AudioStreamPlayer] = []
const POOL_SIZE: int = 10

func _ready() -> void:
    for i in range(POOL_SIZE):
        var player: AudioStreamPlayer = AudioStreamPlayer.new()
        add_child(player)
        _audio_pool.append(player)

func play_sound(stream: AudioStream) -> void:
    for player: AudioStreamPlayer in _audio_pool:
        if not player.playing:
            player.stream = stream
            player.play()
            return
    push_warning("Audio pool is full! Sound dropped.")

# In the enemy
func die() -> void:
    var audio_service: Node = get_node_or_null("/root/Audio")
    if audio_service and audio_service.has_method("play_sound"):
        audio_service.play_sound(explosion_sfx)
    queue_free()
```

What it demonstrates: pooled stateless service plus portable, soft-dependency lookup.

The GOOD save service contrast: `save_game_state(health, score, inv)` builds a Dictionary, writes `JSON.stringify` to `user://save.dat` via `FileAccess`, and stores nothing on the node.

## Worked Example

`MoveCommand` with undo:

```gdscript
class_name MoveCommand extends Command
var initial_position: Vector2
var target_position: Vector2

func _init(target: Vector2) -> void:
    command_name = "Move"
    target_position = target

func execute(actor: Node) -> void:
    initial_position = actor.global_position
    var tween: Tween = actor.create_tween()
    tween.tween_property(actor, "position", target_position, 0.5)
    await tween.finished

func undo(actor: Node) -> void:
    var tween: Tween = actor.create_tween()
    tween.tween_property(actor, "position", initial_position, 0.5)
    await tween.finished
```

The command is not a Node, so it asks the actor to create the Tween. `command_name` is declared on the base class.
Note: it caches `global_position` but tweens `position`; these differ under a transformed parent.

Testing: (1) create a `MockShip` at (0,0); (2) configure speed 100, target (500,0); (3) execute; (4) assert duration is 5.0. A second test calls `undo_last_command()` on an empty `CommandUnit` and asserts `awaiting_execution` stays false. Swap `Audio` for `MockAudioService` to run silent combat tests; failures then isolate to audio.
Note: the book's test uses `MoveCommand.new()` with no argument, `unit`, `speed`, `execute()` with no actor and `get_duration()`, none of which match the `MoveCommand` above; `undo_last_command()` is never defined in the chapter.

## Key Takeaways

1. Commands are `RefCounted` data packets; receivers are passed in.
2. The Invoker creates commands; a controller decides when and on whom to execute.
3. Queue with a lock and a history cap (50 in the example); validate instances.
4. Undo needs state cached at execute time; new commands clear the redo stack.
5. Don't force real-time actions through a blocking queue.
6. Services stay stateless; look them up softly for portability.
7. Decoupling lets you test with mocks, including failure cases.

## Connects To

- Ch 5: Autoloads and Singletons, the base for Services.
- Ch 11: pairs Commands and Services with Resources for data-driven content.
