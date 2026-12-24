//! Small Win32 helpers for the app's own windows.

/// Windows moves programs without a window in front to slow cores after some
/// seconds. This one reads the screen and answers while another window is in
/// front: it asks not to be slowed down (as the brain does, `_win32.py`).
pub fn full_speed() {
    use windows::Win32::System::Threading::{
        GetCurrentProcess, PROCESS_POWER_THROTTLING_CURRENT_VERSION, PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
        PROCESS_POWER_THROTTLING_STATE, ProcessPowerThrottling, SetProcessInformation,
    };
    let speed = PROCESS_POWER_THROTTLING_STATE {
        Version: PROCESS_POWER_THROTTLING_CURRENT_VERSION,
        ControlMask: PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
        StateMask: 0,
    };
    // SAFETY: a plain setting of this process; an older Windows refuses it.
    let _ = unsafe {
        SetProcessInformation(
            GetCurrentProcess(),
            ProcessPowerThrottling,
            (&raw const speed).cast(),
            size_of::<PROCESS_POWER_THROTTLING_STATE>() as u32,
        )
    };
}

/// Per-monitor DPI awareness (v2) before any window exists, so the screen
/// size, the companion and the capture all speak physical pixels, like the
/// client core.
pub fn dpi_aware() {
    #[cfg(windows)]
    // SAFETY: a process-wide setting; failure (already set) is fine.
    unsafe {
        use windows::Win32::UI::HiDpi::{DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2, SetProcessDpiAwarenessContext};
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    }
}

/// Sleep until Windows has put the next picture on the screen: one frame per
/// refresh, without keeping the processor busy. A frame that comes long after
/// the last one (the cloud at rest) has nothing to wait for.
pub fn next_refresh() {
    #[cfg(windows)]
    {
        use std::time::{Duration, Instant};
        thread_local! {
            static LAST: std::cell::Cell<Option<Instant>> = const { std::cell::Cell::new(None) };
        }
        if LAST.get().is_none_or(|t| t.elapsed() < Duration::from_millis(12)) {
            // SAFETY: only waits; it fails at once when composition is off.
            if unsafe { windows::Win32::Graphics::Dwm::DwmFlush() }.is_err() {
                std::thread::sleep(Duration::from_millis(7));
            }
        }
        LAST.set(Some(Instant::now()));
    }
}

/// Read the Windows animation preference without changing it.
#[cfg(windows)]
pub fn animations_enabled() -> bool {
    use windows::Win32::UI::WindowsAndMessaging::{
        SPI_GETCLIENTAREAANIMATION, SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS, SystemParametersInfoW,
    };
    let mut enabled = 0_i32;
    // SAFETY: SPI_GETCLIENTAREAANIMATION writes a Win32 BOOL (32 bits).
    unsafe {
        SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION,
            0,
            Some(std::ptr::from_mut(&mut enabled).cast()),
            SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS(0),
        )
        .is_ok()
            && enabled != 0
    }
}

/// The primary display's size in physical pixels: what full-screen capture
/// sends and where planned points live.
pub fn primary_size() -> [f32; 2] {
    #[cfg(windows)]
    // SAFETY: plain metric queries.
    unsafe {
        use windows::Win32::UI::WindowsAndMessaging::{GetSystemMetrics, SM_CXSCREEN, SM_CYSCREEN};
        return [
            GetSystemMetrics(SM_CXSCREEN) as f32,
            GetSystemMetrics(SM_CYSCREEN) as f32,
        ];
    }
    #[allow(unreachable_code)]
    [1920.0, 1080.0]
}

/// Free bytes on the disk that holds the user's folder (models go there).
pub fn free_space() -> Option<u64> {
    #[cfg(windows)]
    {
        use windows::Win32::Storage::FileSystem::GetDiskFreeSpaceExW;
        use windows::core::HSTRING;
        let home = std::env::var_os("USERPROFILE")?;
        let mut free = 0u64;
        // SAFETY: writes one number into `free`.
        unsafe { GetDiskFreeSpaceExW(&HSTRING::from(home.as_os_str()), Some(&mut free), None, None) }.ok()?;
        Some(free)
    }
    #[cfg(not(windows))]
    None
}

