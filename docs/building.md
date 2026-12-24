# Building

You need Windows 10 or 11, [Rust](https://rustup.rs) (with the Visual Studio build tools it asks for) and Python 3.13. For the installer, also the [.NET SDK](https://dotnet.microsoft.com/download).

```powershell
.\dev.cmd setup      # .venv with the brain and the test tools
.\dev.cmd run        # build the app and start it with the brain of this folder
.\dev.cmd test       # all tests
.\dev.cmd installer -Version 0.5.0
```

## A map

| | |
|---|---|
| `clients/windows-app/` | The app: window, setup, pointer, tray, keys, microphone, updates (Rust, egui) |
| `clients/windows/` | What touches Windows: capture, the names on the screen, mouse, keyboard, windows |
| `clients/core/`, `clients/protocol/` | The connection between app and brain |
| `clients/windows/packaging/` | The installer (WiX) |
| `src/freefall/server/` | Understanding, skills, learning. Each file says at its top what it is for |
| `src/freefall/safety/` | The gate every action passes |
| `src/freefall/audio/` | Voice detection and speech models |
| `src/freefall/providers/` | Local and online models |
| `src/freefall/knowhow/` | What Apollo knows about programs, as plain text files |
| `tests/` | The tests. `world.py` is the made-up Windows |
| `brand/` | The logo and the pictures of these pages, and the scripts that draw them |

The package is called `freefall`, after the project Apollo grew out of. Renaming it would touch every file for no gain.

## Adding a skill

A small one is often only a text file: `src/freefall/knowhow/` holds the words, places and shortcuts of programs, one file each. It is the easiest way to help.

A bigger one is a Python file in `server/` with a function that reads a sentence and returns what to do, or `None` when it is not sure. Look at `server/spotify.py` for a short example, and write the sentences you want it to understand as tests first.

## Tests

`.\dev.cmd test` uses no model, no microphone and no real windows. A few tests need programs you may not have (Blender, FreeCAD, Godot) and are skipped then.

## Making a release

1. `.\dev.cmd installer -Version 1.2.3`
2. Create a release with the tag `v1.2.3` on GitHub and attach `Apollo-1.2.3-x64.msi` with exactly that name.

The Update button takes the latest release, if its version is higher than its own, and accepts the file only if its SHA-256 is the one GitHub gives.
