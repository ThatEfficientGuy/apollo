<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
    <img src="docs/images/hero-light.png" alt="Apollo: you talk, it does it on your computer. A free, open source voice assistant for Windows that sees your screen, uses your apps and learns what you show it.">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/ThatEfficientGuy/apollo/releases/latest"><img src="https://img.shields.io/github/v/release/ThatEfficientGuy/apollo?label=download&color=1f86c7&style=for-the-badge" alt="Download the latest version"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?style=for-the-badge" alt="Windows 10 and 11">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2fa86b?style=for-the-badge" alt="MIT license"></a>
</p>

<p align="center">
  <b><a href="#install">Install</a></b> ·
  <b><a href="#what-it-can-do">What it can do</a></b> ·
  <b><a href="#it-learns">It learns</a></b> ·
  <b><a href="#how-it-works">How it works</a></b> ·
  <b><a href="#not-there-yet">Not there yet</a></b> ·
  <b><a href="docs">Guides</a></b>
</p>

<p align="center">
  <a href="https://www.youtube.com/watch?v=UpMKj-Shpe4"><img src="docs/images/video.png" width="640" alt="Watch the video about Apollo on YouTube, 2 minutes 29"></a>
</p>

Apollo is a voice assistant that **uses your computer the way you do**. It listens, looks at the screen, moves the mouse and types. Say *“put the subtitles in English”*, *“make a gear with 30 teeth”* or *“summarize this page”*, and watch it happen.

- **It is built for Windows.** Many assistants that use your computer for you started on the Mac. Apollo is made for Windows, and only for Windows.
- **It learns.** Point at a button and say *“click on this one”*. It remembers the button, not the spot, and finds it again when the window has moved.
- **It runs on your PC.** The AI model, your voice, your lessons: all local. No account, no subscription, no key.
- **It asks before it matters.** Sending, deleting and paying need your yes. Press <kbd>Esc</kbd> twice and it stops.
- **It is free, and all of it is here.** MIT license, code, tests and the reasons behind it.

