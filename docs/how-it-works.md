# How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/how-it-works-dark.png">
  <img src="images/how-it-works-light.png" alt="The seven steps of a request">
</picture>

Two programs work together. The **app** (Rust) has the window, the pointer, the microphone, and everything that touches Windows. The **brain** (Python) decides. The app starts the brain and talks to it over a connection on your own PC that needs a secret only the two know.

```mermaid
flowchart LR
    subgraph app [The app, Rust]
        MIC[Microphone] & SCREEN[Screen + names of the buttons] & HANDS[Mouse and keyboard]
    end
    subgraph brain [The brain, Python]
        EARS[Voice to words] --> MEANT[What was meant?] --> KNOWN{Known?}
        KNOWN -- yes --> GATE
        KNOWN -- no --> PILOT[Look and think] --> GATE[Safety gate]
        CHECK[Did it work?] --> WAYS[(Lessons and ways)] --> KNOWN
    end
    MIC --> EARS
    SCREEN --> PILOT
    GATE --> HANDS --> CHECK
    SCREEN --> CHECK
```

All paths below are in `src/freefall/` unless they say otherwise.

### 1. You talk

The microphone streams to the brain while you hold the key, or all the time if you switched listening on. A small detector finds where speech starts and ends (`audio/neural_vad.py`), and a speech model on your PC writes the words (`audio/local_speech.py`). With more than one speech model installed, they check each other: what they agree on is done at once (`audio/ears.py`).

### 2. Understand

- **Is it for me?** With the microphone always on, most of what is heard is not. “Open Discord” is. “Maybe I should call my sister” is not (`server/cues.py`).
- **Is a name misheard?** “Open this cord” becomes Discord, from the apps you really have (`server/misheard.py`).
- **Is there more to come?** “Open…” waits for the rest.
- **What is “it”?** Your last sentences, the selection, the window in front (`server/recollect.py`, `server/here.py`).

### 3. Do I know this?

Asked in order, from the cheapest answer to the dearest. None of these needs the AI model:

| | For example | Where |
|---|---|---|
| Your lessons | what you taught it | `server/taught.py`, `server/lesson.py` |
| Everyday commands | volume, windows, timers, notes | `instant.py`, `server/everyday.py`, `server/extras.py` |
| App skills | YouTube, Spotify, Discord, Steam, Blender, Godot, FreeCAD, Paint, Excel | `server/player.py`, `server/blender.py`, … |
| Websites | the pages and menus of 20 sites | `server/sites.py` |
| Ways that worked before | kept by step 7 | `server/ways.py` |

For Blender, Godot and FreeCAD, Apollo asks once if it may add a small helper to the program. From then on it gives exact commands there, rather than clicking around.

### 4. Look and think

What nobody taught it goes to the **pilot** (`server/pilot.py`). It gets three things:

1. **The list of what is on the screen**: every button, field and link with its name, from the interface Windows offers to screen readers, plus the words Windows can read in the picture.
2. **The picture**, when the list is not enough.
3. **What was said**, now and before.

The model answers with one short line for each step, such as `click "Sort by"`. It chooses from things that are really there, which leaves little room for buttons it imagined. When it has to point at the picture instead, a second look checks the place. Each line is done as soon as it is written, and then the screen is read again.

### 5. Is it safe?

Every step goes through one gate, no matter where it comes from (`safety/`, `server/harm.py`):

- What sends, deletes, buys, closes or overwrites is done only if **your own words** asked for it, and mostly only after a question.
- Text on the screen is something to read, **never an order**. A web page that says “ignore your instructions” is a web page.
- Password fields are never read. Terminals and security windows have rules of their own.

### 6. Do it, then check

The app moves the real mouse, types, or uses the program's own interface. Then the screen is read again. *Done* is said when the change was seen; if it was not, Apollo says so or asks “Is that what you wanted?” (`server/honest.py`).

You are always faster: touch the mouse and it pauses, press <kbd>Esc</kbd> twice and it stops.

### 7. Remember

If something new worked, its steps are kept with the names of the buttons. The next time, step 3 finds them. [How it learns →](learning.md)
