//! The text where the keyboard is: read whole, with what is selected in it,
//! and a piece of it selected, from one phrase to another. Through Windows'
//! own text interface, which Notepad, WordPad, Word, browsers and the
//! programs built like one all have. A password is never read.
//!
//! The brain finds the piece ("the second paragraph") in the text it got from
//! `state`, and gets back what is really selected: it changes nothing before
//! that is what it meant.

use std::time::Duration;

use serde_json::{Value, json};
use windows::Win32::Foundation::{HWND, LPARAM, WPARAM};
use windows::Win32::System::Com::{CLSCTX_INPROC_SERVER, CoCreateInstance};
use windows::Win32::System::Variant::VARIANT;
use windows::Win32::UI::Accessibility::{
    CUIAutomation, IUIAutomation, IUIAutomationElement, IUIAutomationTextPattern, IUIAutomationTextRange,
    IUIAutomationValuePattern, TextPatternRangeEndpoint_End, TextPatternRangeEndpoint_Start, TextUnit_Character,
    TreeScope_Descendants, UIA_ControlTypePropertyId, UIA_DocumentControlTypeId, UIA_FontWeightAttributeId,
    UIA_IsItalicAttributeId, UIA_IsOffscreenPropertyId, UIA_TEXTATTRIBUTE_ID, UIA_TextPatternId,
    UIA_UnderlineStyleAttributeId, UIA_ValuePatternId,
};
use windows::Win32::UI::WindowsAndMessaging::{
    ES_PASSWORD, GUI_INMENUMODE, GUITHREADINFO, GWL_STYLE, GetForegroundWindow, GetGUIThreadInfo, GetWindowLongW,
    GetWindowThreadProcessId, PostMessageW, SMTO_ABORTIFHUNG, SendMessageTimeoutW, WM_CANCELMODE, WM_GETTEXT,
    WM_GETTEXTLENGTH, WS_HSCROLL,
};
use windows::core::BSTR;

use super::probe;

// What a plain text box answers to (WinUser.h).
const EM_GETSEL: u32 = 0x00B0;
const EM_SETSEL: u32 = 0x00B1;
const EM_SCROLLCARET: u32 = 0x00B7;
/// How many bytes the text of Notepad++'s box has (Scintilla.h).
const SCI_GETLENGTH: u32 = 2006;

/// A whole book fits; more than this is no text a person reads or works on.
const MOST: i32 = 2_000_000;

enum Piece<'a> {
    /// From the nth `from` to the end of the nth `to`.
    Words(&'a str, usize, &'a str, usize),
    /// From one character to another, for a text that cannot be searched.
    At(i32, i32),
}

/// A menu left open has the keyboard, and the text below it cannot be found.
/// Only a program's own menus: what is a window of its own is left alone.
fn close_menu() {
    // SAFETY: plain queries; WM_CANCELMODE only ends the menu, nothing is chosen.
    unsafe {
        let thread = GetWindowThreadProcessId(GetForegroundWindow(), None);
        for _ in 0..12 {
            let mut gui = GUITHREADINFO {
                cbSize: size_of::<GUITHREADINFO>() as u32,
                ..Default::default()
            };
            if thread == 0
                || GetGUIThreadInfo(thread, &mut gui).is_err()
                || (gui.flags & GUI_INMENUMODE).0 == 0
                || gui.hwndMenuOwner.is_invalid()
            {
                return;
            }
            let _ = PostMessageW(Some(gui.hwndMenuOwner), WM_CANCELMODE, WPARAM(0), LPARAM(0));
            std::thread::sleep(Duration::from_millis(25));
        }
    }
}

pub fn run(args: &[&str]) -> Result<Value, String> {
    // "page ...": the page or document of the window in front, wherever the
    // keyboard is in it.
    let (place, args): (fn() -> Found, _) = match args {
        ["page", rest @ ..] => (page, rest),
        _ => (here, args),
    };
    close_menu();
    match args {
        ["state"] => state(place),
        ["select", from, nth_from, to, nth_to, part] => match (nth_from.parse(), nth_to.parse()) {
            (Ok(a), Ok(b)) => select(place, &Piece::Words(from, a, to, b), part),
            _ => Err("unknown_request".into()),
        },
        ["at", start, end, part] => match (start.parse(), end.parse()) {
            (Ok(a), Ok(b)) => select(place, &Piece::At(a, b), part),
            _ => Err("unknown_request".into()),
        },
        _ => Err("unknown_request".into()),
    }
}

