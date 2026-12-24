//! Watches what the user clicks and presses while they teach Freefall
//! ("I'm going to teach you how to…"), and nothing at any other time.
//!
//! The monitor's hooks hand over the user's own events, never Freefall's. A
//! control is read under the resting mouse, before the click: afterwards the
//! menu it was in may be gone.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, channel};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use freefall_client_core::protocol::brain::TeachStep;
use windows::Win32::Foundation::POINT;
use windows::Win32::UI::Accessibility::{
    IUIAutomation, IUIAutomationElement, IUIAutomationValuePattern, UIA_ValuePatternId,
};
use windows::Win32::UI::Input::KeyboardAndMouse::{GetAsyncKeyState, GetDoubleClickTime};
use windows::Win32::UI::WindowsAndMessaging::GetCursorPos;

use super::{focus, probe};
use crate::teach::{self, Key, Mods, Spot};
use crate::{open, uia, winlist};

#[derive(Debug, Clone, Copy)]
pub enum Raw {
    Button { right: bool, x: i32, y: i32 },
    Key { vk: u32 },
}

static ON: AtomicBool = AtomicBool::new(false);
static SINK: Mutex<Option<Sender<Raw>>> = Mutex::new(None);

/// From the hook thread: it only hands the event over.
pub fn seen(raw: Raw) {
    if ON.load(Ordering::Relaxed)
        && let Ok(sink) = SINK.lock()
        && let Some(tx) = sink.as_ref()
    {
        let _ = tx.send(raw);
    }
}

pub struct Watcher {
    rx: Receiver<TeachStep>,
    over: Arc<AtomicBool>,
}

impl Watcher {
    pub fn start() -> Result<Watcher, String> {
        let (tx, raw) = channel();
        *SINK.lock().map_err(|_| "teach: poisoned")? = Some(tx);
        let (send, rx) = channel();
        let over = Arc::new(AtomicBool::new(false));
        let done = over.clone();
        std::thread::Builder::new()
            .name("freefall-teach".into())
            .spawn(move || {
                if let Ok(uia) = focus::automation() {
                    Watch::new(uia, send).run(&raw, &done);
                }
            })
            .map_err(|e| format!("teach: {e}"))?;
        ON.store(true, Ordering::Relaxed);
        Ok(Watcher { rx, over })
    }

    /// What was done since the last call.
    pub fn drain(&self) -> Vec<TeachStep> {
        self.rx.try_iter().collect()
    }
}

impl Drop for Watcher {
    fn drop(&mut self) {
        ON.store(false, Ordering::Relaxed);
        self.over.store(true, Ordering::Relaxed);
        if let Ok(mut s) = SINK.lock() {
            *s = None;
        }
    }
}

struct Under {
    at: POINT,
    seen: Instant,
    spot: Option<(Option<Spot>, String)>,
}

struct Watch {
    uia: IUIAutomation,
    send: Sender<TeachStep>,
    under: Option<Under>,
    last_click: Option<(Instant, POINT)>,
    writing: Option<(IUIAutomationElement, String, String)>,
}

impl Watch {
    fn new(uia: IUIAutomation, send: Sender<TeachStep>) -> Watch {
        Watch {
            uia,
            send,
            under: None,
            last_click: None,
            writing: None,
        }
    }

    fn run(&mut self, raw: &Receiver<Raw>, over: &AtomicBool) {
        loop {
            match raw.recv_timeout(Duration::from_millis(70)) {
                Ok(Raw::Button { right, x, y }) => self.click(right, POINT { x, y }),
                Ok(Raw::Key { vk }) => self.key(vk),
                Err(RecvTimeoutError::Timeout) => self.hover(),
                Err(RecvTimeoutError::Disconnected) => break,
            }
            if over.load(Ordering::Relaxed) {
                break;
            }
        }
        self.written();
    }

    fn hover(&mut self) {
        let mut at = POINT::default();
        // SAFETY: a plain query.
        if unsafe { GetCursorPos(&mut at) }.is_err() {
            return;
        }
        let fresh = self
            .under
            .as_ref()
            .is_some_and(|u| near(u.at, at) && u.seen.elapsed() < Duration::from_millis(600));
        if !fresh {
            let spot = self.spot(at);
            self.under = Some(Under {
                at,
                seen: Instant::now(),
                spot,
            });
        }
    }

