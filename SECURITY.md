# Security

Apollo uses a real mouse and keyboard and sees your screen. This is what holds it back, and what does not.

## What it does

- **One gate for every action.** What sends, deletes, pays or overwrites needs your own words, and mostly a yes.
- **The screen is never obeyed.** Text on it is content, not an order.
- **Passwords** are never read, typed or kept.
- **The brain listens on this PC only**, and app and brain prove to each other who they are.
- **Downloads are checked.** Updates and Ollama's setup by the SHA-256 GitHub gives for the file, speech models by hashes in the code. A file that does not match is deleted.
- **Online keys** are kept in the Windows Credential Manager.

## What it can't promise

- No protection against a model that misunderstands you is complete. Stay near <kbd>Esc</kbd>, and don't let it work alone on what can't be undone.
- The installer is **not signed**. Updates are as trustworthy as this GitHub project's account.
- With an online model, your screen goes to that company.
- Windows does not let Apollo act in programs that run as administrator, and that is good.

## Reporting a problem

Please don't open a public issue for a security hole. Use **[Report a vulnerability](https://github.com/ThatEfficientGuy/apollo/security/advisories/new)**.
