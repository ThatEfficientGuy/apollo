//! Which text field has the keyboard, for the brain's safety check: without
//! it, every typed line in Drive asked for approval ("the focused element is
//! unknown", 11 times in one user test).
//!
//! Only fields that take text are named. A button, a list, a read-only page, a
//! password field, or anything UI Automation cannot tell is left out, and the
//! brain asks as before. The field's content is never read.
//!
//! It runs on its own thread with short timeouts: a hung app must not delay
//! Esc or the session.

use std::sync::mpsc::{Receiver, Sender, TryRecvError, channel};
use std::time::Duration;

use freefall_client_core::backend::{FocusReport, FocusedField};
use windows::Win32::Foundation::POINT;
use windows::Win32::System::Com::{CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED, CoCreateInstance, CoInitializeEx};
use windows::Win32::UI::Accessibility::{
    CUIAutomation8, IUIAutomation, IUIAutomation2, IUIAutomationElement, IUIAutomationValuePattern,
    UIA_IsDialogPropertyId, UIA_ValuePatternId,
};
use windows::Win32::UI::WindowsAndMessaging::{GetCursorPos, GetForegroundWindow};
use windows::core::Interface;

use super::probe;
use crate::open;
use crate::uia::{self, control};

const TIMEOUT_MS: u32 = 400;
const MAX_PARENTS: usize = 14;

pub struct FocusReader {
    ask: Sender<Option<String>>,
    got: Receiver<FocusReport>,
    busy: bool,
}

impl FocusReader {
    pub fn start() -> FocusReader {
        let (ask, asked) = channel::<Option<String>>();
        let (send, got) = channel();
        // Without the thread nothing is reported and the brain asks.
        let _ = std::thread::Builder::new().name("focus".into()).spawn(move || {
            let Ok(uia) = automation() else { return };
            while let Ok(after) = asked.recv() {
                if send.send(read(&uia, after)).is_err() {
                    return;
                }
                std::thread::sleep(Duration::from_millis(40));
            }
        });
        FocusReader { ask, got, busy: false }
    }

    /// The report asked for earlier, if it is there, and ask for the next one.
    /// `after` is the last command that ran before the next read starts.
    pub fn poll(&mut self, after: Option<&str>) -> Option<FocusReport> {
        let report = match self.got.try_recv() {
            Ok(r) => {
                self.busy = false;
                Some(r)
            }
            Err(TryRecvError::Empty | TryRecvError::Disconnected) => None,
        };
        if !self.busy {
            self.busy = self.ask.send(after.map(str::to_string)).is_ok();
        }
        report
    }
}

pub(super) fn automation() -> windows::core::Result<IUIAutomation> {
    // SAFETY: COM is started on this thread, which owns the client.
    unsafe {
        CoInitializeEx(None, COINIT_MULTITHREADED).ok()?;
        let uia: IUIAutomation2 = CoCreateInstance(&CUIAutomation8, None, CLSCTX_INPROC_SERVER)?;
        uia.SetConnectionTimeout(TIMEOUT_MS)?;
        uia.SetTransactionTimeout(TIMEOUT_MS)?;
        uia.SetAutoSetFocus(false)?;
        uia.cast()
    }
}

fn read(uia: &IUIAutomation, after: Option<String>) -> FocusReport {
    let mut at = POINT::default();
    // SAFETY: plain queries; a null window has pid 0 and names nothing.
    let front = unsafe {
        let _ = GetCursorPos(&mut at);
        GetForegroundWindow()
    };
    let (pid, _) = probe::owner_of(front);
    let field = unsafe { uia.GetFocusedElement() }.ok().and_then(|e| {
        // Another app's element: focus moved between the two questions.
        (unsafe { e.CurrentProcessId() }.ok()? as u32 == pid).then(|| field_of(uia, &e))?
    });
    let same = unsafe { GetForegroundWindow() } == front;
    // Freefall's own window has the focus: the app behind it is the one meant.
    let app = if pid == std::process::id() {
        probe::owner_of(probe::front()).0
    } else {
        pid
    };
    FocusReport {
        // Which app, never what its window is called.
        app: probe::image_path(app)
            .filter(|_| same && app != std::process::id())
            .and_then(|p| {
                if uia::is_notepad(&p, &std::env::var("SystemRoot").unwrap_or_default()) {
                    Some("windows.notepad".into())
                } else {
                    match open::browser(&p) {
                        true => Some("windows.browser".into()),
                        false => crate::winlist::app_id(&p),
                    }
                }
            }),
        // Freefall's own text box is not where a request types.
        field: field.filter(|_| same && pid != std::process::id()),
        pointer: (f64::from(at.x), f64::from(at.y)),
        after,
    }
}

