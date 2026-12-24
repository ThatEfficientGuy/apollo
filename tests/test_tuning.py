"""Windows' own settings by a plain wish (server/tuning.py). Nothing of this
PC is changed here: the registry, the devices and the pages are made up."""

import asyncio
import functools
from types import SimpleNamespace

import pytest
from real_lines import real

from freefall.instant import InstantError, Intent
from freefall.server import everyday, files, onscreen, pc, player, tuning, windows_tasks
from freefall.server.questions import Question


def waits(f):
    @functools.wraps(f)
    def run(*a, **k):
        return asyncio.run(f(*a, **k))

    return run


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(files, "_done", [])


@pytest.mark.parametrize(
    "said, how",
    [
        ("turn on dark mode", ("theme", "dark")), ("switch Windows to light mode", ("theme", "light")), ("turn off dark mode", ("theme", "light")), ("mets le mode sombre", ("theme", "dark")),
        ("the mouse is too slow", ("mouse", 3, "")), ("make the mouse a bit faster", ("mouse", 1, "")), ("make the mouse much slower", ("mouse", -6, "")), ("set the mouse speed to 12", ("mouse", 0, "12")), ("la souris est trop rapide", ("mouse", -3, "")),
        ("make the mouse wheel faster", ("wheel", 2)), ("scrolling is too fast", ("wheel", -2)), ("make the cursor bigger", ("pointer", 2)), ("make the mouse pointer smaller", ("pointer", -2)), ("I can't see my cursor", ("pointer", 2)),
        ("never turn off the screen", ("screen off", 0)), ("keep the screen on", ("screen off", 0)), ("turn off the screen after 10 minutes", ("screen off", 10)), ("n'éteins jamais l'écran", ("screen off", 0)),
        ("make the PC sleep after 30 minutes", ("sleep after", 30)), ("put the computer to sleep after an hour", ("sleep after", 60)), ("keep the PC awake", ("sleep after", 0)), ("when does the screen turn off", ("when off",)),
        ("switch the sound to my headphones", ("device", "out", "headphones")), ("use my headset for the sound", ("device", "out", "headset")), ("play the sound on the speakers", ("device", "out", "speakers")), ("mets le son sur le casque", ("device", "out", "casque")),
        ("the sound comes out of the wrong speakers", ("device", "out", "")), ("change my microphone", ("device", "in", "")), ("use my headset as the microphone", ("device", "in", "headset")), ("which speakers do I have", ("devices", "out")), ("which microphones do I have", ("devices", "in")),
        ("set my mic to 80%", ("mic", "80")), ("my mic is too quiet", ("mic", "+15")), ("turn my microphone down", ("mic", "-15")),
        ("show file extensions", ("explorer", "extensions", True)), ("hide hidden files", ("explorer", "hidden", False)), ("affiche les fichiers cachés", ("explorer", "hidden", True)),
        ("which program uses the most memory", ("busy", "memory")), ("what's using my CPU", ("busy", "cpu")), ("why is my PC so slow", ("busy", "both")), ("pourquoi mon pc rame", ("busy", "both")),
        ("which programs start with Windows", ("starts",)), ("stop Steam from starting with Windows", ("start with", "Steam", False)), ("don't open Discord at startup", ("start with", "Discord", False)), ("let Discord start with Windows again", ("start with", "Discord", True)),
        ("which wifi am I on", ("network",)), ("switch to the French keyboard", ("keyboard", "french")), ("what's my screen resolution", ("screen is",)),
        ("turn off bluetooth", ("switch", "bluetooth", "Bluetooth", False)), ("turn on night light", ("switch", "nightlight", "night light", True)), ("switch notifications off", ("switch", "notifications", "notifications", False)), ("désactive le wifi", ("switch", "network-wifi", "Wi-Fi", False)),
        ("open task manager", ("tool", "Taskmgr.exe", "Task Manager")), ("ouvre le gestionnaire des tâches", ("tool", "Taskmgr.exe", "Task Manager")),
    ],
)  # fmt: skip
def test_what_is_done_directly(said, how):
    assert tuning.understood(said) == how


@pytest.mark.parametrize(
    "said, page",
    [
        ("I want to change my wallpaper", "personalization-background"), ("change the wallpaper", "personalization-background"), ("change le fond d'écran", "personalization-background"), ("make Brave my default browser", "defaultapps"), ("I want to change my default browser", "defaultapps"),
        ("make everything on the screen bigger", "display"), ("change the screen resolution", "display"), ("set the screen to 1440p", "display"), ("set the refresh rate to 144 hz", "display-advanced"), ("use two screens", "display"),
        ("my screen is too yellow", "nightlight"), ("add a bluetooth device", "bluetooth"), ("connect my headphones", "bluetooth"), ("rename this PC", "about"), ("free up some space", "storagesense"), ("what's using my disk", "storagesense"),
        ("stop programs from starting with Windows", "startupapps"), ("uninstall a program", "appsfeatures"), ("check for updates", "windowsupdate"), ("pause updates", "windowsupdate"), ("change the time zone", "dateandtime"), ("add French keyboard", "regionlanguage"),
        ("change my password", "signinoptions"), ("add a printer", "printers"), ("move the taskbar to the left", "taskbar"), ("open the privacy settings", "privacy"), ("where can I change the language", "regionlanguage"), ("how do I change the lock screen", "lockscreen"),
    ],
)  # fmt: skip
def test_the_right_page(said, page):
    assert tuning.understood(said)[:2] == ("page", page)


