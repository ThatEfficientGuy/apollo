# Helping

Thank you! These help most:

- **Tell us what went wrong.** What you said, what Apollo did, what it should have done. The history of the session is in `%APPDATA%\Apollo\history\active`. Read it before you share it: it holds what you said and what was on your screen.
- **Teach it a program you know.** The files in `src/freefall/knowhow/` are plain text.
- **Try it where we could not:** Windows 11, other graphics cards, other languages, several screens.

## Changing code

1. [Build it](docs/building.md) and run `.\dev.cmd test`.
2. Write the sentence that should work as a test, then make it work.
3. Keep to the two rules in the [design notes](docs/design-notes.md): a part that is not sure says nothing, and *done* is only said for what was seen.
4. Never weaken a safety check to make something work.

Open an issue before a big change, so that nobody works for nothing. By contributing, you agree that your work is under the [MIT license](LICENSE).