/// The field, when text typed now surely goes into it.
pub fn field_of(uia: &IUIAutomation, e: &IUIAutomationElement) -> Option<FocusedField> {
    // SAFETY: reads on a live element of this thread's client; a failure means unknown.
    unsafe {
        let kind = e.CurrentControlType().ok()?.0;
        if !matches!(kind, control::EDIT | control::DOCUMENT | control::COMBO_BOX)
            || e.CurrentIsPassword().ok()?.as_bool()
            || !e.CurrentIsEnabled().ok()?.as_bool()
        {
            return None;
        }
        // A web page and a console are read-only documents: not a field.
        let value: IUIAutomationValuePattern = e.GetCurrentPatternAs(UIA_ValuePatternId).ok()?;
        if value.CurrentIsReadOnly().ok()?.as_bool() {
            return None;
        }
        Some(FocusedField {
            role: uia::role(kind).to_string(),
            title: uia::clip_value(&e.CurrentName().ok()?.to_string()),
            context: dialog_of(uia, e),
        })
    }
}

/// The name of the dialog around it, as the element table has it.
fn dialog_of(uia: &IUIAutomation, e: &IUIAutomationElement) -> Option<String> {
    // SAFETY: as above.
    unsafe {
        let walker = uia.ControlViewWalker().ok()?;
        let mut at = e.clone();
        for _ in 0..MAX_PARENTS {
            at = walker.GetParentElement(&at).ok()?;
            let dialog = at
                .GetCurrentPropertyValue(UIA_IsDialogPropertyId)
                .ok()
                .and_then(|v| bool::try_from(&v).ok())
                .unwrap_or(false);
            if dialog || at.CurrentClassName().is_ok_and(|c| c == uia::DIALOG_CLASS) {
                return at.CurrentName().ok().map(|n| uia::clip_value(&n.to_string()));
            }
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Reads only: `cargo test -p freefall-windows focused_field -- --ignored --nocapture`.
    #[test]
    #[ignore = "reads the focus of the real desktop"]
    fn focused_field_is_read_quickly() {
        let mut r = FocusReader::start();
        let began = std::time::Instant::now();
        while began.elapsed() < Duration::from_secs(5) {
            if let Some(report) = r.poll(Some("c_000000000001")) {
                println!("{report:?} after {:?}", began.elapsed());
                assert_eq!(report.after.as_deref(), Some("c_000000000001"));
                return;
            }
            std::thread::sleep(Duration::from_millis(5));
        }
        panic!("no report");
    }

    /// The text box of the Notepad window given by FREEFALL_TEST_HWND (it may
    /// be hidden: nothing is brought to the front or typed).
    #[test]
    #[ignore = "needs a Notepad window"]
    fn notepads_page_is_a_field() {
        let hwnd: isize = std::env::var("FREEFALL_TEST_HWND").unwrap().parse().unwrap();
        let uia = automation().unwrap();
        let e = unsafe { uia.ElementFromHandle(probe::hwnd(hwnd)) }.unwrap();
        let field = field_of(&uia, &e);
        println!("{field:?}, {:?}", probe::image_path(probe::pid_of(probe::hwnd(hwnd))));
        assert_eq!(field.unwrap().role, "document");
    }
}
