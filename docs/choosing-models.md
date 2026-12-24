# Choosing models

Setup offers these the first time. To come back to it: **Settings → About → Setup**.

## Brain

The model that understands you when the built-in commands don't, and that sees your screen. It runs through [Ollama](https://ollama.com), a free program that setup installs for you.

| | Download | Graphics card | |
|---|---|---|---|
| **Qwen 3.5 9B** (recommended) | 6.6 GB | 10 GB or more | The best of those tested with Apollo |
| Qwen 3.5 4B | 3.4 GB | 5 GB or more | Quicker. As good with everyday sentences, worse when something can't be done: it sometimes claims success |
| Qwen 3.5 27B | 17 GB | 24 GB | Should be better still. Not tested with Apollo yet |

What was compared, on the same sentences and the same screens (a GTX 1080 Ti, December 2026):

| | Everyday sentences right | Icons found in a picture |
|---|---|---|
| Qwen 3.5 9B | 119 of 145 | 15 of 30 |
| Holo 3.1 4B | 116 of 145 | 10 of 30 |
| UI-Venus 2 9B | not run on all 145; 49 of a set of 81, where Qwen 3.5 9B had 55 | 12 of 30 |

On a card that is too small, half of the model runs on the processor, and every answer takes many times longer. Then take the lighter model or an online one.

Already have other models in Ollama or LM Studio? **Settings → Brain** lists them. Choose one that sees pictures.

## Ears

They turn your voice into words, on your PC.

| | Download | |
|---|---|---|
| **Parakeet** (recommended) | 660 MB | The fastest. 25 European languages |
| Whisper Small | 250 MB | Together with Parakeet it checks names: Apollo tells it which apps you have |
| Whisper Turbo | 1.1 GB | The most exact, slower. Asked when the other two disagree. About 100 languages |

You can install all three; they help each other.

## How closely it looks

Apollo starts with **Full detail**: the model gets every pixel of your screen. It can then read small text, but a look takes longest. Under **Settings → Brain → More options**:

| | Longest side | A look, measured¹ | |
|---|---|---|---|
| **Full detail** | your screen's own | about 8 s | Reads the smallest text |
| **Balanced** | 1024 pixels | about 3 s | Small text gets harder to read |
| **Fastest** | 768 pixels | less | Misses small text and small buttons |

<sub>¹ Full HD screen, Qwen 3.5 9B, GTX 1080 Ti.</sub>

<img src="images/app-detail.png" width="640" alt="The choice between Full detail, Balanced and Fastest">

This matters less than it seems. Buttons with a name are found from their names, at any setting, and most requests need no look at all. If Apollo is slow in one program, try *Balanced* first.

## Online models

No suitable graphics card? Under **Settings → Brain → With a key**, use your own key for OpenAI, Anthropic, Google Gemini, OpenRouter or DeepSeek, or your ChatGPT plan through the Codex program. Then **your screen and your requests go to that company**, and it may charge you. Apollo tells you which one, and asks first. Keys are kept in the Windows Credential Manager.
