# Mansion of Lost Memory

**A first-person psychological horror game about a house, the memories it keeps, and the things that hunt within it.**

Explore the Voss estate, search its rooms for clues, solve puzzles, and try to escape. Every floor brings you closer to the truth—and deeper into danger.

![Eight directional views of the Scissors Creature](mansion_v7_package/assets/sprites/scissors_preview_strip.png)

## Features

- First-person, ray-cast 3D presentation built with Pygame
- Four areas to explore: the ground floor, second floor, attic, and garden
- Story chapters told through notes, environmental details, and in-game events
- Code puzzles that unlock the route through the mansion
- Multiple hostile entities, each with distinct detection and movement behaviors
- Health, sanity, stamina, noise, and flashlight systems
- Inventory, journal, objectives, consumable items, and interactable objects
- Automatically generated textures, furniture, and sound effects
- Eight-direction Scissors Creature sprites, with a procedural fallback
- Fog-of-war minimap, full map, and an optional hard mode without the minimap
- Save and load support

## Getting started

### Requirements

- Python 3.9 or later
- Pygame

### Install and run

From the repository root, install Pygame and start the game:

```bash
python -m pip install pygame
python mansion_v7_package/mansion_of_lost_memory_v7.py
```

On some systems, use `python3` instead of `python`.

The Scissors Creature's eight directional images are in `mansion_v7_package/assets/sprites/`. Keep that folder alongside the game script. If those images cannot be loaded, the game uses its procedural sprite fallback.

## Controls

| Input | Action |
| --- | --- |
| `W` / `S` | Move forward / backward |
| `A` / `D` | Strafe left / right |
| Mouse | Look around |
| `Left` / `Right Arrow` | Turn |
| `Up` / `Down Arrow` | Move forward / backward |
| `Q` / `Z` | Look up / down |
| `Shift` | Sprint |
| `Ctrl` | Crouch |
| `F` | Toggle flashlight |
| `E` | Interact, inspect, or collect |
| `Tab` | Inventory |
| `J` | Journal |
| `O` | Objectives |
| `M` | Full map |
| `H` | Toggle hard mode (hides the minimap) |
| `F5` | Save while playing |
| `F9` | Load a save |
| `Esc` | Pause or close the current screen |

Press `Enter` at the title screen to begin, or `L` to load a save.

## Saving

Press `F5` while playing to save, then `F9` to load. Saves are stored as `mansion_save.json` in the game's current working directory.

## Project layout

```text
mansion_v7_package/
├── mansion_of_lost_memory_v7.py
└── assets/
    └── sprites/
        ├── scissors_0.png ... scissors_7.png
        └── scissors_preview_strip.png
```

## License

No license is currently included. Please contact the repository owner before redistributing or reusing this project.