@pytest.mark.parametrize(
    "said",
    ["put everything in capitals", "put everything in the folder", "make the text bigger", "turn it off", "turn off the music", "make your cursor bigger", "open the time", "what time is it", "change the song", "find my keys", "add a cube", "change the colour of the cube", "switch to Discord", "switch to the next tab", "use the hammer", "stop the timer from ringing", "put the video in full screen", "make it darker", "open Discord",
     "which program is this", "show me the pictures", "change the volume", "set the volume to 30", "turn the volume down", "remove the last word", "move the window to the left", "write change my password", "send the sound file to Sam", "play the sound of rain", "go to sleep", "wake up", "never mind", "find a hotel with parking"],
)  # fmt: skip
def test_what_is_not_a_setting(said):
    assert tuning.understood(said) is None


# ------------------------------------------------------------- made-up Windows


@pytest.fixture
def windows(monkeypatch):
    kept = {"theme": {"AppsUseLightTheme": 1, "SystemUsesLightTheme": 0}, "run is on": {}, "folder is on": {}, "pointer": {}}
    spi = {"mouse": 10, "wheel": 3}
    monkeypatch.setattr(tuning, "_value", lambda place, name, default=None: kept[place].get(name, default))
    monkeypatch.setattr(tuning, "_store", lambda place, **v: kept[place].update(v))
    monkeypatch.setattr(tuning, "_tell_windows", lambda what="": None)
    monkeypatch.setattr(tuning, "_refresh_folders", lambda: None)
    shown = {"extensions": False, "hidden": False}

    def shell(what, show=None):
        shown[what] = shown[what] if show is None else show
        return shown[what]

    monkeypatch.setattr(tuning, "_shell", shell)

    def ask(what, value=None):
        if value is not None:
            spi[what] = value
        return spi[what]

    monkeypatch.setattr(tuning, "_spi", ask)
    return SimpleNamespace(kept=kept, spi=spi, shown=shown)


def test_each_change_is_read_back_and_can_be_taken_back(windows):
    assert "dark now" in tuning.theme("dark") and windows.kept["theme"] == {"AppsUseLightTheme": 0, "SystemUsesLightTheme": 0}
    files._done.pop().back()
    assert windows.kept["theme"] == {"AppsUseLightTheme": 1, "SystemUsesLightTheme": 0}  # each as it was, not both light
    assert "13 of 20. It was 10" in tuning.mouse(3, "") and "already" not in tuning.mouse(6, "")
    files._done.pop().back()
    assert windows.spi["mouse"] == 13
    tuning.mouse(0, "20")
    assert "as fast as Windows allows" in tuning.mouse(3, "")
    assert "shown now" in tuning.explorer("extensions", True) and "already shown" in tuning.explorer("extensions", True)
    files._done.pop().back()
    assert windows.shown == {"extensions": False, "hidden": False}


def test_a_change_windows_refuses_is_said(windows, monkeypatch):
    monkeypatch.setattr(tuning, "_store", lambda place, **v: None)
    with pytest.raises(InstantError, match="did not take"):
        tuning.theme("dark")
    monkeypatch.setattr(tuning, "_spi", lambda what, value=None: 10)
    with pytest.raises(InstantError, match="stayed at 10"):
        tuning.mouse(3, "")


def test_what_starts_with_windows(windows, monkeypatch):
    rows = [("Discord", "run is on"), ("Steam", "run is on"), ("Riot Vanguard", "")]
    monkeypatch.setattr(tuning, "_starting", lambda: [(n, p, not (p and windows.kept[p].get(n, b"\x02")[0] & 1)) for n, p in rows])
    assert "Discord no longer starts" in tuning.start_with("this cord", False)  # as the recogniser may write it
    assert "Steam no longer starts with Windows" in tuning.start_with("steam", False) and windows.kept["run is on"]["Steam"][0] == 3
    assert "Turned off: " in tuning.starts() and "already" in tuning.start_with("Steam", False)
    files._done.pop().back()
    assert windows.kept["run is on"]["Steam"][0] == 2
    with pytest.raises(InstantError, match="administrator"):
        tuning.start_with("Riot Vanguard", False)
    with pytest.raises(InstantError, match="not in the list"):
        tuning.start_with("banana", False)