    fn click(&mut self, right: bool, at: POINT) {
        self.written();
        let known = self
            .under
            .take()
            .filter(|u| near(u.at, at) && u.seen.elapsed() < Duration::from_millis(1500));
        let spot = match known {
            Some(u) => u.spot,
            None => self.spot(at),
        };
        // SAFETY: a plain query.
        let fast = Duration::from_millis(u64::from(unsafe { GetDoubleClickTime() }));
        let twice = !right && self.last_click.is_some_and(|(t, p)| t.elapsed() < fast && near(p, at));
        self.last_click = (!twice).then(|| (Instant::now(), at));
        if let Some((what, app)) = spot {
            let kind = if right {
                "right"
            } else if twice {
                "double"
            } else {
                "click"
            };
            let name = what.map(|(_, name)| name).unwrap_or_default();
            let _ = self.send.send(teach::click(kind, name.trim(), &app, at.x, at.y));
        }
    }

    fn key(&mut self, vk: u32) {
        // SAFETY: plain queries of the keyboard.
        let down = |k: i32| unsafe { GetAsyncKeyState(k) } < 0;
        let mods = Mods {
            ctrl: down(0x11),
            alt: down(0x12),
            shift: down(0x10),
            win: down(0x5B) || down(0x5C),
        };
        match teach::key(vk, mods) {
            Key::Nothing => {}
            Key::Typing => {
                if self.writing.is_none() {
                    self.writing = self.field();
                }
            }
            Key::Named(name) => {
                self.written();
                let app = app_of(probe::owner_of(probe::front()).0);
                if let Some(app) = app {
                    let _ = self.send.send(teach::step("keys", &name, &app));
                }
            }
        }
    }

    /// The text field with the focus: (it, its text before, the app). None
    /// for a password field, and for anything that is no field.
    fn field(&self) -> Option<(IUIAutomationElement, String, String)> {
        // SAFETY: reads on a live element of this thread's client.
        let e = unsafe { self.uia.GetFocusedElement() }.ok()?;
        focus::field_of(&self.uia, &e)?;
        let pid = unsafe { e.CurrentProcessId() }.ok()? as u32;
        let app = app_of(pid)?;
        let before = value(&e).unwrap_or_default();
        Some((e, before, app))
    }

    fn written(&mut self) {
        let Some((e, before, app)) = self.writing.take() else {
            return;
        };
        // Still an ordinary field: a page can turn one into a password.
        if focus::field_of(&self.uia, &e).is_none() {
            return;
        }
        if let Some(text) = value(&e).and_then(|now| teach::typed(&before, &now)) {
            let _ = self.send.send(teach::step("text", &text, &app));
        }
    }

    /// What is there, when it has a name, and in which program. None for a
    /// password and for Freefall itself.
    fn spot(&self, at: POINT) -> Option<(Option<Spot>, String)> {
        let mut up: Vec<Spot> = Vec::new();
        let mut pid = 0;
        // SAFETY: reads on live elements of this thread's client; a failure
        // ends the walk.
        unsafe {
            let walker = self.uia.ControlViewWalker().ok()?;
            let mut next = self.uia.ElementFromPoint(at).ok();
            while let Some(e) = next.filter(|_| up.len() < 5) {
                if up.is_empty() {
                    pid = e.CurrentProcessId().ok()? as u32;
                }
                if e.CurrentIsPassword().is_ok_and(|p| p.as_bool()) {
                    return None;
                }
                up.push((
                    uia::role(e.CurrentControlType().ok()?.0).into(),
                    e.CurrentName().map(|n| n.to_string()).unwrap_or_default(),
                ));
                next = walker.GetParentElement(&e).ok();
            }
        }
        Some((teach::called(&up), app_of(pid)?))
    }
}

fn near(a: POINT, b: POINT) -> bool {
    (a.x - b.x).abs() <= 5 && (a.y - b.y).abs() <= 5
}

/// Which program, as the focus report names it. None for Freefall itself.
fn app_of(pid: u32) -> Option<String> {
    if pid == 0 || pid == std::process::id() {
        return None;
    }
    let image = probe::image_path(pid)?;
    if open::browser(&image) {
        return Some("windows.browser".into());
    }
    winlist::app_id(&image)
}

fn value(e: &IUIAutomationElement) -> Option<String> {
    // SAFETY: a read on a live element of this thread's client.
    unsafe {
        let v: IUIAutomationValuePattern = e.GetCurrentPatternAs(UIA_ValuePatternId).ok()?;
        Some(v.CurrentValue().ok()?.to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Prints what the user does for some seconds, as a lesson would keep it.
    #[test]
    #[ignore = "watches the real mouse and keyboard"]
    fn live() {
        super::super::init().unwrap();
        let _monitor = super::super::monitor::Monitor::start().unwrap();
        let w = Watcher::start().unwrap();
        println!("READY");
        let until = Instant::now() + Duration::from_secs(14);
        while Instant::now() < until {
            for s in w.drain() {
                println!("STEP {} | {} | {}", s.kind, s.name, s.app);
            }
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}