/// Where a text can be read and marked: through Windows' text interface, or
/// in a plain text box (Notepad), which has none and answers messages.
enum Text {
    Range(IUIAutomationTextPattern),
    Box(HWND, Count),
}

/// What a box counts its places in: most in the units of Windows' own text,
/// Notepad++'s in the bytes of the file.
#[derive(Clone, Copy, PartialEq)]
enum Count {
    Utf16,
    Utf8,
    Bytes,
}

impl Count {
    /// The place in the box for a place in `all`.
    fn place(self, all: &[u16], at: usize) -> usize {
        match self {
            Count::Utf8 => String::from_utf16_lossy(&all[..at.min(all.len())]).len(),
            _ => at,
        }
    }

    /// And the other way round.
    fn unit(self, all: &[u16], place: usize) -> usize {
        if self != Count::Utf8 {
            return place;
        }
        let (mut bytes, mut units) = (0, 0);
        for c in char::decode_utf16(all.iter().copied()) {
            if bytes >= place {
                break;
            }
            let c = c.unwrap_or(char::REPLACEMENT_CHARACTER);
            (bytes, units) = (bytes + c.len_utf8(), units + c.len_utf16());
        }
        units
    }
}

/// How the box of an editor counts: told by how long it says its text is.
fn counted(h: HWND) -> Count {
    let all = box_text(h);
    match tell(h, SCI_GETLENGTH, 0, 0) {
        Some(n) if n != all.len() && n == String::from_utf16_lossy(&all).len() => Count::Utf8,
        _ => Count::Bytes,
    }
}

fn tell(h: HWND, message: u32, w: usize, l: isize) -> Option<usize> {
    let mut told = 0usize;
    // SAFETY: a program that hangs is given up after half a second.
    let done = unsafe {
        SendMessageTimeoutW(
            h,
            message,
            WPARAM(w),
            LPARAM(l),
            SMTO_ABORTIFHUNG,
            500,
            Some(&mut told as *mut usize as _),
        )
    };
    (done.0 != 0).then_some(told)
}

/// The text of a plain box, in the units it counts in (UTF-16).
fn box_text(h: HWND) -> Vec<u16> {
    let long = tell(h, WM_GETTEXTLENGTH, 0, 0).unwrap_or(0).min(MOST as usize);
    let mut buffer = vec![0u16; long + 1];
    let got = tell(h, WM_GETTEXT, buffer.len(), buffer.as_mut_ptr() as isize).unwrap_or(0);
    buffer.truncate(got.min(long));
    buffer
}

fn box_selected(h: HWND, count: Count, all: &[u16]) -> (usize, usize) {
    // The two places come in one number, which is too small for a long text:
    // Windows fills these two instead.
    let (mut start, mut end) = (0u32, 0u32);
    tell(
        h,
        EM_GETSEL,
        &mut start as *mut u32 as usize,
        &mut end as *mut u32 as isize,
    );
    (count.unit(all, start as usize), count.unit(all, end as usize))
}

type Found = Result<(IUIAutomationElement, Text), String>;

/// The first document of the window in front: a browser's page, whole, also
/// what is out of sight.
fn page() -> Found {
    // SAFETY: COM is started by `control::run`; every call reads.
    unsafe {
        let uia: IUIAutomation =
            CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER).map_err(|_| "no_automation")?;
        let window = uia.ElementFromHandle(GetForegroundWindow()).map_err(|_| "no_window")?;
        let kind = |id: i32| uia.CreatePropertyCondition(UIA_ControlTypePropertyId, &VARIANT::from(id));
        let seen = uia
            .CreatePropertyCondition(UIA_IsOffscreenPropertyId, &VARIANT::from(false))
            .map_err(|_| "no_automation")?;
        let document = kind(UIA_DocumentControlTypeId.0).map_err(|_| "no_automation")?;
        let wanted = uia.CreateAndCondition(&document, &seen).map_err(|_| "no_automation")?;
        // A browser that was not asked before builds its page's tree now.
        for wait in [0, 200, 400] {
            std::thread::sleep(Duration::from_millis(wait));
            if let Ok(e) = window.FindFirst(TreeScope_Descendants, &wanted)
                && let Ok(p) = e.GetCurrentPatternAs::<IUIAutomationTextPattern>(UIA_TextPatternId)
                && p.DocumentRange().is_ok_and(|r| !words(&r).trim().is_empty())
            {
                return Ok((e, Text::Range(p)));
            }
        }
    }
    here()
}

