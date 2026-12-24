//! What pasting decides, apart from Windows itself: which text is pasted
//! rather than typed, where, and which clipboard formats are put back.

use freefall_client_core::plan::PlannedEvent;

/// Shorter text is typed: at 15 ms a character it takes no longer.
pub const SHORTEST: usize = 30;

/// Consoles run what is pasted line by line, and take Ctrl+V as they please.
const CONSOLES: [&str; 6] = [
    "ConsoleWindowClass",
    "CASCADIA_HOSTING_WINDOW_CLASS",
    "mintty",
    "PuTTY",
    "VirtualConsoleClass",
    "Alacritty",
];

/// The text to paste, when typing it is all these events do: long, or with
/// line breaks inside (typed, each one presses Return, which sends a message
/// in a chat).
pub fn worth(events: &[PlannedEvent], class: &str) -> Option<String> {
    let [PlannedEvent::Unicode { text }] = events else {
        return None;
    };
    let text = text.replace("\r\n", "\n");
    let printable = text.chars().all(|c| !c.is_control() || c == '\n');
    let long = text.chars().count() >= SHORTEST || breaks(&text);
    // A last line break is meant as Return; it stays typed.
    (long && printable && !text.ends_with('\n') && !CONSOLES.contains(&class)).then_some(text)
}

/// Whether typing it would press Return on the way.
pub fn breaks(text: &str) -> bool {
    text.contains('\n')
}

/// The clipboard's own form: CR LF, UTF-16, with the zero at the end.
pub fn units(text: &str) -> Vec<u16> {
    text.replace('\n', "\r\n").encode_utf16().chain([0]).collect()
}

/// Formats whose data is a plain block of memory that another program can
/// put back. Handles to drawings are not; Windows makes the bitmap again
/// from the DIB. What only OLE's first owner can answer for is left out.
pub fn kept(format: u32, name: &str) -> bool {
    match format {
        2 | 3 | 9 | 14 | 0x80..=0x8E | 0x200..=0x3FF => false,
        0 => false,
        _ => !matches!(
            name,
            "DataObject" | "Ole Private Data" | "Link Source" | "Link Source Descriptor"
        ),
    }
}

/// More than this is not copied: the clipboard then stays as it is, and the
/// text is typed.
pub const MOST_BYTES: usize = 96 << 20;

#[cfg(test)]
mod tests {
    use super::*;

    fn typed(text: &str) -> Vec<PlannedEvent> {
        vec![PlannedEvent::Unicode { text: text.into() }]
    }

    #[test]
    fn long_texts_and_line_breaks_are_pasted() {
        let long = "a".repeat(SHORTEST);
        assert_eq!(worth(&typed(&long), "Chrome_WidgetWin_1"), Some(long.clone()));
        assert_eq!(worth(&typed("one\r\ntwo"), "Notepad"), Some("one\ntwo".into()));
        assert_eq!(worth(&typed("short"), "Notepad"), None);
        // Return at the end, a tab, a console, or anything else in the line: typed.
        assert_eq!(worth(&typed(&format!("{long}\n")), "Notepad"), None);
        assert_eq!(worth(&typed(&format!("{long}\t{long}")), "Notepad"), None);
        for console in CONSOLES {
            assert_eq!(worth(&typed(&long), console), None);
        }
        let mut two = typed(&long);
        two.push(PlannedEvent::Sleep { ms: 1 });
        assert_eq!(worth(&two, "Notepad"), None);
        assert_eq!(worth(&[], "Notepad"), None);
    }

    #[test]
    fn the_clipboard_text_ends_with_a_zero() {
        assert_eq!(units("é\n😀"), [0xe9, 13, 10, 0xd83d, 0xde00, 0]);
    }

    #[test]
    fn only_what_can_be_put_back_is_kept() {
        for format in [1, 7, 8, 13, 15, 16, 17] {
            assert!(kept(format, ""), "{format}");
        }
        for format in [0, 2, 3, 9, 14, 0x80, 0x82, 0x8E, 0x200, 0x300, 0x3FF] {
            assert!(!kept(format, ""), "{format}");
        }
        assert!(kept(0xC0A1, "HTML Format"));
        assert!(!kept(0xC009, "DataObject"));
    }
}