/// The primary display's work area (without the taskbar), physical pixels:
/// `[x, y, width, height]`.
pub fn work_area() -> [f32; 4] {
    #[cfg(windows)]
    // SAFETY: SPI_GETWORKAREA writes one RECT into `r`.
    unsafe {
        use windows::Win32::Foundation::RECT;
        use windows::Win32::UI::WindowsAndMessaging::{
            SPI_GETWORKAREA, SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS, SystemParametersInfoW,
        };
        let mut r = RECT::default();
        if SystemParametersInfoW(
            SPI_GETWORKAREA,
            0,
            Some(&mut r as *mut RECT as *mut _),
            SYSTEM_PARAMETERS_INFO_UPDATE_FLAGS(0),
        )
        .is_ok()
        {
            return [
                r.left as f32,
                r.top as f32,
                (r.right - r.left) as f32,
                (r.bottom - r.top) as f32,
            ];
        }
    }
    let [w, h] = primary_size();
    [0.0, 0.0, w, h - 48.0]
}

/// The virtual-key code of a talk key's main key (`Control+Space` -> Space).
pub fn main_vk(accelerator: &str) -> Option<u16> {
    let key = accelerator.rsplit('+').next()?.trim().to_ascii_uppercase();
    match key.as_str() {
        "SPACE" => Some(0x20),
        k if k.len() == 1 && k.chars().all(|c| c.is_ascii_alphanumeric()) => Some(k.as_bytes()[0] as u16),
        k if k.starts_with('F') => match k[1..].parse::<u16>() {
            Ok(n @ 1..=24) => Some(0x70 + n - 1),
            _ => None,
        },
        _ => None,
    }
}

/// Whether the key is physically down now. Push to talk reads the talk
/// key's release here, from the key itself, so a missed release event can
/// never leave the microphone recording.
pub fn key_down(vk: u16) -> bool {
    #[cfg(windows)]
    // SAFETY: plain state query.
    unsafe {
        use windows::Win32::UI::Input::KeyboardAndMouse::GetAsyncKeyState;
        return (GetAsyncKeyState(vk as i32) as u16 & 0x8000) != 0;
    }
    #[allow(unreachable_code)]
    false
}

/// The window in front now (0 when none), to give the front back later.
pub fn foreground() -> isize {
    #[cfg(windows)]
    // SAFETY: plain query.
    unsafe {
        return windows::Win32::UI::WindowsAndMessaging::GetForegroundWindow().0 as isize;
    }
    #[allow(unreachable_code)]
    0
}

/// The middle of the window in front, in physical screen pixels: where keys
/// and typed text go.
pub fn foreground_middle() -> Option<[f32; 2]> {
    #[cfg(windows)]
    // SAFETY: GetWindowRect writes into the RECT it is given.
    unsafe {
        use windows::Win32::Foundation::{HWND, RECT};
        use windows::Win32::UI::WindowsAndMessaging::GetWindowRect;
        let mut r = RECT::default();
        GetWindowRect(HWND(foreground() as *mut _), &mut r).ok()?;
        let middle = [(r.left + r.right) as f32 / 2.0, (r.top + r.bottom) as f32 / 2.0];
        let [x, y, w, h] = work_area();
        let seen = middle[0] >= x && middle[0] < x + w && middle[1] >= y && middle[1] < y + h;
        return seen.then_some(middle);
    }
    #[allow(unreachable_code)]
    None
}

/// Bring `window` (from [`foreground`]) back to the front, if it still exists.
/// Where the mouse cursor is, in physical screen pixels.
pub fn cursor_pos() -> Option<[f32; 2]> {
    #[cfg(windows)]
    // SAFETY: GetCursorPos writes into the POINT it is given.
    unsafe {
        use windows::Win32::Foundation::POINT;
        use windows::Win32::UI::WindowsAndMessaging::GetCursorPos;
        let mut p = POINT::default();
        GetCursorPos(&mut p).ok()?;
        Some([p.x as f32, p.y as f32])
    }
    #[cfg(not(windows))]
    None
}

