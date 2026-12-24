//! UI Automation on the bound target only: ElementFromHandleBuildCache on each
//! of the target's top-level windows with one cache request (control view,
//! subtree), then `uia::to_ax`. Field values are read afterwards for plain
//! text fields only; a password field, and anything under one, is never read.
//!
//! A Store app is read from its CoreWindow (winlist::owner), never from the
//! frame host that draws every Store app.
//!
//! Acting never touches the pointer: InvokePattern, TogglePattern,
//! SelectionItemPattern, ExpandCollapsePattern, ValuePattern.SetValue and
//! SetFocus on the element the session picked from the table, and as the last
//! press choice LegacyIAccessible DoDefaultAction (classic Win32 controls with
//! none of those patterns). One action is chosen in `uia::plan_act`; never a
//! password field.

use freefall_client_core::backend::{Accessibility, AxAction, FocusReport, Sight};
use freefall_client_core::privacy::{AxNode, TargetBinding};
use freefall_client_core::protocol::{AxElement, AxSpot};
use windows::Win32::Foundation::POINT;
use windows::Win32::System::Com::{CLSCTX_INPROC_SERVER, CoCreateInstance};
use windows::Win32::UI::Accessibility::{
    CUIAutomation, IUIAutomation, IUIAutomationCacheRequest, IUIAutomationElement, IUIAutomationExpandCollapsePattern,
    IUIAutomationInvokePattern, IUIAutomationLegacyIAccessiblePattern, IUIAutomationSelectionItemPattern,
    IUIAutomationTogglePattern, IUIAutomationValuePattern, TreeScope_Subtree, UIA_AutomationIdPropertyId,
    UIA_BoundingRectanglePropertyId, UIA_ClassNamePropertyId, UIA_ControlTypePropertyId, UIA_ExpandCollapsePatternId,
    UIA_HelpTextPropertyId, UIA_InvokePatternId, UIA_IsDialogPropertyId, UIA_IsEnabledPropertyId,
    UIA_IsPasswordPropertyId, UIA_LegacyIAccessiblePatternId, UIA_NamePropertyId, UIA_PROPERTY_ID,
    UIA_ProcessIdPropertyId, UIA_SelectionItemPatternId, UIA_TogglePatternId, UIA_ValuePatternId,
    UIA_WindowIsModalPropertyId,
};
use windows::Win32::UI::WindowsAndMessaging::GetForegroundWindow;
use windows::core::BSTR;

use super::focus::FocusReader;
use super::probe;
use crate::open::{self, Here};
use crate::uia::{self, Patterns, UiaAct, UiaElement, property};
use crate::winlist;

// The pure module's ids are the SDK's: checked when this compiles for Windows.
const _: () = {
    assert!(UIA_BoundingRectanglePropertyId.0 == property::BOUNDING_RECTANGLE);
    assert!(UIA_ProcessIdPropertyId.0 == property::PROCESS_ID);
    assert!(UIA_ControlTypePropertyId.0 == property::CONTROL_TYPE);
    assert!(UIA_NamePropertyId.0 == property::NAME);
    assert!(UIA_IsEnabledPropertyId.0 == property::IS_ENABLED);
    assert!(UIA_AutomationIdPropertyId.0 == property::AUTOMATION_ID);
    assert!(UIA_HelpTextPropertyId.0 == property::HELP_TEXT);
    assert!(UIA_IsPasswordPropertyId.0 == property::IS_PASSWORD);
    assert!(UIA_ClassNamePropertyId.0 == property::CLASS_NAME);
    assert!(UIA_WindowIsModalPropertyId.0 == property::WINDOW_IS_MODAL);
    assert!(UIA_IsDialogPropertyId.0 == property::IS_DIALOG);
};

/// Bounds of one read, so a huge app cannot stall the session.
const MAX_NODES: usize = 3000;
const MAX_DEPTH: usize = 40;

fn err(what: &'static str) -> impl Fn(windows::core::Error) -> String {
    move |e| format!("uia: {what}: {e}")
}