/// What has the keyboard and a text of its own, or lies in one (a page).
fn here() -> Found {
    // SAFETY: COM is started by `control::run`; every call reads.
    unsafe {
        let uia: IUIAutomation =
            CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER).map_err(|_| "no_automation")?;
        let mut e = uia.GetFocusedElement().map_err(|_| "no_focus")?;
        if e.CurrentIsPassword().is_ok_and(|p| p.as_bool()) {
            return Err("password".into());
        }
        let up = uia.ControlViewWalker().map_err(|_| "no_automation")?;
        for _ in 0..16 {
            if let Ok(p) = e.GetCurrentPatternAs::<IUIAutomationTextPattern>(UIA_TextPatternId) {
                return Ok((e, Text::Range(p)));
            }
            let class = e
                .CurrentClassName()
                .map(|c| c.to_string().to_lowercase())
                .unwrap_or_default();
            if matches!(class.as_str(), "edit" | "scintilla")
                && let Ok(h) = e.CurrentNativeWindowHandle()
                && !h.is_invalid()
            {
                if class == "edit" && GetWindowLongW(h, GWL_STYLE) & ES_PASSWORD != 0 {
                    return Err("password".into());
                }
                let count = if class == "edit" { Count::Utf16 } else { counted(h) };
                return Ok((e, Text::Box(h, count)));
            }
            e = up.GetParentElement(&e).map_err(|_| "no_text")?;
        }
    }
    Err("no_text".into())
}

fn words(range: &IUIAutomationTextRange) -> String {
    // SAFETY: reads.
    unsafe { range.GetText(MOST) }
        .map(|t| t.to_string())
        .unwrap_or_default()
}

fn selected(p: &IUIAutomationTextPattern) -> Option<IUIAutomationTextRange> {
    // SAFETY: reads; an empty list has no first.
    unsafe {
        let all = p.GetSelection().ok()?;
        (all.Length().ok()? > 0).then(|| all.GetElement(0).ok()).flatten()
    }
}

/// How the words look: 1 for bold, italic, underlined; 0 for not; nothing
/// when it is mixed or the program does not tell.
fn look(range: &IUIAutomationTextRange) -> Value {
    // SAFETY: reads. A mix comes back as an object, which is no number.
    let of = |id: UIA_TEXTATTRIBUTE_ID| unsafe { range.GetAttributeValue(id) }.ok();
    let bold = of(UIA_FontWeightAttributeId).and_then(|v| i32::try_from(&v).ok());
    let italic = of(UIA_IsItalicAttributeId).and_then(|v| bool::try_from(&v).ok());
    let line = of(UIA_UnderlineStyleAttributeId).and_then(|v| i32::try_from(&v).ok());
    json!({"bold": bold.map(|w| w >= 600), "italic": italic, "underlined": line.map(|l| l != 0)})
}