pub fn set_foreground(window: isize) {
    #[cfg(windows)]
    // SAFETY: a stale handle fails harmlessly; IsWindow checks it first.
    unsafe {
        use windows::Win32::Foundation::HWND;
        use windows::Win32::UI::WindowsAndMessaging::{IsWindow, SetForegroundWindow};
        let h = HWND(window as *mut _);
        if window != 0 && IsWindow(Some(h)).as_bool() {
            let _ = SetForegroundWindow(h);
        }
    }
    #[cfg(not(windows))]
    let _ = window;
}

/// One Freefall per user session. The first one owns a named event; a second
/// launch (from the Start menu, search or a shortcut) finds it, sets it so
/// the first one shows its window, and exits. Some(event) for the first one.
pub enum Instance {
    First(isize),
    Second,
}

pub fn single_instance() -> Instance {
    #[cfg(windows)]
    // SAFETY: plain kernel object calls; the handle is kept for the
    // process's life (it is the "one Freefall" marker).
    unsafe {
        use windows::Win32::Foundation::{ERROR_ALREADY_EXISTS, GetLastError};
        use windows::Win32::System::Threading::{CreateEventW, SetEvent};
        use windows::Win32::UI::WindowsAndMessaging::{ASFW_ANY, AllowSetForegroundWindow};
        use windows::core::w;
        let Ok(event) = CreateEventW(None, false, false, w!("Local\\Apollo.App.Show")) else {
            return Instance::First(0); // cannot tell: run, as before
        };
        if GetLastError() == ERROR_ALREADY_EXISTS {
            // This launch came from the user, so it may hand the right to
            // come to the front to the Freefall that is already running.
            let _ = AllowSetForegroundWindow(ASFW_ANY);
            let _ = SetEvent(event);
            return Instance::Second;
        }
        return Instance::First(event.0 as isize);
    }
    #[allow(unreachable_code)]
    Instance::First(0)
}

/// Wait for later launches (in a thread of its own) and call `show` for each.
#[cfg(windows)]
pub fn on_launch_again(event: isize, show: impl Fn() + Send + 'static) {
    use windows::Win32::Foundation::{HANDLE, WAIT_OBJECT_0};
    use windows::Win32::System::Threading::{INFINITE, WaitForSingleObject};
    if event == 0 {
        return;
    }
    std::thread::spawn(move || {
        // SAFETY: the event handle lives as long as the process.
        while unsafe { WaitForSingleObject(HANDLE(event as *mut _), INFINITE) } == WAIT_OBJECT_0 {
            show();
        }
    });
}