> [!NOTE]
> This is an early version, made by one person, and it is still in development. It makes mistakes. [What it can't do yet](#not-there-yet) is written down just as plainly as what it can.

Apollo relies heavily on the work of **[Freefall](https://github.com/walidboulanouar/freefall)**, an open source voice and screen agent. [More about that](#built-on-freefall).

## Install

1. **[Download the latest version](https://github.com/ThatEfficientGuy/apollo/releases/latest)** (`Apollo-…-x64.msi`, about 80 MB) and open it.
2. Leave *“Open Apollo and choose what it should use”* ticked.
3. **Tick what you want and press Install.** The best choices are ticked already. Apollo downloads them, and the free program that runs them ([Ollama](https://ollama.com)), by itself.

<p align="center"><img src="docs/images/app-setup.png" width="720" alt="The setup page. Brain: Qwen 3.5 9B, recommended; Qwen 3.5 4B; Qwen 3.5 27B. Ears: Parakeet, recommended; Whisper Small; Whisper Turbo."></p>

> [!IMPORTANT]
> Windows will say **“Windows protected your PC”**, because the installer is not signed: a certificate costs money every year, and Apollo is free. Click *More info*, then *Run anyway*. Every release lists the SHA-256 of its file, so you can check that yours is the real one.

**What you need:** Windows 10 or 11 (64-bit), a microphone if you want to talk, about 15 GB of free disk, and for the recommended model an **NVIDIA graphics card with 10 GB** of memory. With a smaller card, setup ticks a lighter model. With none, use an [online model](docs/choosing-models.md#online-models) with your own key.

**Updates:** *Settings → Update Apollo*. One click: it downloads the new version, checks it, replaces the program and opens again. Your history, memory, lessons, settings and models stay.

## What it can do

Hold <kbd>Ctrl</kbd>+<kbd>Space</kbd> and talk, press <kbd>Alt</kbd>+<kbd>Space</kbd> and type, or let it listen all the time. English and French.

| | Say, for example |
|---|---|
| **Your PC** | “Open Discord” · “Close everything except Brave” · “It's too loud” · “Why is my computer slow?” |
| **YouTube** | “Put the subtitles in English” · “Audio track in French” · “Set the quality to 1080p” · “Skip 30 seconds” · “Open MrBeast's channel” |
| **Websites** | “Show me the images” · “Next page” · “This page in French” · “Go to the history section” · “Open the issues” · “Cheapest first” |
| **Reading** | “Summarize this page” · “How much is it?” · “Show me where” · “Explain the second point” · “Simpler” |
| **Research** | “Compare the Steam Deck and the Switch 2” · “Do some research on heat pumps” (answers with its sources) |
| **Writing** | “Write what I say” · “Make this shorter” · “Translate it into French” · “Sort these lines” |
| **Spotify, Discord, Steam** | “Play One More Time by Daft Punk” · “Mute me” · “What's unread?” · “Open the store page of Hades” |
| **Files** | “Rename this to holiday” · “Move the last download to my desktop” · “Zip these” · “Undo” |
| **Blender** | “Make a castle” · “Make it red” · “Put three trees around it” |
| **Godot** | “Make a platformer game” · “You win when all the coins are collected” · “Make the enemy chase me” · “Where do I change the gravity?” · “Show me around” |
| **FreeCAD** | “Make a box 40 by 30 by 10” · “Drill a 4 mm hole in each corner” · “Export it for printing” · “Which workbench is for a house?” |
| **Paint** | “Draw a red car on a green field” · “Make it bigger” · “Undo” |

And in any other program: it reads the names of the buttons, looks at the picture, and works it out. Not sure what to say? Ask **“What can I say here?”**

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/gallery-dark.png">
    <img src="docs/images/gallery-light.png" alt="Things Apollo made from one sentence each: a castle, a pirate ship and a village in Blender; a platformer, a coin hunt and a 3D game in Godot; a gear, hooks, a chair and a chess pawn in FreeCAD; a red car on a field in Paint.">
  </picture>
  <br><sub>Made by Apollo's own commands in the real Blender, Godot and FreeCAD, and by its Paint part. One sentence each; the Paint scene took four.</sub>
</p>

## It learns

This is what Apollo is about. No assistant knows every program you use. This one can be **shown**.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/learning-dark.png">
    <img src="docs/images/learning-light.png" alt="How Apollo learns. A: you show it a button, and it remembers the button, not the spot. B: it works something out, checks that it worked, and keeps the way. Next time it goes straight there, even when you say it in other words.">
  </picture>
</p>

- **Show it once.** *“I'm going to teach you how to sort my games. Look at my screen.”* Do it, and explain while you do. *“That's it.”*
- **Point at it.** Rest the mouse on something and say *“click on this button right here”*. A button without a name works too: Apollo keeps its picture and what stands beside it.
- **Correct it.** It failed? Put the mouse on the right thing and say *“click here”*. That is now the way. It did something wrong? *“That was wrong”*, and it forgets.
- **Give it a word.** *“When I say good night, close Discord and Brave.”* *“Every day at 9, open Spotify.”*
- **It teaches itself.** What it worked out with the AI model and saw working, it keeps as steps. The second time needs no AI model: in our test, 0.7 seconds instead of 3.

All of it is one readable file, `taught.json`, in your own folder. [More about learning →](docs/learning.md)

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
    <img src="docs/images/how-it-works-light.png" alt="How Apollo works, in seven steps. 1 You talk. 2 Understand. 3 Do I know this? If yes, go to 5. 4 Look and think. 5 Is it safe? 6 Do it, then check. 7 Remember, so that next time step 3 says yes.">
  </picture>
</p>

The idea in one sentence: **a small model on your PC is slow and sometimes wrong, so Apollo asks it as rarely as possible.** Most everyday requests are recognised by code and done at once. The model is for what is new, and what it works out is kept.

[Every step explained →](docs/how-it-works.md) · [Why it is built this way, and what did not work →](docs/design-notes.md)

## What it looks like

<table>
  <tr>
    <td width="50%"><img src="docs/images/app-working.png" alt="Apollo at work, with each step it has done"><br><b>At work.</b> Every step is shown while it happens.</td>
    <td width="50%"><img src="docs/images/app-memory.png" alt="The memory page"><br><b>Memory.</b> What it knows, yours to change.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/app-brain.png" alt="The brain page"><br><b>Brain.</b> The models on your PC, or your own key.</td>
    <td width="50%"><img src="docs/images/app-settings.png" alt="The settings page"><br><b>Settings.</b> Update Apollo with one click.</td>
  </tr>
</table>

## Speed

Most requests need **no picture at all**: Windows tells Apollo the names of the buttons and the text on your screen. Only when that is not enough does the model look at the screen itself.

| What you ask¹ | How Apollo does it | Time |
|---|---|---|
| Something it knows, a button with a name | without a picture, mostly without the model | well under 1 s |
| Something new that it has to work out | the model reads the list of what is on the screen | about 3 s; under 1 s the next time |
| An icon without a name | the model looks at a small picture | about 3.5 s |
| A question about the picture itself | the model looks at the whole screen | the slowest kind; quicker at *Balanced* |

<sub>¹ Qwen 3.5 9B on a GTX 1080 Ti from 2017; newer cards are faster. 81 requests from a real test, said again on a simulated PC: half were done within 0.4 s, the slowest took 5 s.</sub>

How closely it looks at a whole screen can be changed under *Settings → Brain → More options*: *Full detail* (at the start) reads the smallest text, *Balanced* and *Fastest* are quicker and miss small things.

Which model for which PC: [choosing models](docs/choosing-models.md).

## Your data

With the recommended setup, **your screen, your voice and your history never leave your PC**. There is no telemetry and no account.

| Goes online | When |
|---|---|
| Search words | You ask for something from the web |
| Your screen or your request | Only if *you* choose an online model instead of a local one. Apollo names the company and asks first |
| A question to GitHub: “which version is the newest?” | You press *Update*, or install Ollama in setup |
| Model downloads (Ollama, Hugging Face) | You press *Install* in setup |

Your things are in `%APPDATA%\Apollo` (settings, history) and `%USERPROFILE%\.apollo` (lessons, memory, speech models). Uninstalling leaves them there; delete the folders to remove them.

**Safety.** Every action, from the model or not, passes one gate: rules that no text on your screen can switch off, and a question to you before something is sent, deleted or paid. It never reads password fields. You choose how much it may do, from *only say it* to *hands-on*. Still, it moves a real mouse: stay near <kbd>Esc</kbd>. [Security →](SECURITY.md)

## Not there yet

Honestly, and in the order it matters:

- **It makes mistakes.** Of 81 real sentences from one evening of use, replayed on a simulated screen, about 73 went right. When it doesn't know, it should ask; sometimes it still guesses.
- **Icons without a name are hard.** Asked to find an icon in a picture, the recommended model found 15 of 30. Teaching it the button helps.
- **Noise, accents and names.** Misheard app names are repaired often, not always.
- **Making things** starts from ready pieces: 270 builds for Blender, 75 drawings for Paint, 40 parts for FreeCAD, and the pieces of a game for Godot. Simple shapes and holes in FreeCAD take any size. A whole game or machine of its own design, complicated parts and free drawing don't work. It can't crop or resize a picture yet.
- **Playing games.** It solved a box puzzle and won a card fight, both made for the test. It can't play your Steam library.
- **Windows 11:** installed and working in a first try, but not fully tested yet.
- **Little tested:** PCs without an NVIDIA card, more than one screen, languages other than English and French, sites behind a login.
- **Some menus stay invisible** to it when a program draws them in its own way, for example a few in Steam.

**In development:** faster local models · better understanding of icons · longer tasks with many steps · sharing lessons with others. Ideas and bugs are welcome in the [issues](https://github.com/ThatEfficientGuy/apollo/issues).

## Build it yourself

You need [Rust](https://rustup.rs), Python 3.13 and, for the installer, the [.NET SDK](https://dotnet.microsoft.com/download).

```powershell
git clone https://github.com/ThatEfficientGuy/apollo
cd apollo
.\dev.cmd setup     # a Python environment in .venv
.\dev.cmd run       # build the app and start it
.\dev.cmd test      # the tests, Python and Rust
.\dev.cmd installer # the .msi
```

The window, the pointer and everything that touches Windows are **Rust** (`clients/`). Understanding, skills, learning and safety are **Python** (`src/`). They talk over a local connection that only they can use. [A map of the code →](docs/building.md)

## Built on Freefall

**I relied heavily on [Freefall](https://github.com/walidboulanouar/freefall)**, the open source voice and screen agent by Walid Boulanouar and its contributors. Apollo started from their code. The connection between app and brain, the safety gate and the model adapters began there, and many things inside the code still carry its name. Without their work there would be no Apollo. Thank you!

I'm not part of the Freefall project. I'm just someone who wanted to make something similar on Windows. So if something in Apollo is broken, [tell me here](https://github.com/ThatEfficientGuy/apollo/issues), not them.

## Thanks

Apollo also runs on [Qwen](https://github.com/QwenLM), [Ollama](https://ollama.com), [Parakeet](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3), [Whisper](https://github.com/openai/whisper), [onnx-asr](https://github.com/istupakov/onnx-asr), [Silero VAD](https://github.com/snakers4/silero-vad) and [egui](https://github.com/emilk/egui).

[MIT license](LICENSE). Use it, change it, share it. Freefall's code is under the MIT license too; [its notice is here](THIRD-PARTY-NOTICES.txt).