fn state(place: fn() -> Found) -> Result<Value, String> {
    // The first question wakes a browser: its text is there a moment later.
    let (e, p) = place().or_else(|e| {
        if e != "no_text" {
            return Err(e);
        }
        std::thread::sleep(Duration::from_millis(180));
        place()
    })?;
    let mut wraps = None;
    let (text, now, before) = match &p {
        // SAFETY: reads.
        Text::Range(p) => unsafe {
            let all = p.DocumentRange().map_err(|_| "no_text")?;
            let now = selected(p);
            // How much stands before the selection, counted in the same text.
            let before = now.as_ref().and_then(|now| {
                let head = all.Clone().ok()?;
                head.MoveEndpointByRange(TextPatternRangeEndpoint_End, now, TextPatternRangeEndpoint_Start)
                    .ok()?;
                Some(words(&head).chars().count())
            });
            (words(&all), now.as_ref().map(words).unwrap_or_default(), before)
        },
        Text::Box(h, count) => {
            // A box that wraps its lines has nothing to scroll sideways.
            // SAFETY: reads.
            wraps =
                (*count == Count::Utf16).then(|| unsafe { GetWindowLongW(*h, GWL_STYLE) } as u32 & WS_HSCROLL.0 == 0);
            let all = box_text(*h);
            let (start, end) = box_selected(*h, *count, &all);
            let cut = |a: usize, b: usize| String::from_utf16_lossy(all.get(a..b.min(all.len())).unwrap_or_default());
            (
                String::from_utf16_lossy(&all),
                cut(start, end),
                Some(cut(0, start).chars().count()),
            )
        }
    };
    // SAFETY: reads.
    unsafe {
        let value = e
            .GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
            .ok();
        Ok(json!({
            "text": text,
            "selected": now,
            "before": before,
            "wraps": wraps,
            "name": e.CurrentName().map(|n| n.to_string()).unwrap_or_default(),
            "class": e.CurrentClassName().map(|n| n.to_string()).unwrap_or_default(),
            "kind": e.CurrentControlType().map(|t| t.0).unwrap_or_default(),
            "read_only": value.and_then(|v| v.CurrentIsReadOnly().ok()).map(|r| r.as_bool()),
            "program": probe::image_path(e.CurrentProcessId().unwrap_or_default() as u32)
                .and_then(|p| p.rsplit('\\').next().map(str::to_lowercase)),
        }))
    }
}

/// The `n`th place where `what` stands, counted from 0.
fn nth(all: &IUIAutomationTextRange, what: &str, n: usize) -> Option<IUIAutomationTextRange> {
    if what.is_empty() || n > 20_000 {
        return None;
    }
    // SAFETY: ranges of one text; nothing is changed in it.
    unsafe {
        let rest = all.Clone().ok()?;
        let what = BSTR::from(what);
        for i in 0..=n {
            let found = rest.FindText(&what, false, false).ok()?;
            if i == n {
                return Some(found);
            }
            rest.MoveEndpointByRange(TextPatternRangeEndpoint_Start, &found, TextPatternRangeEndpoint_End)
                .ok()?;
        }
    }
    None
}

/// From one character to another, for a text that cannot be searched.
fn at(all: &IUIAutomationTextRange, start: i32, end: i32) -> Option<IUIAutomationTextRange> {
    // SAFETY: as above.
    unsafe {
        let r = all.Clone().ok()?;
        r.MoveEndpointByRange(TextPatternRangeEndpoint_End, all, TextPatternRangeEndpoint_Start)
            .ok()?;
        r.MoveEndpointByUnit(TextPatternRangeEndpoint_End, TextUnit_Character, end)
            .ok()?;
        r.MoveEndpointByUnit(TextPatternRangeEndpoint_Start, TextUnit_Character, start)
            .ok()?;
        Some(r)
    }
}

fn find(all: &IUIAutomationTextRange, piece: &Piece) -> Option<IUIAutomationTextRange> {
    match *piece {
        Piece::At(start, end) => at(all, start, end),
        Piece::Words(from, n, to, m) => {
            let first = nth(all, from, n)?;
            let last = nth(all, to, m)?;
            // SAFETY: two ranges of the same text.
            unsafe { first.MoveEndpointByRange(TextPatternRangeEndpoint_End, &last, TextPatternRangeEndpoint_End) }
                .ok()?;
            Some(first)
        }
    }
}

/// The same in a plain box: from one place to another, in its own units.
fn find_in(all: &[u16], piece: &Piece) -> Option<(usize, usize)> {
    let nth = |what: &str, n: usize| {
        let what: Vec<u16> = what.encode_utf16().collect();
        let (mut from, mut left) = (0, n);
        while !what.is_empty() && from + what.len() <= all.len() {
            if all[from..from + what.len()] == what[..] {
                if left == 0 {
                    return Some((from, from + what.len()));
                }
                left -= 1;
                from += what.len();
            } else {
                from += 1;
            }
        }
        None
    };
    match *piece {
        Piece::Words(from, n, to, m) => {
            let (start, end) = (nth(from, n)?.0, nth(to, m)?.1);
            (start <= end).then_some((start, end))
        }
        Piece::At(start, end) => {
            // Told in characters: some take two units.
            let units = |n: i32| {
                let text = String::from_utf16_lossy(all);
                text.chars().take(n.max(0) as usize).map(char::len_utf16).sum::<usize>()
            };
            (start <= end).then(|| (units(start), units(end)))
        }
    }
}

