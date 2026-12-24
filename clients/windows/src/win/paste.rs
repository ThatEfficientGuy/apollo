//! Long text goes in at once: through the clipboard, with Ctrl+V, and the
//! clipboard is then as the user left it. Typed letter by letter, 600
//! characters took nine seconds, and a line break sent the message.
//!
//! The text is offered, not handed over (delayed rendering): Windows asks
//! this window for it when the app in front reads it, which tells when the
//! old contents may come back. History and cloud copies are told to look away.

use std::cell::RefCell;
use std::sync::mpsc;
use std::time::{Duration, Instant};

use windows::Win32::Foundation::{GlobalFree, HANDLE, HGLOBAL, HWND, LPARAM, LRESULT, WPARAM};
use windows::Win32::System::DataExchange::{
    CloseClipboard, EmptyClipboard, EnumClipboardFormats, GetClipboardData, GetClipboardFormatNameW, GetClipboardOwner,
    GetOpenClipboardWindow, OpenClipboard, RegisterClipboardFormatW, SetClipboardData,
};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::System::Memory::{GMEM_MOVEABLE, GlobalAlloc, GlobalLock, GlobalSize, GlobalUnlock};
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DefWindowProcW, DestroyWindow, DispatchMessageW, HWND_MESSAGE, MSG, PM_REMOVE, PeekMessageW,
    RegisterClassW, SMTO_ABORTIFHUNG, SendMessageTimeoutW, WINDOW_EX_STYLE, WINDOW_STYLE, WM_NULL, WM_RENDERALLFORMATS,
    WM_RENDERFORMAT, WNDCLASSW,
};
use windows::core::{PCWSTR, w};

use super::probe;
use crate::clip;

const UNICODETEXT: u32 = 13;
/// How long the app in front has to ask for the text.
const ASKED_WITHIN: Duration = Duration::from_millis(1500);
/// Some read it more than once, in a row; Windows answers those itself.
const READS_ON: Duration = Duration::from_millis(120);
/// How soon Windows' own clipboard history looks at what is new.
const LOOKS_WITHIN: Duration = Duration::from_millis(40);
/// A window that answers and did not read by then got the keys while the
/// clipboard was not free.
const NOT_HEARD: Duration = Duration::from_millis(280);

/// Why nothing was pasted.
#[derive(Debug, PartialEq, Eq)]
pub enum Failed {
    /// The clipboard was not free, or holds what cannot be put back: nothing was sent.
    NotTried,
    /// Ctrl+V was pressed and the app did not ask for the text.
    NotTaken,
    /// Ctrl+V could not be sent.
    Keys(String),
}

/// A text, when it was first asked for, and whether a service of Windows did.
type Offer = (Vec<u16>, Option<(Instant, bool)>);

thread_local! {
    /// The text on offer.
    static OFFER: RefCell<Offer> = const { RefCell::new((Vec::new(), None)) };
}

/// A block of memory for the clipboard, which owns it once it is set.
fn block(bytes: &[u8]) -> Option<HGLOBAL> {
    // SAFETY: allocated with that size, locked while it is written.
    unsafe {
        let h = GlobalAlloc(GMEM_MOVEABLE, bytes.len().max(1)).ok()?;
        let to = GlobalLock(h) as *mut u8;
        if to.is_null() {
            let _ = GlobalFree(Some(h));
            return None;
        }
        std::ptr::copy_nonoverlapping(bytes.as_ptr(), to, bytes.len());
        let _ = GlobalUnlock(h);
        Some(h)
    }
}

fn put(format: u32, bytes: &[u8]) -> bool {
    let Some(h) = block(bytes) else { return false };
    // SAFETY: the clipboard is open here, and takes the block when it says so.
    unsafe {
        if SetClipboardData(format, Some(HANDLE(h.0))).is_err() {
            let _ = GlobalFree(Some(h));
            return false;
        }
    }
    true
}

fn as_bytes(units: &[u16]) -> Vec<u8> {
    units.iter().flat_map(|u| u.to_le_bytes()).collect()
}

extern "system" fn window(hwnd: HWND, msg: u32, wparam: WPARAM, lparam: LPARAM) -> LRESULT {
    match msg {
        WM_RENDERFORMAT if wparam.0 as u32 == UNICODETEXT => {
            // The clipboard is already open, by the one that asks.
            OFFER.with_borrow_mut(|(text, asked)| {
                if put(UNICODETEXT, &as_bytes(text)) {
                    asked.get_or_insert_with(|| (Instant::now(), read_by_service()));
                }
            });
            LRESULT(0)
        }
        // This window goes away: the old contents are back by then.
        WM_RENDERALLFORMATS => LRESULT(0),
        // SAFETY: the default for a window of this class.
        _ => unsafe { DefWindowProcW(hwnd, msg, wparam, lparam) },
    }
}

