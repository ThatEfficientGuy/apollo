//! The OS seams. Each client implements these for its platform; `fakes`
//! implements them for tests on any OS.

use crate::plan::PlannedEvent;
use crate::privacy::{AxNode, CapturePlan, ProcessProbe, TargetBinding, WindowInfo};
use crate::protocol::{AxElement, AxSpot, AxText, AxWindow, DisplayInfo, Mode};

/// One encoded frame.
#[derive(Debug, Clone)]
pub struct Frame {
    pub jpeg: Vec<u8>,
    pub width: u32,
    pub height: u32,
    /// The process the pixels came from: Some(binding) for a Private-mode
    /// frame built only from that process's windows, None for full screen.
    pub owner: Option<TargetBinding>,
}

pub trait Capture {
    /// Re-read the display layout before bounds are used for a frame
    /// (#748). Default: no-op for backends that already read live
    /// coordinates (X11) or cannot change (portal snapshots). The session
    /// calls this at the top of every capture cycle.
    fn refresh(&mut self) {}
    fn displays(&self) -> Vec<DisplayInfo>;
    /// `[x, y, w, h]` of a display in global points.
    fn display_bounds(&self, display: u32) -> Option<[f64; 4]>;
    /// Top-level windows with their owning process (for Private mode).
    fn windows(&self) -> Vec<WindowInfo>;
    /// Capture what `plan` allows: its region, masked to `plan.keep` when set.
    /// Windows: Windows.Graphics.Capture (per window in Private mode).
    /// Linux: X11 per-window capture, or the ScreenCast portal on Wayland.
    fn grab(&mut self, display: u32, plan: &CapturePlan) -> Result<Frame, String>;
}

#[derive(Debug, Clone, PartialEq)]
pub enum AxAction {
    Press,
    Focus,
    Insert(String),
}

/// A field that takes the text typed now.
#[derive(Debug, Clone, PartialEq)]
pub struct FocusedField {
    /// "field", "combobox" or "document" (an editable one).
    pub role: String,
    pub title: String,
    /// The name of the dialog around it.
    pub context: Option<String>,
}

/// Where the keyboard goes, for `client.state`.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct FocusReport {
    /// None: no text field, or not known.
    pub field: Option<FocusedField>,
    /// An app in front that the brain knows by id ("windows.notepad",
    /// "windows.browser" for any web browser).
    pub app: Option<String>,
    pub pointer: (f64, f64),
    /// The last command that had run when the read started.
    pub after: Option<String>,
}

/// What a look at the screen itself gives, with rects in frame pixels.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct Sight {
    pub text: Vec<AxText>,
    pub moving: Vec<[i64; 4]>,
    pub windows: Vec<AxWindow>,
}

pub trait Accessibility {
    /// Whether `look` can do anything (the `ax.text` capability).
    fn can_look(&self) -> bool {
        false
    }
    /// Read the text in `region` of the screen (`read`), and see what moves in
    /// the window in front (`watch`). Drive on the whole screen only.
    fn look(&mut self, _region: [f64; 4], _frame: [u32; 2], _read: bool, _watch: bool) -> Option<Sight> {
        None
    }
    /// The latest report about the focus, asked for by an earlier call; never
    /// waits. `after` names the last command that ran. None: nothing new.
    fn focus(&mut self, _after: Option<&str>) -> Option<FocusReport> {
        None
    }
    /// The window in front and the app it belongs to, read like `tree`. Only
    /// asked in Drive on the whole screen, when the brain looks for something
    /// the user named. None: nothing to read (or this app's own window).
    fn front(&mut self, _region: [f64; 4], _frame: [u32; 2]) -> Option<(TargetBinding, Vec<AxNode>)> {
        None
    }
    /// What a click at this screen point would land on, then what holds it,
    /// outwards, with rects in frame pixels. None: not known.
    fn under(&mut self, _point: [f64; 2], _region: [f64; 4], _frame: [u32; 2]) -> Option<Vec<AxSpot>> {
        None
    }
    /// Whether `go_here` can do anything (the `open.same_tab` capability).
    fn has_go_here(&self) -> bool {
        false
    }
    /// Show `url` in the current tab of the browser in front, when it is on
    /// the same site or empty. None: it is not; nothing was done.
    fn go_here(&mut self, _url: &str) -> Option<Result<&'static str, String>> {
        None
    }
    /// The bound target's accessibility tree, rects in pixels of the frame
    /// that shows `region` at `frame` size. Reads only that process.
    /// Windows: UI Automation. Linux: AT-SPI.
    fn tree(&mut self, target: TargetBinding, region: [f64; 4], frame: [u32; 2]) -> Result<Vec<AxNode>, String>;
    /// Act on an element without the pointer (invoke, focus, set value).
    /// Returns the `observed.via` value: ax-press, ax-focus, ax-insert, ax-value.
    fn act(&mut self, target: TargetBinding, element: &AxElement, action: &AxAction) -> Result<&'static str, String>;
}

pub trait Input {
    /// `input_backend` in session.create.
    fn name(&self) -> &'static str;
    /// Open directly, without sending keys to whichever window has focus.
    fn open(&mut self, _target: &str, _bound: Option<TargetBinding>) -> Result<&'static str, String> {
        Err("bad_command: this client cannot open apps or folders yet".into())
    }
    /// Post events. Background mode delivers to `target` only (no pointer
    /// takeover); drive mode posts system input. Returns `observed.via`.
    fn post(
        &mut self,
        events: &[PlannedEvent],
        mode: Mode,
        target: Option<TargetBinding>,
    ) -> Result<&'static str, String>;
    /// Whether long typed text goes in at once, line breaks and all, without
    /// a Return (the `paste` capability).
    fn pastes(&self) -> bool {
        false
    }
    /// Keys and buttons the agent holds down now (`plan::Held::names`). A
    /// backend that posts system input tracks them, leaves them out of its
    /// "user holds a modifier" check, and lets go of them in `release_all`.
    fn held(&self) -> Vec<String> {
        Vec::new()
    }
    /// Let go of everything the agent holds; returns what was released. The
    /// session calls it on Esc twice, user takeover, a failed post, `release
    /// all` and exit. A backend whose post fails part way through also
    /// releases before returning the error.
    fn release_all(&mut self) -> Result<Vec<String>, String> {
        Ok(Vec::new())
    }
    /// Let go as a stop does (Esc twice, takeover, a failed post, exit): a
    /// held mouse button first goes back to where it went down
    /// (`Held::let_go_events`), so the control it was dragged onto does not
    /// fire. Backends that hold a button override it.
    fn let_go(&mut self) -> Result<Vec<String>, String> {
        self.release_all()
    }
}

/// Every OS seam a client needs, boxed so the session is OS-neutral.
pub struct Backends {
    pub capture: Box<dyn Capture>,
    pub ax: Box<dyn Accessibility>,
    pub input: Box<dyn Input>,
    pub probe: Box<dyn ProcessProbe>,
}