/// Selects the piece: "all" of it, or puts the cursor "before" or "after" it.
/// Answers with what Windows says is selected then.
fn select(place: fn() -> Found, piece: &Piece, part: &str) -> Result<Value, String> {
    if !matches!(part, "all" | "before" | "after") {
        return Err("unknown_request".into());
    }
    match place()?.1 {
        Text::Box(h, count) => {
            let all = box_text(h);
            let (start, end) = find_in(&all, piece).ok_or("not_there")?;
            let (from, to) = match part {
                "before" => (start, start),
                "after" => (end, end),
                _ => (start, end),
            };
            tell(h, EM_SETSEL, count.place(&all, from), count.place(&all, to) as isize).ok_or("refused")?;
            tell(h, EM_SCROLLCARET, 0, 0);
            let cut = |a: usize, b: usize| String::from_utf16_lossy(all.get(a..b).unwrap_or_default());
            let (a, b) = box_selected(h, count, &all);
            Ok(json!({"selected": cut(a, b), "meant": cut(start, end)}))
        }
        // SAFETY: the selection is moved, the text stays as it is.
        Text::Range(p) => unsafe {
            let all = p.DocumentRange().map_err(|_| "no_text")?;
            let range = find(&all, piece).ok_or("not_there")?;
            let meant = words(&range);
            let ends = match part {
                "before" => {
                    range.MoveEndpointByRange(TextPatternRangeEndpoint_End, &range, TextPatternRangeEndpoint_Start)
                }
                "after" => {
                    range.MoveEndpointByRange(TextPatternRangeEndpoint_Start, &range, TextPatternRangeEndpoint_End)
                }
                _ => Ok(()),
            };
            ends.and_then(|()| range.Select()).map_err(|_| "refused")?;
            let _ = range.ScrollIntoView(false);
            let mut now = String::new();
            // A browser tells it a moment later.
            for _ in 0..25 {
                now = selected(&p).as_ref().map(words).unwrap_or_default();
                if now == if part == "all" { meant.as_str() } else { "" } {
                    break;
                }
                std::thread::sleep(Duration::from_millis(12));
            }
            Ok(json!({"selected": now, "meant": meant, "look": look(&range)}))
        },
    }
}

#[cfg(test)]
mod tests {
    use super::{Count, Piece, find_in};

    #[test]
    fn places_counted_in_bytes_come_back_as_they_were() {
        let all: Vec<u16> = "été 😀 fin".encode_utf16().collect();
        for (at, bytes) in [(0, 0), (1, 2), (3, 5), (4, 6), (6, 10), (all.len(), 14)] {
            assert_eq!(
                (Count::Utf8.place(&all, at), Count::Utf8.unit(&all, bytes)),
                (bytes, at)
            );
            assert_eq!((Count::Utf16.place(&all, at), Count::Bytes.unit(&all, at)), (at, at));
        }
    }

    #[test]
    fn a_piece_of_a_plain_box_is_found_in_its_own_units() {
        let text: Vec<u16> = "a 😀 cat\r\nand a cat".encode_utf16().collect();
        let cut = |p: Piece| find_in(&text, &p).map(|(a, b)| String::from_utf16_lossy(&text[a..b]));
        assert_eq!(cut(Piece::Words("cat", 0, "cat", 0)).as_deref(), Some("cat"));
        assert_eq!(cut(Piece::Words("and", 0, "cat", 1)).as_deref(), Some("and a cat"));
        assert_eq!(cut(Piece::Words("cat", 2, "cat", 2)), None);
        assert_eq!(
            cut(Piece::Words("cat", 1, "a", 0)),
            None,
            "the end lies before the start"
        );
        // The smiley is one character and two units.
        assert_eq!(cut(Piece::At(2, 3)).as_deref(), Some("😀"));
        assert_eq!(cut(Piece::At(4, 7)).as_deref(), Some("cat"));
        assert_eq!(cut(Piece::At(5, 2)), None);
    }
}