/// A cached boolean property; false when it is not cached, not supported or
/// not a boolean.
unsafe fn cached_bool(e: &IUIAutomationElement, id: i32) -> bool {
    // SAFETY: a cached read on an element from this thread's UIA client.
    unsafe { e.GetCachedPropertyValue(UIA_PROPERTY_ID(id)) }
        .ok()
        .and_then(|v| bool::try_from(&v).ok())
        .unwrap_or(false)
}

/// "on" or "off" for a switch or a check box, None for anything else.
unsafe fn cached_toggle(e: &IUIAutomationElement) -> Option<&'static str> {
    // SAFETY: cached reads on an element from this thread's UIA client.
    unsafe {
        if !cached_bool(e, property::IS_TOGGLE) {
            return None;
        }
        let state = e.GetCachedPropertyValue(UIA_PROPERTY_ID(property::TOGGLE_STATE)).ok()?;
        uia::toggle_value(i32::try_from(&state).ok()?)
    }
}

pub struct WinAx {
    /// Background mode (#747): focus-stealing UIA actions are refused.
    background: bool,
    uia: IUIAutomation,
    cache: IUIAutomationCacheRequest,
    /// Live elements of the last read, indexed by `UiaElement::handle`.
    store: Vec<IUIAutomationElement>,
    last: Vec<UiaElement>,
    /// Longest field value of the read that is running.
    value_chars: usize,
    /// Started with the first question about the focus.
    focus: Option<FocusReader>,
}

impl WinAx {
    pub fn new(background: bool) -> Result<WinAx, String> {
        // SAFETY: COM is initialized (MTA) by win::init.
        unsafe {
            let uia: IUIAutomation =
                CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER).map_err(err("CUIAutomation"))?;
            let cache = uia.CreateCacheRequest().map_err(err("cache request"))?;
            for id in property::CACHED {
                cache.AddProperty(UIA_PROPERTY_ID(id)).map_err(err("cache property"))?;
            }
            for id in property::DIALOG {
                // An older system refuses IsDialog: the others still tell a dialog.
                let _ = cache.AddProperty(UIA_PROPERTY_ID(id));
            }
            cache.SetTreeScope(TreeScope_Subtree).map_err(err("tree scope"))?;
            cache
                .SetTreeFilter(&uia.ControlViewCondition().map_err(err("control view"))?)
                .map_err(err("tree filter"))?;
            Ok(WinAx {
                background,
                uia,
                cache,
                store: Vec::new(),
                last: Vec::new(),
                value_chars: uia::MAX_VALUE_CHARS,
                focus: None,
            })
        }
    }

    /// One cached element to the pure struct; its value read only when allowed.
    fn read(&mut self, e: &IUIAutomationElement, under_password: bool, depth: usize) -> Result<UiaElement, String> {
        // SAFETY: cached reads on an element from this thread's UIA client.
        unsafe {
            let control_type = e.CachedControlType().map(|c| c.0).unwrap_or(0); // unknown: "group", never listed as a control
            let is_password = e.CachedIsPassword().map(|b| b.as_bool()).unwrap_or(true); // unknown: treat as secret
            let r = e.CachedBoundingRectangle().unwrap_or_default();
            let mut out = UiaElement {
                handle: self.store.len(),
                control_type,
                name: e.CachedName().map(|s| s.to_string()).unwrap_or_default(),
                automation_id: e.CachedAutomationId().map(|s| s.to_string()).unwrap_or_default(),
                help_text: e.CachedHelpText().map(|s| s.to_string()).unwrap_or_default(),
                is_enabled: e.CachedIsEnabled().map(|b| b.as_bool()).unwrap_or(false),
                is_password,
                process_id: e.CachedProcessId().unwrap_or(0) as u32,
                class_name: e.CachedClassName().map(|s| s.to_string()).unwrap_or_default(),
                is_dialog: cached_bool(e, property::IS_DIALOG),
                is_modal: cached_bool(e, property::WINDOW_IS_MODAL),
                // Screen rect for now; mapped to frame pixels by `tree`.
                rect: [
                    r.left as i64,
                    r.top as i64,
                    (r.right - r.left) as i64,
                    (r.bottom - r.top) as i64,
                ],
                ..Default::default()
            };
            self.store.push(e.clone());
            if uia::reads_value(control_type, is_password, under_password)
                && let Ok(p) = e.GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                && let Ok(v) = p.CurrentValue()
            {
                out.value = Some(uia::clip_to(&v.to_string(), self.value_chars));
            }
            if out.value.is_none() && !is_password && !under_password {
                out.value = cached_toggle(e).map(str::to_string);
            }
            if depth < MAX_DEPTH
                && self.store.len() < MAX_NODES
                && let Ok(children) = e.GetCachedChildren()
            {
                let n = children.Length().unwrap_or(0);
                for i in 0..n {
                    if self.store.len() >= MAX_NODES {
                        break;
                    }
                    if let Ok(c) = children.GetElement(i) {
                        let child = self.read(&c, under_password || is_password, depth + 1)?;
                        out.children.push(child);
                    }
                }
            }
            Ok(out)
        }
    }

    fn patterns(e: &IUIAutomationElement) -> Patterns {
        // SAFETY: pattern queries on a live element; failures mean "not supported".
        unsafe {
            Patterns {
                invoke: e
                    .GetCurrentPatternAs::<IUIAutomationInvokePattern>(UIA_InvokePatternId)
                    .is_ok(),
                toggle: e
                    .GetCurrentPatternAs::<IUIAutomationTogglePattern>(UIA_TogglePatternId)
                    .is_ok(),
                selection_item: e
                    .GetCurrentPatternAs::<IUIAutomationSelectionItemPattern>(UIA_SelectionItemPatternId)
                    .is_ok(),
                expand_collapse: e
                    .GetCurrentPatternAs::<IUIAutomationExpandCollapsePattern>(UIA_ExpandCollapsePatternId)
                    .is_ok(),
                value: e
                    .GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                    .is_ok(),
                default_action: e
                    .GetCurrentPatternAs::<IUIAutomationLegacyIAccessiblePattern>(UIA_LegacyIAccessiblePatternId)
                    .and_then(|p| p.CurrentDefaultAction())
                    .is_ok_and(|a| !a.is_empty()),
            }
        }
    }
}