#[cfg(not(windows))]
pub fn on_launch_again(_: isize, _: impl Fn() + Send + 'static) {}

/// Until when the main window may be in the picture, in milliseconds since
/// the first call here.
static SEEN_UNTIL: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

fn since_start() -> u64 {
    static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    START.get_or_init(std::time::Instant::now).elapsed().as_millis() as u64
}

/// "What do you see?": the main window is part of what the user sees ("Apollo
/// cannot see the window of its own app"). The cloud, the cards and the
/// questions stay out of the picture.
pub fn show_main_in_capture(how_long: std::time::Duration) {
    let until = since_start() + how_long.as_millis() as u64;
    SEEN_UNTIL.store(until, std::sync::atomic::Ordering::Relaxed);
    exclude_own_windows_from_capture();
}

/// The start of a window's title. Asked of Windows, not of the window: asking
/// a window of this app waits for the thread it belongs to, and an old-style
/// (ANSI) one answers with more characters than there is room for.
#[cfg(windows)]
fn title(h: windows::Win32::Foundation::HWND) -> String {
    let mut buf = [0u16; 64];
    // SAFETY: a valid out buffer; a stale handle yields 0 characters.
    let n = unsafe { windows::Win32::UI::WindowsAndMessaging::InternalGetWindowText(h, &mut buf) };
    String::from_utf16_lossy(&buf[..(n.max(0) as usize).min(buf.len())])
}

/// The model never sees the companion, the answer card or the panel. Its own
/// picture leaves them out (`win::clear`), and everyone else sees them: on
/// a stream there was nothing where Apollo was. Where that does not work, every
/// top-level window of this process is kept out of all screen capture
/// (`WDA_EXCLUDEFROMCAPTURE`), as the Mac app hides its own windows. Safe to
/// call again: windows that are as they should be are left alone. Returns how
/// many are hidden.
pub fn exclude_own_windows_from_capture() -> usize {
    #[cfg(windows)]
    {
        hide_own_windows(!freefall_windows::win::clear::works())
    }
    #[cfg(not(windows))]
    0
}

#[cfg(windows)]
fn hide_own_windows(hide: bool) -> usize {
    // For screenshots of Freefall itself (documentation, UI checks): leave
    // its windows visible to capture. Never set in normal use.
    if std::env::var("FREEFALL_SHOW_IN_CAPTURE").as_deref() == Ok("1") {
        return 0;
    }
    {
        use windows::Win32::Foundation::{HWND, LPARAM};
        use windows::Win32::System::Threading::GetCurrentProcessId;
        use windows::Win32::UI::WindowsAndMessaging::{
            EnumWindows, GetWindowDisplayAffinity, GetWindowThreadProcessId, SetWindowDisplayAffinity,
            WDA_EXCLUDEFROMCAPTURE, WDA_NONE,
        };
        use windows::core::BOOL;

        // Windows calls this, and a fault in here cannot be caught: it ends
        // the app at once (0.3.21 did). It only notes the windows.
        unsafe extern "system" fn each(h: HWND, all: LPARAM) -> BOOL {
            // SAFETY: `all` is the Vec below, alive for the call.
            unsafe { (*(all.0 as *mut Vec<HWND>)).push(h) };
            BOOL(1)
        }
        let mut all: Vec<HWND> = Vec::new();
        // SAFETY: the callback only touches `all`.
        unsafe {
            let _ = EnumWindows(Some(each), LPARAM(&raw mut all as isize));
        }
        let seen = since_start() < SEEN_UNTIL.load(std::sync::atomic::Ordering::Relaxed);
        let (mut count, mut main) = (0usize, None);
        for h in all {
            let (mut pid, mut now) = (0u32, 0u32);
            // SAFETY: a window that closed meanwhile only makes these fail.
            unsafe {
                GetWindowThreadProcessId(h, Some(&mut pid));
                if pid != GetCurrentProcessId() {
                    continue;
                }
                let hidden = GetWindowDisplayAffinity(h, &mut now).is_ok() && now == WDA_EXCLUDEFROMCAPTURE.0;
                let shown = seen && title(h) == "Apollo";
                if shown {
                    main = Some(h.0 as isize);
                }
                // Setting it again makes Windows redraw: a visible hitch.
                if shown || !hide {
                    if hidden {
                        let _ = SetWindowDisplayAffinity(h, WDA_NONE);
                    }
                    continue;
                }
                if hidden || SetWindowDisplayAffinity(h, WDA_EXCLUDEFROMCAPTURE).is_ok() {
                    count += 1;
                }
            }
        }
        freefall_windows::win::clear::show(main);
        count
    }
}

#[cfg(windows)]
struct Surface {
    id: String,
    point: windows::Win32::Foundation::POINT,
    window: isize,
}

#[cfg(windows)]
thread_local! {
    static SURFACE: std::cell::RefCell<Option<Surface>> = const { std::cell::RefCell::new(None) };
}

/// Called by the same engine thread as the synchronous confirmation handler.
#[cfg(windows)]
pub fn remember_surface(id: &str, point: Option<(f64, f64)>, drive: bool) {
    use windows::Win32::Foundation::POINT;
    use windows::Win32::UI::WindowsAndMessaging::WindowFromPoint;
    SURFACE.replace(point.filter(|_| drive).map(|(x, y)| {
        let point = POINT {
            x: x.floor() as i32,
            y: y.floor() as i32,
        };
        // SAFETY: read-only query, returning a handle for comparison only.
        let window = unsafe { WindowFromPoint(point) }.0 as isize;
        Surface {
            id: id.to_owned(),
            point,
            window,
        }
    }));
}

/// Wait until egui has destroyed the prompt before releasing any input.
#[cfg(windows)]
pub fn confirmation_closed(before: isize, id: Option<&str>) -> bool {
    use windows::Win32::UI::WindowsAndMessaging::WindowFromPoint;
    let surface = SURFACE.take().filter(|s| Some(s.id.as_str()) == id);
    use windows::Win32::Foundation::HWND;
    use windows::Win32::System::Threading::GetCurrentProcessId;
    use windows::Win32::UI::WindowsAndMessaging::{FindWindowW, GetWindowThreadProcessId};
    use windows::core::w;
    for _ in 0..60 {
        std::thread::sleep(std::time::Duration::from_millis(15));
        // SAFETY: only query HWND ownership. Never restore over a different app.
        unsafe {
            if FindWindowW(None, w!("Apollo needs your OK"))
                .is_ok_and(|window| windows::Win32::UI::WindowsAndMessaging::IsWindowVisible(window).as_bool())
            {
                continue;
            }
            let now = foreground();
            if now == before && now != 0 {
                return surface.is_none_or(|s| s.window != 0 && WindowFromPoint(s.point).0 as isize == s.window);
            }
            let mut id = 0;
            GetWindowThreadProcessId(HWND(now as *mut _), Some(&mut id));
            if now == 0 || id == GetCurrentProcessId() {
                set_foreground(before);
            } else {
                return false;
            }
        }
    }
    false
}

/// Winit enables WS_EX_LAYERED for click-through. Windows will not present
/// that layer until its alpha or color key has been initialized.
#[cfg(windows)]
pub fn present_companion() -> bool {
    present_layer(windows::core::w!("Apollo companion"))
}

/// His message boxes: see-through where there is no box, and a click on them
/// does not take the keyboard from the program the user is in. They have the
/// companion's title, the one GlazeWM's rule knows (it would tile a stranger),
/// so this looks at every window of that name.
#[cfg(windows)]
pub fn present_message() -> bool {
    use windows::Win32::Foundation::{HWND, LPARAM};
    use windows::Win32::UI::WindowsAndMessaging::{
        EnumWindows, GWL_EXSTYLE, GetWindowLongPtrW, GetWindowThreadProcessId, SetWindowLongPtrW, WS_EX_NOACTIVATE,
        WS_EX_TOOLWINDOW,
    };
    use windows::core::BOOL;
    extern "system" fn each(h: HWND, found: LPARAM) -> BOOL {
        // SAFETY: the list lives through the EnumWindows call that passes it.
        unsafe {
            let mut pid = 0;
            GetWindowThreadProcessId(h, Some(&mut pid));
            if pid == std::process::id() && title(h) == "Apollo companion" {
                (*(found.0 as *mut Vec<HWND>)).push(h);
            }
        }
        true.into()
    }
    let mut found: Vec<HWND> = Vec::new();
    // SAFETY: `each` only runs during the call; the windows are this process's own.
    unsafe {
        let _ = EnumWindows(Some(each), LPARAM(&raw mut found as isize));
        for &h in &found {
            clear_layer(h);
            let style = GetWindowLongPtrW(h, GWL_EXSTYLE);
            SetWindowLongPtrW(
                h,
                GWL_EXSTYLE,
                style | (WS_EX_NOACTIVATE.0 | WS_EX_TOOLWINDOW.0) as isize,
            );
        }
    }
    found.len() > 1
}

/// The same for the cursor's own window.
#[cfg(windows)]
pub fn present_cursor() -> bool {
    present_layer(windows::core::w!("Apollo answer"))
}

#[cfg(windows)]
fn present_layer(title: windows::core::PCWSTR) -> bool {
    use windows::Win32::System::Threading::GetCurrentProcessId;
    use windows::Win32::UI::WindowsAndMessaging::{FindWindowW, GetWindowThreadProcessId};
    // SAFETY: check ownership before changing this process's window.
    unsafe {
        let Ok(window) = FindWindowW(None, title) else {
            return false;
        };
        let mut pid = 0;
        GetWindowThreadProcessId(window, Some(&mut pid));
        if pid != GetCurrentProcessId() {
            return false;
        }
        clear_layer(window)
    }
}

/// Windows uses each pixel's own alpha in this window of this process.
#[cfg(windows)]
fn clear_layer(window: windows::Win32::Foundation::HWND) -> bool {
    use windows::Win32::Foundation::COLORREF;
    use windows::Win32::Graphics::Dwm::{DWM_BB_BLURREGION, DWM_BB_ENABLE, DWM_BLURBEHIND, DwmEnableBlurBehindWindow};
    use windows::Win32::Graphics::Gdi::{CreateRectRgn, DeleteObject};
    use windows::Win32::UI::WindowsAndMessaging::{LWA_ALPHA, SetLayeredWindowAttributes};
    // SAFETY: the caller's own window; the region is only read during the
    // call and freed after it.
    unsafe {
        // An empty blur region makes Windows use each pixel's own alpha. No
        // color key: with one, half-transparent pixels are mixed with black.
        let region = CreateRectRgn(0, 0, -1, -1);
        let blur = DWM_BLURBEHIND {
            dwFlags: DWM_BB_ENABLE | DWM_BB_BLURREGION,
            fEnable: true.into(),
            hRgnBlur: region,
            fTransitionOnMaximized: false.into(),
        };
        let clear = DwmEnableBlurBehindWindow(window, &blur).is_ok();
        let _ = DeleteObject(region.into());
        clear && SetLayeredWindowAttributes(window, COLORREF(0), 255, LWA_ALPHA).is_ok()
    }
}

/// A separate thread can exit even while the GUI, speech or a confirmation is blocked.
/// The client owns the input socket and the bundled brain's exit-on-EOF pipe.
#[cfg(windows)]
pub static ACTIVE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

#[cfg(windows)]
pub fn request_quit() {
    use windows::Win32::System::Threading::{CreateEventW, SetEvent};
    use windows::core::w;
    // SAFETY: local named event, no external buffers. The short-lived launcher exits next.
    unsafe {
        if let Ok(event) = CreateEventW(None, false, false, w!("Local\\Apollo.App.Quit")) {
            let _ = SetEvent(event);
        }
    }
}

#[cfg(windows)]
pub fn watch_emergency_exit() {
    use std::time::{Duration, Instant};
    use windows::Win32::Foundation::WAIT_OBJECT_0;
    use windows::Win32::System::Threading::{CreateEventW, WaitForSingleObject};
    use windows::core::w;
    std::thread::spawn(|| {
        // SAFETY: handle owned for the lifetime of this process.
        let event = unsafe { CreateEventW(None, false, false, w!("Local\\Apollo.App.Quit")) }.ok();
        let mut down = false;
        let mut first: Option<Instant> = None;
        loop {
            let quit = if let Some(handle) = event {
                // SAFETY: handle is held by this thread until process exit.
                unsafe { WaitForSingleObject(handle, 15) == WAIT_OBJECT_0 }
            } else {
                std::thread::sleep(Duration::from_millis(15));
                false
            };
            if quit || (key_down(0x11) && key_down(0x12) && key_down(0x7b)) {
                std::process::exit(0);
            }
            let esc = key_down(0x1b);
            if !ACTIVE.load(std::sync::atomic::Ordering::Relaxed) {
                first = None;
            } else if esc && !down {
                if first.is_some_and(|t| t.elapsed() <= Duration::from_millis(800)) {
                    std::process::exit(0);
                }
                first = Some(Instant::now());
            }
            down = esc;
        }
    });
}

/// The date and time here, as a file name: "2026-12-22 04-17-51".
pub fn local_time() -> String {
    // SAFETY: a plain query.
    let t = unsafe { windows::Win32::System::SystemInformation::GetLocalTime() };
    format!(
        "{:04}-{:02}-{:02} {:02}-{:02}-{:02}",
        t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond
    )
}

#[cfg(test)]
pub(crate) mod tests {
    /// Two hidden windows of this process: a long title, and the app's own.
    pub(crate) fn old_style_windows() -> (isize, isize) {
        use windows::Win32::Foundation::{HWND, LPARAM, LRESULT, WPARAM};
        use windows::Win32::UI::WindowsAndMessaging::*;
        use windows::core::{PCSTR, s};

        unsafe extern "system" fn plain(h: HWND, m: u32, w: WPARAM, l: LPARAM) -> LRESULT {
            // SAFETY: passed on as it came.
            unsafe { DefWindowProcA(h, m, w, l) }
        }
        let (tx, rx) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let class = WNDCLASSA {
                lpfnWndProc: Some(plain),
                lpszClassName: s!("apollo_test_old_style"),
                ..Default::default()
            };
            // SAFETY: windows of this thread, never shown.
            unsafe {
                RegisterClassA(&class);
                let make = |title: PCSTR| {
                    let style = WINDOW_STYLE::default();
                    CreateWindowExA(
                        Default::default(),
                        class.lpszClassName,
                        title,
                        style,
                        0,
                        0,
                        9,
                        9,
                        None,
                        None,
                        None,
                        None,
                    )
                    .unwrap()
                };
                let long = make(s!(
                    "A hidden window with a title far longer than any room given for the title of a window"
                ));
                let main = make(s!("Apollo"));
                tx.send((long.0 as isize, main.0 as isize)).unwrap();
                let mut m = MSG::default();
                while GetMessageA(&mut m, None, 0, 0).as_bool() {
                    DispatchMessageA(&m);
                }
            }
        });
        rx.recv().unwrap()
    }

    /// 0.3.21 closed at "do you see the screen?": a hidden old-style window of
    /// the app said its title was longer than the room given for it.
    #[test]
    fn a_look_at_its_own_window_survives_old_style_windows() {
        use windows::Win32::Foundation::HWND;
        use windows::Win32::UI::WindowsAndMessaging::*;

        let (long, main) = old_style_windows();
        let hidden = |h: isize| {
            let mut now = 0u32;
            // SAFETY: a query on a window of this process.
            unsafe { GetWindowDisplayAffinity(HWND(h as *mut _), &mut now) }.unwrap();
            now == WDA_EXCLUDEFROMCAPTURE.0
        };
        // Where its own picture cannot leave them out, they are hidden from all.
        assert!(super::hide_own_windows(true) >= 2);
        assert!(hidden(long) && hidden(main));
        super::show_main_in_capture(std::time::Duration::from_millis(2000));
        super::hide_own_windows(true);
        assert!(hidden(long) && !hidden(main), "only the main window is in the picture");
        std::thread::sleep(std::time::Duration::from_millis(2100));
        super::hide_own_windows(true);
        assert!(hidden(long) && hidden(main), "and only for the look");
        // Otherwise everyone sees them, on a stream too.
        super::hide_own_windows(false);
        assert!(!hidden(long) && !hidden(main));
    }

    #[test]
    fn talk_keys_map_to_their_main_key() {
        assert_eq!(super::main_vk("Control+Space"), Some(0x20));
        assert_eq!(super::main_vk("Control+Shift+Space"), Some(0x20));
        assert_eq!(super::main_vk("F8"), Some(0x77));
        assert_eq!(super::main_vk("Alt+K"), Some(b'K' as u16));
        assert_eq!(super::main_vk("Control+Nope"), None);
    }
}
