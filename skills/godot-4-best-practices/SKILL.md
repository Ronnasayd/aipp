---
name: godot-4-best-practices
description: 'Knowledge base from "Godot 4 Best Practices" by Robert Henning. Use when applying Henning''s architecture practices in Godot 4 (SOLID, scenes vs scripts, signals and autoloads, state/strategy/component/factory/command patterns, data-driven design), reviewing GDScript structure, or studying the book.'
---

<!-- argument-hint: [topic, framework name, or chapter number] -->

# Godot 4 Best Practices

**Author**: Robert Henning (Packt, 2026) | **Pages**: 342 | **Chapters**: 12 | **Generated**: 2027-01-02

## How to Use This Skill

- No argument: apply the core frameworks below.
- Topic (`state machine`, `autoload`): find it in the Topic Index, read that chapter.
- `ch05`: load that chapter.
  Read the chapter file before answering anything not covered here. Also: [cheatsheet](cheatsheet.md) for decisions, [patterns](patterns.md), [glossary](glossary.md).

## Core Frameworks

**Structure (Ch 2, 3)**

- Scenes declare structure and visuals; scripts hold behavior. No visual or tree presence → `RefCounted`/`Resource`.
- Keep scenes shallow; each runs on its own. Instance what repeats.
- Inherited Scenes for looks, `extends` for logic (Is-A), components for capability (Has-A).

**Communication (Ch 3, 6)**

- Call Down, Signal Up, Event Out. Siblings never reference each other.
- Event Bus carries actions and holds only signals; Observable Resources carry state. One-Hop Rule: no event cascades; never rely on listener order.

**Data and memory (Ch 4, 11)**

- The Scene Tree is not a database: inventory and stats are Resources, never child nodes.
- Static data shared in Resources, mutable state per instance (`duplicate()` / Local to Scene).
- No hardcoded numbers in game-specific logic; validate every external file (Zero-Trust).

**SOLID in Godot (Ch 1)**

- SRP: process loops delegate. OCP: subclass or Resource, no type/name checks. LSP: overrides keep signatures. ISP: narrow bases and signals. DIP: `@export` or signals, not tree paths.

**Globals (Ch 5, 10)**

- Autoloads manage systems, not data. Services are stateless and looked up softly or injected.

**Behavior patterns (Ch 7-10)**

- State = what it is doing; Strategy = how it does it; Boolean for binary toggles.
- Compose when features cross class branches; parents wire, components know little.
- Factory for many objects; Builder for one complex object.
- Command for remapping, AI, queues, undo.

**Layering (Ch 12)**

- Presentation (dumb) / Domain (tree-blind) / Persistence; a Context owns state and injects it.

**Judgment (Ch 1, 2, 8, 12)**

- Prototype first, architect second; apply a pattern only where it pays. Jams and prototypes do not need full architecture.

## Caveats

- Folders: Ch 1 argues feature-based; Ch 3 presents type-based and accepts either if the team is consistent.
- Some listings have defects; chapter files flag them with "Note:" (e.g. Ch 7 state machine update, Ch 8 repeated `died`, Ch 9 missing `call_deferred`).

## Chapter Index

| #                                                   | Title                      | Key Frameworks                           |
| --------------------------------------------------- | -------------------------- | ---------------------------------------- |
| [ch01](chapters/ch01-solid-principles.md)           | SOLID Principles           | SRP, OCP, LSP, ISP, DIP                  |
| [ch02](chapters/ch02-scenes-vs-scripts.md)          | Scenes vs Scripts          | loading strategy, Is-A/Has-A             |
| [ch03](chapters/ch03-organizing-scenes.md)          | Organizing Scenes          | shallow scenes, Call Down Signal Up      |
| [ch04](chapters/ch04-when-not-to-use-nodes.md)      | When Not to Use Nodes      | Object/RefCounted/Resource, MVC          |
| [ch05](chapters/ch05-autoloads-and-singletons.md)   | Autoloads and Singletons   | Service Locator, Setter Injection        |
| [ch06](chapters/ch06-event-driven-patterns.md)      | Event-Driven Patterns      | Event Bus, One-Hop, Observable Resources |
| [ch07](chapters/ch07-state-strategy-patterns.md)    | State and Strategy         | FSM, Resource strategies                 |
| [ch08](chapters/ch08-component-based-systems.md)    | Component-Based Systems    | components, Event Relay                  |
| [ch09](chapters/ch09-factory-builder-patterns.md)   | Factory and Builder        | Spawner, Builder, config object          |
| [ch10](chapters/ch10-command-service-patterns.md)   | Command and Service        | Command queue, undo, services            |
| [ch11](chapters/ch11-data-driven-design.md)         | Data-Driven Design         | Prototype, Zero-Trust, mods              |
| [ch12](chapters/ch12-structuring-gameplay-logic.md) | Structuring Gameplay Logic | three layers, Context, DI                |

## Topic Index

- **Autoload** → ch05, ch10
- **Builder** → ch09
- **Command / undo** → ch10
- **Components** → ch02, ch08
- **Data-driven / mods / JSON** → ch11
- **Dependency injection** → ch01, ch05, ch12
- **Event Bus** → ch01, ch03, ch06
- **Factory / spawning** → ch09
- **Folders and naming** → ch01, ch03
- **God class refactor** → ch05, ch12
- **Groups** → ch03, ch05
- **Inheritance vs composition** → ch02, ch08
- **Loading / preload** → ch02
- **MVC / inventory** → ch04
- **Resources** → ch02, ch04, ch06, ch11
- **Save system** → ch12
- **Services** → ch05, ch10
- **Signals** → ch03, ch06
- **SOLID** → ch01
- **State machine** → ch07
- **Strategy** → ch04, ch07

## Scope & Limits

Covers the book only. 78 source images were not read. Text extracted with `pdftotext`; code was repaired from page breaks, so verify snippets in Godot before relying on them.
