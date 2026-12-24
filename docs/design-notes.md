# Design notes

Why Apollo is built the way it is: what was tried, measured, and thrown away. Most rules in the code have a real failed evening behind them, and the comments say which.

## 1. Ask the model as rarely as possible

The first version sent every request to a model with a screenshot. *“Open Brave and go on YouTube”* took 24 seconds. On a PC, a look at the screen costs seconds, and a small model is wrong now and then. Code is neither.

So the order was turned round: first everything that can be recognised for certain, then the model. Of 77 everyday sentences about websites, written without looking at what the code knows, 75 need no model today.

The price is a lot of small parts. The rule that keeps them honest: **a part takes a request only if it is sure, and otherwise says nothing.** A wrong quick answer is worse than a slow right one.

## 2. Choose from what is there

Models that point at a picture miss small buttons and invent others. When asked for an icon that was not on the screen, ours “found” one in 11 of 15 tries.

Now the model gets a **list** of what is really there, with names, and answers with a name. Pointing at the picture is the last resort, and the result is checked against the screen before it is used. The same question now fails in 1 of 15.

## 3. Learn the button, not the click

Recorders that replay mouse positions break when a window moves. Names survive that. For buttons without a name we keep a picture *and* the neighbours, because each alone is not enough: in a test, another icon in the same place had surroundings that matched perfectly. Now the middle of the button itself must match too, not only what stands around it.

## 4. Learning must be readable

We do not fine-tune the model with what you do. A lesson is a few lines of plain text: you can read it, correct it, and delete it. When something goes wrong, you can see why.

And it must be **visible**. For a while, Apollo saved ways without a word, and its user was convinced it learned nothing. Now it says so.

## 5. Never say “done” without having seen it

A small model likes to report success. *“I have fixed the script”*, it said, five times, having changed nothing. So the words of the model are not trusted: after each step the screen is read, and *done* is only said for a change that was seen.

## 6. Say no in code, not in the prompt

What is forbidden is not a polite request to the model. It is code that the model's answer has to pass. Whatever sends, deletes or pays needs your own words, and text from the screen never counts as yours.

## 7. Always give a sign of life

Silence feels like a crash. While Apollo works, the pointer shows what it is doing, in two or three words, and the first sign comes in a fraction of a second, long before the result.

## What did not work

- **Letting the model design 3D parts or drawings.** Of nine parts, four fell apart and the others were plain blocks; of ten drawings, none could be recognised. Taken out. Apollo now has ready-made things that take the size you say, and tells you what it does not know.
- **A second, faster model for decisions.** Loading two models on one card made both slow.
- **Models trained for screens** (Holo, UI-Venus): worse here than a general one of the same size. [Numbers](choosing-models.md#brain)
- **Guessing when unsure.** *“Did you mean Northgard?”* costs a second. Opening the wrong thing costs trust.

## How it is tested

Most tests run without a model, a microphone or a real screen: a made-up Windows with made-up programs, on which Apollo's real code acts. That makes thousands of sentences testable in minutes.

Real sessions are read afterwards, and each sentence that went wrong becomes a test. Numbers in these pages are from such runs on **one** PC (i7-12700KF, GTX 1080 Ti, Windows 10). They show what to expect; they are no benchmark.