fn map_rects(e: &mut UiaElement, region: [f64; 4], frame: [u32; 2]) {
    let r = e.rect;
    e.rect = uia::frame_rect([r[0] as f64, r[1] as f64, r[2] as f64, r[3] as f64], region, frame);
    for c in &mut e.children {
        map_rects(c, region, frame);
    }
}

impl WinAx {
    /// One top-level window of `pid`, with the rects mapped to the frame.
    fn window(&mut self, root: isize, region: [f64; 4], frame: [u32; 2]) -> Result<AxNode, String> {
        self.store.clear();
        self.last.clear();
        // SAFETY: a window handle; a stale one fails.
        let root = unsafe { self.uia.ElementFromHandleBuildCache(probe::hwnd(root), &self.cache) }
            .map_err(err("the window in front"))?;
        let mut e = self.read(&root, false, 0)?;
        map_rects(&mut e, region, frame);
        let node = uia::to_ax(&e, &probe::memo_start_time());
        self.last.push(e);
        Ok(node)
    }

    /// The address bar of the last window read: the browser's own, never a
    /// field of a page (those sit inside a document).
    fn address_bar(&self) -> Option<&UiaElement> {
        fn find(e: &UiaElement) -> Option<&UiaElement> {
            if uia::role(e.control_type) == "document" {
                return None;
            }
            if uia::role(e.control_type) == "field"
                && (e.class_name.ends_with("OmniboxViewViews") || e.automation_id == "urlbar-input")
            {
                return Some(e);
            }
            e.children.iter().find_map(find)
        }
        self.last.iter().find_map(find)
    }