/// The clipboard, open. It closes when this goes.
struct Open;

impl Open {
    /// Another program may have it for a moment.
    fn new(owner: HWND) -> Option<Open> {
        for _ in 0..25 {
            // SAFETY: opened for a window of this thread, closed by `drop`.
            if unsafe { OpenClipboard(Some(owner)) }.is_ok() {
                return Some(Open);
            }
            std::thread::sleep(Duration::from_millis(10));
        }
        None
    }
}

impl Drop for Open {
    fn drop(&mut self) {
        // SAFETY: opened by `new`.
        unsafe {
            let _ = CloseClipboard();
        }
    }
}

type Saved = Vec<(u32, Vec<u8>)>;

fn name_of(format: u32) -> String {
    let mut name = [0u16; 128];
    // SAFETY: writes at most the buffer's length; 0 for the standard formats.
    let n = unsafe { GetClipboardFormatNameW(format, &mut name) }.max(0) as usize;
    String::from_utf16_lossy(&name[..n])
}

/// Everything on it that can be put back; None when that is too much.
fn saved() -> Option<Saved> {
    let (mut out, mut total, mut format) = (Vec::new(), 0usize, 0u32);
    loop {
        // SAFETY: the clipboard is open. 0 ends the list.
        format = unsafe { EnumClipboardFormats(format) };
        if format == 0 {
            return Some(out);
        }
        if !clip::kept(format, &name_of(format)) {
            continue;
        }
        // SAFETY: a block the clipboard owns, read while the clipboard is open.
        unsafe {
            let Ok(h) = GetClipboardData(format) else { continue };
            let h = HGLOBAL(h.0);
            let size = GlobalSize(h);
            total += size;
            if total > clip::MOST_BYTES {
                return None;
            }
            let from = GlobalLock(h) as *const u8;
            if from.is_null() {
                continue;
            }
            out.push((format, std::slice::from_raw_parts(from, size).to_vec()));
            let _ = GlobalUnlock(h);
        }
    }
}

fn pump() {
    let mut msg = MSG::default();
    // SAFETY: this thread's own queue.
    unsafe {
        while PeekMessageW(&mut msg, None, 0, 0, PM_REMOVE).as_bool() {
            DispatchMessageW(&msg);
        }
    }
}

fn offer(owner: HWND, text: &str) -> Option<Saved> {
    let _open = Open::new(owner)?;
    let before = saved()?;
    OFFER.set((clip::units(text), None));
    // SAFETY: the clipboard is open for `owner`, which answers WM_RENDERFORMAT.
    unsafe {
        EmptyClipboard().ok()?;
        for (name, value) in [
            (w!("ExcludeClipboardContentFromMonitorProcessing"), 0u32),
            (w!("CanIncludeInClipboardHistory"), 0),
            (w!("CanUploadToCloudClipboard"), 0),
        ] {
            let format = RegisterClipboardFormatW(name);
            if format != 0 {
                put(format, &value.to_le_bytes());
            }
        }
        // No data yet: this is the offer. It answers with an empty handle,
        // which reads as an error here although it is none.
        let _ = SetClipboardData(UNICODETEXT, None);
    }
    Some(before)
}

/// The old contents again, unless somebody copied something meanwhile.
fn give_back(owner: HWND, before: &Saved) {
    // SAFETY: a plain query.
    if unsafe { GetClipboardOwner() }.ok() != Some(owner) {
        return;
    }
    let Some(_open) = Open::new(owner) else { return };
    // SAFETY: the clipboard is open for `owner`.
    unsafe {
        let _ = EmptyClipboard();
    }
    for (format, bytes) in before {
        put(*format, bytes);
    }
}

fn message_window() -> Option<HWND> {
    // SAFETY: a message-only window of this thread; registering the class
    // again answers with an error that changes nothing.
    unsafe {
        let module = GetModuleHandleW(PCWSTR::null()).ok()?;
        let class = WNDCLASSW {
            lpfnWndProc: Some(window),
            hInstance: module.into(),
            lpszClassName: w!("FreefallPaste"),
            ..Default::default()
        };
        RegisterClassW(&class);
        CreateWindowExW(
            WINDOW_EX_STYLE(0),
            w!("FreefallPaste"),
            w!(""),
            WINDOW_STYLE(0),
            0,
            0,
            0,
            0,
            Some(HWND_MESSAGE),
            None,
            Some(module.into()),
            None,
        )
        .ok()
    }
}

/// Somebody has the clipboard open at this moment.
fn in_use() -> bool {
    // SAFETY: a plain query; none is an error here.
    unsafe { GetOpenClipboardWindow() }.is_ok_and(|h| !h.is_invalid())
}

