//! What the user does while teaching Freefall, in words: "Click “Mute”" in
//! Discord, "Press control+s". Pure; `win::teach` watches the real input.
//!
//! Plain typing is never read key by key: only the value of an ordinary text
//! field is, once the user leaves it, and never a password field's.

use freefall_client_core::protocol::brain::TeachStep;

/// Longest text of a field that is worth typing again.
pub const MAX_TEXT: usize = 160;

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct Mods {
    pub ctrl: bool,
    pub alt: bool,
    pub shift: bool,
    pub win: bool,
}

/// What a key pressed while teaching means.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Key {
    /// A modifier on its own, or one of Freefall's own keys.
    Nothing,
    /// It writes: the field is read afterwards.
    Typing,
    /// A shortcut or a key with a name, as the brain writes it.
    Named(String),
}

pub fn key(vk: u32, mods: Mods) -> Key {
    let named = match vk {
        0x0D => "enter",
        0x09 => "tab",
        0x1B => "escape",
        0x2E => "delete",
        0x21 => "pageup",
        0x22 => "pagedown",
        0x23 => "end",
        0x24 => "home",
        0x25 => "left",
        0x26 => "up",
        0x27 => "right",
        0x28 => "down",
        _ => "",
    };
    let letter = match vk {
        0x30..=0x39 | 0x41..=0x5A => char::from_u32(vk).map(|c| c.to_ascii_lowercase().to_string()),
        0x70..=0x7B => Some(format!("f{}", vk - 0x6F)),
        _ => None,
    };
    // Shift, Ctrl, Alt, the Windows keys, Caps Lock.
    if matches!(vk, 0x10..=0x12 | 0x14 | 0x5B | 0x5C | 0xA0..=0xA5) {
        return Key::Nothing;
    }
    // Ctrl and Alt together are AltGr: a character.
    let chord = mods.win || (mods.ctrl != mods.alt);
    let base = if named.is_empty() {
        letter.clone()
    } else {
        Some(named.to_string())
    };
    if chord {
        // Ctrl+Space and Alt+Space are Freefall's own.
        let Some(base) = base else { return Key::Nothing };
        let mut out = String::new();
        for (on, name) in [
            (mods.win, "win+"),
            (mods.ctrl, "control+"),
            (mods.alt, "alt+"),
            (mods.shift, "shift+"),
        ] {
            if on {
                out.push_str(name);
            }
        }
        return Key::Named(out + &base);
    }
    match vk {
        // Moving inside a text is part of writing it.
        0x23..=0x28 | 0x2E => Key::Typing,
        _ if !named.is_empty() => Key::Named(named.into()),
        0x70..=0x7B => Key::Named(letter.unwrap_or_default()),
        _ => Key::Typing,
    }
}

/// One control on the way up from the point: (role, name).
pub type Spot = (String, String);

/// What the user would call what they clicked: the nearest thing one can
/// press that has a name, else the nearest name of all.
pub fn called(up: &[Spot]) -> Option<Spot> {
    let named = |s: &&Spot| {
        let n = s.1.trim();
        !n.is_empty() && n.chars().count() <= 80 && n.chars().any(char::is_alphanumeric)
    };
    let press = |s: &&Spot| {
        matches!(
            s.0.as_str(),
            "button" | "link" | "tab" | "menuitem" | "row" | "checkbox" | "radio" | "combobox" | "cell" | "field"
        )
    };
    up.iter()
        .take(5)
        .filter(named)
        .find(press)
        .or_else(|| {
            up.iter()
                .take(2)
                .filter(named)
                .find(|s| !matches!(s.0.as_str(), "window" | "document"))
        })
        .cloned()
}

/// A field's text, when typing it again makes sense.
pub fn typed(before: &str, now: &str) -> Option<String> {
    let text = now.trim();
    let one = !text.is_empty() && text != before.trim() && text.chars().count() <= MAX_TEXT;
    (one && !text.chars().any(char::is_control)).then(|| text.to_string())
}

pub fn step(kind: &str, name: &str, app: &str) -> TeachStep {
    TeachStep {
        kind: kind.into(),
        name: name.chars().take(MAX_TEXT).collect(),
        app: app.chars().take(60).collect(),
        x: None,
        y: None,
    }
}

/// A click, with its place: a button that has no name is looked at by the brain.
pub fn click(kind: &str, name: &str, app: &str, x: i32, y: i32) -> TeachStep {
    TeachStep {
        x: Some(x),
        y: Some(y),
        ..step(kind, name, app)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const CTRL: Mods = Mods {
        ctrl: true,
        alt: false,
        shift: false,
        win: false,
    };

    #[test]
    fn shortcuts_have_names_and_writing_has_none() {
        assert_eq!(key(0x53, CTRL), Key::Named("control+s".into()));
        let both = Mods { shift: true, ..CTRL };
        assert_eq!(key(0x4D, both), Key::Named("control+shift+m".into()));
        assert_eq!(key(0x0D, Mods::default()), Key::Named("enter".into()));
        assert_eq!(key(0x74, Mods::default()), Key::Named("f5".into()));
        for vk in [0x41, 0x20, 0x08, 0x25, 0xBC] {
            assert_eq!(key(vk, Mods::default()), Key::Typing);
        }
        // AltGr+0 is "@" on a French keyboard.
        assert_eq!(key(0x30, Mods { alt: true, ..CTRL }), Key::Typing);
        // The talk key, and a modifier on its own.
        assert_eq!(key(0x20, CTRL), Key::Nothing);
        assert_eq!(key(0xA2, CTRL), Key::Nothing);
    }

    #[test]
    fn a_click_on_a_buttons_text_is_the_button() {
        let s = |r: &str, n: &str| (r.to_string(), n.to_string());
        let up = [
            s("image", ""),
            s("group", ""),
            s("button", "Mute"),
            s("window", "Discord"),
        ];
        assert_eq!(called(&up), Some(s("button", "Mute")));
        assert_eq!(
            called(&[s("text", "Quiet Corner"), s("group", ""), s("window", "Discord")]),
            Some(s("text", "Quiet Corner"))
        );
        assert_eq!(called(&[s("document", "A page"), s("window", "Brave")]), None);
        assert_eq!(called(&[s("button", "\u{e8bb}"), s("window", "x")]), None);
    }

    #[test]
    fn only_new_short_text_is_typed_again() {
        assert_eq!(typed("", " hello ").as_deref(), Some("hello"));
        assert_eq!(typed("hello", "hello"), None);
        assert_eq!(typed("", "two\nlines"), None);
        assert_eq!(typed("", &"x".repeat(400)), None);
    }
}
