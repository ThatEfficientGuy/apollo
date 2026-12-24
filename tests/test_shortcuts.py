"""Shortcuts that GlazeWM takes before the program in front (server/shortcuts.py)."""

import pytest

from freefall.server import shortcuts, windows_tasks

CONFIG = """
general:
  toggle_workspace_on_refocus: false
binding_modes:
  - name: 'resize'
    keybindings:
      - commands: ['resize --width -2%']
        bindings: ['h', 'left']
keybindings:
  # - commands: ['nothing']
  #   bindings: ['alt+z']
  - commands: ['focus --direction left']
    bindings: ['alt+h', 'alt+left']
  - commands: ['focus --direction right']
    bindings:
      - 'alt+l'
      - 'alt+right'
  - commands: ['close']   # shuts it
    bindings: ['alt+shift+q']
  - commands: ['toggle-floating']
    bindings: ['ctrl+alt+1', 'lwin+enter']
"""


@pytest.fixture
def glaze(monkeypatch, tmp_path):
    (tmp_path / "config.yaml").write_text(CONFIG, encoding="utf-8")
    monkeypatch.setenv("GLAZEWM_CONFIG_PATH", str(tmp_path / "config.yaml"))
    monkeypatch.setattr(windows_tasks, "tiles", lambda: True)


def test_what_a_config_takes():
    assert shortcuts.parse(CONFIG) == {
        frozenset(s.split("+")) for s in ("option+h", "option+left", "option+l", "option+right", "option+shift+q", "control+option+1", "cmd+return")
    }


@pytest.mark.parametrize(
    "keys, line, sent",
    [
        (("option", "left"), "press option+left", "press browserback"),
        (("alt", "right"), "press alt+right", "press browserforward"),
        (("control", "f"), "press control+f", "press control+f"),
        (("option", "z"), "press option+z", "press option+z"),
        (("left",), "press left", "press left"),
    ],
)
def test_back_and_forward_have_keys_of_their_own(glaze, keys, line, sent):
    assert shortcuts.instead(keys, line, "go back") == (sent, "")


def test_the_others_are_refused_and_say_why(glaze):
    line, why = shortcuts.instead(("option", "shift", "q"), "press option+shift+q", "what's next")
    assert why.startswith("Alt+Shift+Q belongs to the window manager")
    # They named it: it is their window manager they mean.
    assert shortcuts.instead(("option", "shift", "q"), "press option+shift+q", "press alt shift Q")[1] == ""


def test_an_older_app_without_the_key(glaze):
    assert "window manager" in shortcuts.instead(("option", "left"), "press option+left", "go back", back=False)[1]


def test_without_a_window_manager_nothing_changes(monkeypatch):
    monkeypatch.setattr(windows_tasks, "tiles", lambda: False)
    assert shortcuts.instead(("option", "left"), "press option+left") == ("press option+left", "")