/// The program that has the clipboard open is a service of Windows: its
/// clipboard history looks at everything that is copied.
fn read_by_service() -> bool {
    // SAFETY: a plain query; none is an error here.
    let Ok(h) = (unsafe { GetOpenClipboardWindow() }) else {
        return false;
    };
    probe::image_path(probe::pid_of(h)).is_some_and(|p| p.to_ascii_lowercase().ends_with("\\svchost.exe"))
}

/// The window in front answers, and takes a key press where it gets it. A
/// browser hands it on to its page, which may be slower: there it tries again
/// by itself when the clipboard is not free.
fn takes_keys_at_once() -> bool {
    let front = probe::front();
    let class = probe::class_name(front);
    if front.is_invalid() || class.starts_with("Chrome_") || class.starts_with("Mozilla") {
        return false;
    }
    // SAFETY: an empty message with a time limit.
    unsafe { SendMessageTimeoutW(front, WM_NULL, WPARAM(0), LPARAM(0), SMTO_ABORTIFHUNG, 120, None).0 != 0 }
}

/// On offer again: a service took the text, and the next one to read it
/// would not be noticed.
fn offer_again(owner: HWND) {
    if let Some(_open) = Open::new(owner) {
        OFFER.with_borrow_mut(|(_, asked)| *asked = None);
        // SAFETY: open for its owner; the empty handle reads as an error.
        unsafe {
            let _ = SetClipboardData(UNICODETEXT, None);
        }
    }
}

/// Paste `text` into the window in front: `keys` presses Ctrl+V. Returns
/// once the app has the text and the clipboard is as it was.
pub fn paste(text: &str, keys: &mut dyn FnMut() -> Result<(), String>) -> Result<(), Failed> {
    // The worker asks for the keys; the answer is when they went out.
    let (ask, asked) = mpsc::channel::<()>();
    let (pressed, press) = mpsc::channel::<Option<Instant>>();
    let text = text.to_string();
    // A thread of its own: the window has to answer while the keys go out.
    let worker = std::thread::spawn(move || {
        let owner = message_window()?;
        let before = offer(owner, &text);
        let taken = before.is_some().then(|| wait_taken(owner, &ask, &press));
        if let Some(before) = &before {
            give_back(owner, before);
        }
        // SAFETY: made by this thread.
        unsafe {
            let _ = DestroyWindow(owner);
        }
        taken
    });
    let mut refused = None;
    while asked.recv().is_ok() {
        let at = Instant::now();
        refused = keys().err();
        if pressed.send(refused.is_none().then_some(at)).is_err() || refused.is_some() {
            break;
        }
    }
    let taken = worker.join().unwrap_or(None);
    match (refused, taken) {
        (Some(e), _) => Err(Failed::Keys(e)),
        (None, None) => Err(Failed::NotTried),
        (None, Some(true)) => Ok(()),
        (None, Some(false)) => Err(Failed::NotTaken),
    }
}

/// Ctrl+V, and whether the app in front then read the text.
fn wait_taken(owner: HWND, ask: &mpsc::Sender<()>, press: &mpsc::Receiver<Option<Instant>>) -> bool {
    // Windows' clipboard history looks first. While it has the clipboard open
    // a paste does nothing at all: one in ten sentences was lost.
    let (start, mut looked) = (Instant::now(), false);
    while start.elapsed() < LOOKS_WITHIN && !(looked && !in_use()) || in_use() && start.elapsed() < ASKED_WITHIN / 3 {
        pump();
        looked |= in_use();
        std::thread::sleep(Duration::from_millis(1));
    }
    if OFFER.with_borrow(|(_, asked)| asked.is_some()) {
        offer_again(owner);
    }
    let (mut sent, mut presses, mut offers) = (None, 0, 0);
    let _ = ask.send(());
    let start = Instant::now();
    while start.elapsed() < ASKED_WITHIN {
        pump();
        if sent.is_none() {
            match press.try_recv() {
                Ok(Some(at)) => {
                    sent = Some(at);
                    presses += 1;
                }
                Ok(None) | Err(mpsc::TryRecvError::Disconnected) => return false,
                Err(mpsc::TryRecvError::Empty) => {}
            }
        }
        match (OFFER.with_borrow(|(_, asked)| *asked), sent) {
            (Some((_, true)), _) if offers < 3 => {
                offers += 1;
                offer_again(owner);
            }
            (Some((at, _)), Some(sent)) if at >= sent && at.elapsed() >= READS_ON => return true,
            (Some((at, _)), Some(sent)) if at < sent && sent.elapsed() >= Duration::from_millis(600) => return true,
            (None, Some(at)) if presses < 3 && at.elapsed() >= NOT_HEARD && !in_use() && takes_keys_at_once() => {
                pump();
                if OFFER.with_borrow(|(_, asked)| asked.is_none()) {
                    sent = None;
                    let _ = ask.send(());
                }
            }
            _ => {}
        }
        std::thread::sleep(Duration::from_millis(3));
    }
    false
}
