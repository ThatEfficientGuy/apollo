# How it learns

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/learning-dark.png">
  <img src="images/learning-light.png" alt="Two ways to learn: you show it, or it works it out">
</picture>

## Teaching it

**A whole task.** Say *“I'm going to teach you how to mute Discord. Look at my screen.”* Now do it, and explain as you like. Say *“That's it.”* Apollo tells you what it saw. From then on, *“mute Discord”* does it.

**One button.** Rest the mouse on it and say *“click on this button right here”*. During a lesson, that becomes a step.

**After a mistake.** Apollo could not do it, or pressed the wrong thing? Put the mouse on the right one and say *“click here”*. It now belongs to what you had asked for.

**A word for several things.** *“When I say good night, close Discord and Brave.”*

**At an hour.** *“Every day at 9 open Spotify.”* *“Every 30 minutes tell me to stretch.”* Apollo has to be open and listening then.

**Windows.** *“Remember these windows as work”*, and later *“open my work setup”*.

## The button, not the spot

A click at “x 812, y 344” is wrong as soon as the window moves. So a lesson keeps what the button **is**:

1. its **name**, if the program gives one: “Sort by”;
2. if it has none, a small **picture** of it, and its **neighbours**: “the button right of the search box”.

When you ask again, Apollo looks for that button where it is now. The picture of the button itself is compared, not only its surroundings, so another button in the same place is not taken for it. When it is gone, Apollo clicks nothing and asks you to show it again (`server/spots.py`).

## What it keeps by itself

When the AI model worked something out, the steps are kept if

- the result was **seen**, or you said yes to “Is that what you wanted?”;
- every step has a **name** that can be found again;
- it contains nothing private: no text you typed that was not part of your request, no numbers, never a password.

Apollo says *“I'll remember how.”* and, when it uses it, *“I remembered how.”* The next time needs no AI model. Other words lead to the same way: “sort my games by recent activity”, “trie mes jeux par activité récente”. Opposites and near misses do not: “sort by size” is not “sort by name”.

A way that no longer fits is dropped, and the task is worked out again.

## Seeing and changing what it knows

- *“What did I teach you?”*, or **Settings → Memory**.
- *“Forget how to mute Discord.”* *“That was wrong.”*
- The file is `%USERPROFILE%\.apollo\taught.json`. A lesson looks like this:

```json
{
  "name": "sort my games by recent activity",
  "steps": ["Click \"Sort by\"", "Click \"Recent activity\""],
  "how": "worked",
  "app": "steam"
}
```

Lessons are requests in plain words. Doing one again passes the same safety questions as saying it, so a lesson can't send or delete behind your back.

## What it does not do

It does not train or change the AI model. “Learning” here means: a small, readable memory of what you showed and what worked. You can check it, correct it, copy it to another PC, or delete it.