DEVICES = [{"id": str(i), "name": n, "default": i == 2, "calls": i == 2} for i, n in enumerate(("CABLE Input (VB-Audio Virtual Cable)", "Casque Razer (7.1 Surround Sound)", "Haut-parleurs (Realtek(R) Audio)", "Haut-parleurs (Steam Streaming Speakers)", "Headphones (WH-1000XM4)"))]


@pytest.fixture
def sound(monkeypatch):
    calls = []

    async def control(*args):
        calls.append(args)
        return {"ok": True, "devices": DEVICES} if args[-1] == "list" else {"ok": True}

    monkeypatch.setattr(everyday, "control", control)
    return calls


@waits
async def test_sound_goes_to_the_device_that_is_named(sound):
    assert "WH-1000XM4" in await tuning.device(None, "out", "headphones") and sound[-1] == ("device", "out", "use", "4")
    assert files._done
    assert "already" in await tuning.device(None, "out", "speakers") and sound[-1][-1] == "list"  # Realtek, not Steam's
    with pytest.raises(InstantError, match="don't find “toaster”"):
        await tuning.device(None, "out", "toaster")


@waits
async def test_a_device_that_is_only_a_program_is_asked_about(sound):
    with pytest.raises(Question) as q:
        await tuning.device(None, "out", "the razer")
    assert "not a real device" in q.value.text and all(a[2] == "list" for a in sound)
    await q.value.answer("yes")(None)
    assert sound[-1] == ("device", "out", "use", "1")


class Page:
    """A page that slides in, with its switch under the edge until scrolled."""

    def __init__(self, on=True, low=0, works=True):
        self.on, self.low, self.works, self.slide, self.lines = on, low, works, 3, []

    async def look(self, session=None):
        self.slide = max(0, self.slide - 1)
        y = 500 + self.low + self.slide * 40
        self.now = y
        return [{"role": "window", "title": "Settings", "x": 0, "y": 0, "w": 1000, "h": 720}, {"role": "row", "title": "Game Mode", "x": 1, "y": 1, "w": 9, "h": 9}, {"role": "button", "title": "Game Mode", "value": "on" if self.on else "off", "x": 300, "y": y, "w": 44, "h": 20}]

    async def raw(self, lines):
        real(lines)
        self.lines += lines
        if lines[0].startswith("scroll"):
            self.low = max(0, self.low - 300)

    async def click(self, session, b, e, across=0.5):
        self.lines.append(f"click {e['y']}")
        if self.works and e["y"] == 500 + self.low and e["y"] + 20 <= 720 and not self.slide:
            self.on = not self.on


@pytest.fixture
def page(monkeypatch):
    def make(**k):
        p = Page(**k)
        monkeypatch.setattr(onscreen, "look", p.look)
        monkeypatch.setattr(player, "_click", p.click)
        monkeypatch.setattr(pc, "_start", lambda uri: p.lines.append(uri))
        return p

    return make


@waits
async def test_a_switch_is_pressed_once_the_page_stands_still(page):
    p = page()
    assert await tuning.switch(None, p, "gaming-gamemode", "game mode", False) == "Game mode is off." and not p.on
    assert p.lines == ["ms-settings:gaming-gamemode", "click 500"]
    assert await tuning.switch(None, p, "gaming-gamemode", "game mode", False) == "Game mode is already off." and not p.on


@waits
async def test_a_switch_under_the_edge_is_brought_up_first(page):
    p = page(low=210)
    assert await tuning.switch(None, p, "gaming-gamemode", "game mode", False) == "Game mode is off."
    assert [line.split()[0] for line in p.lines[1:]] == ["scroll", "click"]


@waits
async def test_a_switch_that_does_not_change_is_not_said_to_have(page):
    with pytest.raises(InstantError, match="did not change"):
        await tuning.switch(None, page(works=False), "gaming-gamemode", "game mode", False)


@waits
async def test_forgetting_the_clipboard_is_asked_first(monkeypatch):
    monkeypatch.setattr(tuning.sys, "platform", "win32")
    monkeypatch.setattr(windows_tasks, "check", lambda s: None)

    async def aim(*a, **k):
        pass

    monkeypatch.setattr(windows_tasks, "aim", aim)
    with pytest.raises(Question, match="forgets what you copied"):
        await tuning.run(SimpleNamespace(mode="drive"), None, Intent("tuning", keys=("switch", "clipboard", "the clipboard history", False)))


def test_undo_in_a_folder_is_never_a_blind_key():
    said = files.match("undo", "File Explorer")
    assert said.keys[:2] == ("file", "nothing to undo") and files.match("undo", "Brave") is None
    files._did("renamed a file", lambda: None, [])
    assert files.match("undo", "File Explorer").keys[:2] == ("file", "undo")