    /// Put `url` in `bar` and go there. Every step is checked: the keys are
    /// only pressed in this window, with exactly this address in its bar.
    fn go(&self, bar: &UiaElement, window: isize, url: &str) -> Result<(), String> {
        let bar = self.store.get(bar.handle).ok_or("stale_target")?;
        // SAFETY: calls on a live element of the browser in front.
        unsafe {
            let value: IUIAutomationValuePattern = bar
                .GetCurrentPatternAs(UIA_ValuePatternId)
                .map_err(err("the address bar"))?;
            bar.SetFocus().map_err(err("the address bar"))?;
            value.SetValue(&BSTR::from(url)).map_err(err("the address"))?;
            let until = std::time::Instant::now() + std::time::Duration::from_millis(600);
            loop {
                let focused = bar.CurrentHasKeyboardFocus().is_ok_and(|f| f.as_bool());
                // Some browsers show the address without its scheme.
                let bare = |s: &str| s.split_once("://").map_or(s, |(_, rest)| rest).to_string();
                let ready = value
                    .CurrentValue()
                    .is_ok_and(|v| bare(&v.to_string()).starts_with(&bare(url)));
                if focused && ready {
                    break;
                }
                if std::time::Instant::now() > until {
                    return Err("write_unverified".into());
                }
                std::thread::sleep(std::time::Duration::from_millis(20));
            }
        }
        // Delete drops what the browser may have completed after the address.
        super::input::press_in(window, &[0x2e, 0x0d])
    }
}

impl Accessibility for WinAx {
    fn can_look(&self) -> bool {
        !self.background && super::sight::ready()
    }

    fn look(&mut self, region: [f64; 4], frame: [u32; 2], read: bool, watch: bool) -> Option<Sight> {
        super::sight::look(region, frame, read, watch)
    }

    fn has_go_here(&self) -> bool {
        !self.background
    }

