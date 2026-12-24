"""Small things of the day (server/comfort.py): one program's sound, two
windows side by side, a program that hangs, the clipboard, the downloads."""

import asyncio
from types import SimpleNamespace as N

import pytest

from freefall.instant import InstantError
from freefall.server import comfort, extras, pc


def way(text):
    m = extras.match(text, "Brave", False)
    return m.keys if m is not None and m.kind == "pc" and m.text == "extra" else None


@pytest.mark.parametrize(
    "said, keys",
    [
        ("mute Discord", ("sound", "Discord", "mute")),
        ("turn Discord down a bit", ("sound", "Discord", "-12")),
        ("make Spotify a lot louder", ("sound", "Spotify", "+40")),
        ("Discord is too loud", ("sound", "Discord", "-25")),
        ("set the volume of Spotify to 30%", ("sound", "Spotify", "30")),
        ("lower the sound of the game", ("sound", "game", "-25")),
        ("baisse le son de Discord", ("sound", "Discord", "-25")),
        ("mets Spotify à 20%", ("sound", "Spotify", "20")),
        ("put Brave on the left and Discord on the right", ("side by side", "brave", "discord")),
        ("put Discord on the right and Brave on the left", ("side by side", "brave", "discord")),
        ("mets Brave à gauche et Discord à droite", ("side by side", "brave", "discord")),
        ("put them side by side", ("both", "sides")),
        ("swap the windows", ("both", "swap")),
        ("make this window wider", ("shape", "wider")),
        ("make this window float", ("shape", "float")),
        ("force close Blender", ("kill", "Blender")),
        ("Steam is not responding, close it", ("kill", "Steam")),
        ("what's in my clipboard", ("clip", "read")),
        ("tell me when the download is finished", ("download", "tell", "")),
        ("let me know when my game is done downloading", ("download", "tell", "steam")),
        ("préviens-moi quand le téléchargement est fini", ("download", "tell", "")),
    ],
)
def test_heard(said, keys):
    assert way(said) == keys


@pytest.mark.parametrize(
    "said",
    ["mute the video", "turn it down", "make it bigger", "make the cube bigger", "put the text on the left and the picture on the right", "kill the lights", "is the game good", "tell me when you are done", "mute my mic", "turn down the offer from Sarah", "the video is stuck", "split the text in two", "read the message"],
)
def test_not_heard(said):
    assert (way(said) or ("",))[0] not in ("sound", "side by side", "both", "shape", "kill", "clip", "download")


def test_the_sound_of_one_program(monkeypatch):
    asked = []

    async def control(*args):
        asked.append(args)
        if args[1] == "*":
            return {"ok": True, "lines": [{"program": "spotify", "active": True}]}
        return {"ok": True, "lines": [{"program": "discord", "active": True, "level": 75, "muted": False}]} if "discord" in args[1] else {"ok": False, "error": "no_sound"}

    async def windows():
        return []

    from freefall.server import everyday, windows_tasks

    monkeypatch.setattr(everyday, "control", control)
    monkeypatch.setattr(windows_tasks, "windows", windows)
    assert asyncio.run(comfort.set_sound("Discord", "-25")) == "Discord at 75%."
    assert asked[0] == ("sound", "discord", "-25")
    with pytest.raises(InstantError, match="Blender makes no sound right now.*Spotify"):
        asyncio.run(comfort.set_sound("Blender", "mute"))


def test_it_tells_when_the_download_is_there(monkeypatch, tmp_path):
    told = []

    async def tell(text):
        told.append(text)

    real = asyncio.sleep
    monkeypatch.setattr(pc, "_tell", tell)
    monkeypatch.setattr(pc, "_sound", lambda: None)
    monkeypatch.setattr(extras, "_known", lambda name: tmp_path)
    monkeypatch.setattr(comfort, "steam_downloads", dict)
    monkeypatch.setattr(comfort.asyncio, "sleep", lambda s: real(0.01))

    async def main():
        assert "no download" in await comfort.download(N(), "tell", "")
        part = tmp_path / "game.zip.crdownload"
        part.write_bytes(b"x" * 10)
        assert "0 MB so far" in await comfort.download(N(), "how", "")
        assert (await comfort.download(N(), "tell", "")).startswith("Okay, I tell you")
        await real(0.05)
        assert not told
        part.rename(tmp_path / "game.zip")
        for _ in range(100):
            await real(0.01)
            if told:
                break

    asyncio.run(main())
    assert told == ["The download is finished: game.zip."]


def test_what_steam_still_downloads(monkeypatch, tmp_path):
    from freefall.server import games

    apps = tmp_path / "steamapps"
    apps.mkdir()
    (apps / "libraryfolders.vdf").write_text('"libraryfolders" { "0" { "path" "' + str(tmp_path).replace("\\", "\\\\") + '" } }')
    (apps / "appmanifest_1.acf").write_text('"AppState" { "appid" "1" "name" "Northgard" "BytesToDownload" "100" "BytesDownloaded" "25" }')
    (apps / "appmanifest_2.acf").write_text('"AppState" { "appid" "2" "name" "MapleStory" "BytesToDownload" "100" "BytesDownloaded" "100" }')
    monkeypatch.setattr(games, "_steam", lambda: tmp_path)
    assert comfort.steam_downloads() == {"1": ("Northgard", 0.25)}


def test_windows_own_parts_are_never_forced(monkeypatch):
    from freefall.server import windows_tasks
    from freefall.server.questions import Question

    async def windows():
        return [dict(id="1", processName="explorer", className="CabinetWClass", title="Files", handle=1), dict(id="2", processName="blender", className="B", title="Blender", handle=2)]

    monkeypatch.setattr(windows_tasks, "windows", windows)
    with pytest.raises(InstantError, match="belongs to Windows"):
        asyncio.run(comfort.kill(N(), "File Explorer"))
    with pytest.raises(Question, match="not saved in it is lost"):
        asyncio.run(comfort.kill(N(), "Blender"))


def test_every_window_that_would_close_is_named(monkeypatch):
    from freefall.server import windows_tasks
    from freefall.server.questions import Question

    ended = []

    async def windows():
        return [dict(id=str(i), processName="notepad", className="Notepad", title=t, handle=i) for i, t in enumerate(("letter.txt - Notepad", "list.txt - Notepad"), 1)] if not ended else []

    monkeypatch.setattr(windows_tasks, "windows", windows)
    monkeypatch.setattr(comfort, "_end", ended.append)
    with pytest.raises(Question, match="2 windows open: letter.txt.*list.txt.*All of them close") as asked:
        asyncio.run(comfort.kill(N(), "Notepad"))
    assert not ended, "nothing is closed before the yes"
    assert asked.value.answer("no") is False