    fn go_here(&mut self, url: &str) -> Option<Result<&'static str, String>> {
        if self.background {
            return None;
        }
        let front = probe::front();
        let (pid, root) = probe::owner_of(front);
        if !probe::image_path(pid).is_some_and(|image| open::browser(&image)) {
            return None;
        }
        // SAFETY: a plain query.
        if unsafe { GetForegroundWindow() } != front && !super::open::bring_forward(front.0 as isize) {
            return None;
        }
        self.window(root, [0.0, 0.0, 1.0, 1.0], [1, 1]).ok()?;
        let bar = self.address_bar()?.clone();
        match open::here(bar.value.as_deref().unwrap_or_default(), url) {
            Here::Elsewhere => None,
            Here::Already => Some(Ok("url-front")),
            Here::CurrentTab => match self.go(&bar, front.0 as isize, url) {
                Ok(()) => Some(Ok("url-here")),
                // Some keys may have gone out: never open it a second time.
                Err(e) if e == "input_blocked" => Some(Err(e)),
                // Nothing was sent yet. The link opens as usual.
                Err(_) => None,
            },
        }
    }

    fn front(&mut self, region: [f64; 4], frame: [u32; 2]) -> Option<(TargetBinding, Vec<AxNode>)> {
        let (pid, root) = probe::owner_of(probe::front());
        if pid == 0 || pid == std::process::id() {
            return None;
        }
        let start_time = probe::start_time(pid)?;
        self.value_chars = uia::MAX_WRITTEN_CHARS;
        let node = self.window(root, region, frame);
        self.value_chars = uia::MAX_VALUE_CHARS;
        Some((TargetBinding { pid, start_time }, vec![node.ok()?]))
    }

    fn under(&mut self, point: [f64; 2], region: [f64; 4], frame: [u32; 2]) -> Option<Vec<AxSpot>> {
        let mut out = Vec::new();
        // SAFETY: reads on live elements of this thread's client; a failure
        // ends the walk, and an empty one says nothing.
        unsafe {
            let at = POINT {
                x: point[0].round() as i32,
                y: point[1].round() as i32,
            };
            let walker = self.uia.ControlViewWalker().ok()?;
            let mut next = self.uia.ElementFromPoint(at).ok();
            while let Some(e) = next.filter(|_| out.len() < MAX_DEPTH) {
                if e.CurrentProcessId().ok()? as u32 == std::process::id() {
                    return None;
                }
                let r = e.CurrentBoundingRectangle().ok()?;
                let rect = [r.left, r.top, r.right - r.left, r.bottom - r.top].map(f64::from);
                let [x, y, w, h] = uia::frame_rect(rect, region, frame);
                out.push(AxSpot {
                    role: uia::role(e.CurrentControlType().ok()?.0).into(),
                    x,
                    y,
                    w,
                    h,
                });
                next = walker.GetParentElement(&e).ok();
            }
        }
        (!out.is_empty()).then_some(out)
    }

    fn focus(&mut self, after: Option<&str>) -> Option<FocusReport> {
        self.focus.get_or_insert_with(FocusReader::start).poll(after)
    }

    fn tree(&mut self, target: TargetBinding, region: [f64; 4], frame: [u32; 2]) -> Result<Vec<AxNode>, String> {
        self.store.clear();
        self.last.clear();
        if probe::start_time(target.pid) != Some(target.start_time) {
            return Err("uia: the target app exited".into());
        }
        // Only the target's own top-level windows: no other process is read.
        // File Explorer's desktop and taskbars are left out (winlist::ax_windows).
        let windows = probe::windows();
        let classes: Vec<(isize, String)> = winlist::paint_order(&windows, target)
            .into_iter()
            .rev()
            .map(|(hwnd, _)| (hwnd, probe::class_name(probe::hwnd(hwnd))))
            .collect();
        let classes: Vec<(isize, &str)> = classes.iter().map(|(h, c)| (*h, c.as_str())).collect();
        for hwnd in winlist::ax_windows(&classes) {
            // A Store app is read from its CoreWindow: the frame around it
            // belongs to the frame host, and to_ax drops other processes' nodes.
            let (pid, root) = probe::owner_of(probe::hwnd(hwnd));
            if pid != target.pid {
                continue; // changed owner between the list and the read
            }
            // SAFETY: a window of the target, checked just above.
            let root = match unsafe { self.uia.ElementFromHandleBuildCache(probe::hwnd(root), &self.cache) } {
                Ok(r) => r,
                Err(_) => continue, // closed between the list and the read
            };
            let mut e = self.read(&root, false, 0)?;
            map_rects(&mut e, region, frame);
            self.last.push(e);
        }
        let start = probe::memo_start_time();
        Ok(self.last.iter().map(|e| uia::to_ax(e, &start)).collect())
    }

    fn act(&mut self, target: TargetBinding, element: &AxElement, action: &AxAction) -> Result<&'static str, String> {
        let start = probe::memo_start_time();
        let found = uia::locate(&self.last, element, &start, target)
            .ok_or("stale_target")?
            .clone();
        if self.background && super::bridge::restricted(target)? {
            if found.is_password || !found.is_enabled || found.class_name.ends_with("OmniboxViewViews") {
                return Err("unsupported_browser_control".into());
            }
            let text = match (uia::role(found.control_type), action) {
                ("field", AxAction::Insert(text)) => Some(text.as_str()),
                ("button", AxAction::Press) => None,
                _ => return Err("unsupported_browser_control".into()),
            };
            return super::bridge::control(target, &found.name, text);
        }
        let live = self.store.get(found.handle).ok_or("stale_target")?.clone();
        let mut e = found;
        e.patterns = Self::patterns(&live);
        // The current text, to append to (never read for a password field:
        // plan_act refuses those before anything is read or written).
        let current = if matches!(action, AxAction::Insert(_)) && !e.is_password {
            // SAFETY: ValuePattern on a live, non-password element of the target.
            unsafe {
                if live.CurrentIsPassword().map_err(|_| "stale_target")?.as_bool() {
                    return Err("stale_target".into());
                }
                let p = live
                    .GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                    .ok();
                if let Some(p) = &p
                    && p.CurrentIsReadOnly().map(|b| b.as_bool()).unwrap_or(true)
                {
                    return Err("bad_command: the field is read-only".into());
                }
                p.and_then(|p| p.CurrentValue().ok()).map(|v| v.to_string())
            }
        } else {
            None
        };
        let act = uia::plan_act(&e, action, current.as_deref(), self.background)?;
        // SAFETY: pattern calls on a live element of the bound target.
        unsafe {
            match &act {
                UiaAct::Invoke => live
                    .GetCurrentPatternAs::<IUIAutomationInvokePattern>(UIA_InvokePatternId)
                    .and_then(|p| p.Invoke()),
                UiaAct::Toggle => {
                    let pattern = live
                        .GetCurrentPatternAs::<IUIAutomationTogglePattern>(UIA_TogglePatternId)
                        .map_err(err("toggle"))?;
                    let before = pattern.CurrentToggleState().map_err(err("toggle state"))?;
                    pattern.Toggle().map_err(err("toggle"))?;
                    if pattern.CurrentToggleState().map_err(|_| "toggle_unverified")? == before {
                        return Err("toggle_unverified".into());
                    }
                    return Ok("ax-toggle-verified");
                }
                UiaAct::Select => live
                    .GetCurrentPatternAs::<IUIAutomationSelectionItemPattern>(UIA_SelectionItemPatternId)
                    .and_then(|p| p.Select()),
                UiaAct::Expand => live
                    .GetCurrentPatternAs::<IUIAutomationExpandCollapsePattern>(UIA_ExpandCollapsePatternId)
                    .and_then(|p| p.Expand()),
                UiaAct::DefaultAction => live
                    .GetCurrentPatternAs::<IUIAutomationLegacyIAccessiblePattern>(UIA_LegacyIAccessiblePatternId)
                    .and_then(|p| p.DoDefaultAction()),
                UiaAct::Focus => live.SetFocus(),
                UiaAct::SetValue(v) => live
                    .GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                    .and_then(|p| p.SetValue(&BSTR::from(v.as_str()))),
            }
        }
        .map_err(err("act"))?;
        if let UiaAct::SetValue(expected) = &act {
            // Only non-password fields reach SetValue. Never expose the readback.
            unsafe {
                let pattern = live
                    .GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                    .map_err(|_| "write_unverified")?;
                if live.CurrentIsPassword().map_err(|_| "write_unverified")?.as_bool()
                    || pattern.CurrentValue().map_err(|_| "write_unverified")? != expected.as_str()
                {
                    return Err("write_unverified".into());
                }
            }
            return Ok("ax-value-verified");
        }
        Ok(act.via())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Follows a link in the current tab of the browser started for this test
    /// (FREEFALL_TEST_PID, in front, on FREEFALL_TEST_URL's site).
    #[test]
    #[ignore = "types in an isolated browser"]
    fn go_here_in_a_test_browser() {
        super::super::init().unwrap();
        let pid: u32 = std::env::var("FREEFALL_TEST_PID").unwrap().parse().unwrap();
        // SAFETY: a plain query.
        let front = probe::owner_of(unsafe { GetForegroundWindow() }).0;
        assert_eq!(front, pid, "the test browser is not in front: nothing was typed");
        let url = std::env::var("FREEFALL_TEST_URL").unwrap();
        let mut ax = WinAx::new(false).unwrap();
        let began = std::time::Instant::now();
        println!("{:?} in {:?}", ax.go_here(&url), began.elapsed());
        std::thread::sleep(std::time::Duration::from_millis(1500));
        let root = url.split('/').take(3).collect::<Vec<_>>().join("/");
        println!("{:?}", ax.go_here(&root));
        println!("bar {:?}", ax.address_bar().and_then(|b| b.value.clone()));
    }

    /// Reads the links of the window given by FREEFALL_TEST_HWND; touches nothing.
    #[test]
    #[ignore = "reads a real window"]
    fn links_of_a_real_window() {
        let hwnd: isize = std::env::var("FREEFALL_TEST_HWND").unwrap().parse().unwrap();
        super::super::init().unwrap();
        let mut ax = WinAx::new(false).unwrap();
        let screen = [0.0, 0.0, 1920.0, 1080.0];
        for _ in 0..4 {
            let began = std::time::Instant::now();
            let node = ax.window(hwnd, screen, [1920, 1080]).unwrap();
            let took = began.elapsed();
            let (table, cut) = freefall_client_core::privacy::element_table(
                std::slice::from_ref(&node),
                node.owner.unwrap(),
                [1920, 1080],
            );
            println!(
                "{} elements, cut {cut}, {} nodes, {took:?}",
                table.len(),
                ax.store.len()
            );
            for e in table
                .iter()
                .filter(|e| matches!(e.role.as_str(), "link" | "field" | "document" | "tab"))
            {
                println!(
                    "  {} {:?} {:?} {},{} {}x{}",
                    e.role, e.title, e.value, e.x, e.y, e.w, e.h
                );
            }
            std::thread::sleep(std::time::Duration::from_millis(900));
        }
    }
}
