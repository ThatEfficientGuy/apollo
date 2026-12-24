//! The screen without this program's own windows, while everyone else still
//! sees them: a stream on Discord showed nothing where Apollo was, since its
//! windows were kept out of every capture (`WDA_EXCLUDEFROMCAPTURE`).
//!
//! Windows' magnifier can leave windows out of what it draws, and shows what
//! is behind them. A magnifier nobody sees draws the monitor and hands the
//! pixels over. It lives on a thread of its own that answers its messages.
//! Where it does not work, the windows are hidden from capture as before
//! (`works` is false).

use std::cell::RefCell;
use std::collections::HashMap;
use std::sync::atomic::{AtomicIsize, AtomicU32, Ordering};
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Mutex, OnceLock};
use std::time::Duration;

use windows::Win32::Foundation::{HWND, LPARAM, RECT, WPARAM};
use windows::Win32::Graphics::Gdi::HRGN;
use windows::Win32::System::Threading::{GetCurrentProcessId, GetCurrentThreadId};
use windows::Win32::UI::Magnification::{
    MAGIMAGEHEADER, MW_FILTERMODE_EXCLUDE, MagInitialize, MagSetImageScalingCallback, MagSetWindowFilterList,
    MagSetWindowSource, WC_MAGNIFIERW,
};
use windows::Win32::UI::WindowsAndMessaging::{
    CreateWindowExW, DestroyWindow, DispatchMessageW, EnumWindows, GetMessageW, GetWindowRect,
    GetWindowThreadProcessId, IsWindowVisible, MSG, PM_NOREMOVE, PeekMessageW, PostThreadMessageW, SW_HIDE, ShowWindow,
    WM_APP, WS_CHILD, WS_EX_LAYERED, WS_VISIBLE,
};
use windows::core::{BOOL, w};

use crate::frame::Bgra;

const WAIT: Duration = Duration::from_millis(1500);
/// So many failures in a row, and the windows are hidden from capture again.
const GIVE_UP: u32 = 3;

struct Ask {
    rect: [i32; 4],
    answer: Sender<Option<Bgra>>,
}

struct Viewer {
    thread: u32,
    asks: Sender<Ask>,
}

static FAILED: AtomicU32 = AtomicU32::new(0);
/// A window of this program that belongs in the picture for now: the main one,
/// when the user asks what Apollo sees.
static SHOWN: AtomicIsize = AtomicIsize::new(0);

pub fn show(window: Option<isize>) {
    SHOWN.store(window.unwrap_or(0), Ordering::Relaxed);
}

thread_local! {
    static DRAWN: RefCell<Option<Bgra>> = const { RefCell::new(None) };
}

/// Windows hands the drawn pixels over in the middle of `MagSetWindowSource`.
/// It only copies them: a fault in here would end the program.
unsafe extern "system" fn drawn(
    _: HWND,
    src: *mut core::ffi::c_void,
    head: MAGIMAGEHEADER,
    _: *mut core::ffi::c_void,
    _: MAGIMAGEHEADER,
    _: RECT,
    _: RECT,
    _: HRGN,
) -> BOOL {
    let (stride, height) = (head.stride as usize, head.height as usize);
    let img = if src.is_null() || head.width == 0 || height == 0 || stride < head.width as usize * 4 {
        None
    } else {
        // SAFETY: Windows owns `stride * height` bytes from `offset` for this call.
        let bytes =
            unsafe { std::slice::from_raw_parts((src as *const u8).add(head.offset as usize), stride * height) };
        Bgra::from_rows(head.width, head.height, stride, bytes).ok()
    };
    let _ = DRAWN.try_with(|d| {
        if let Ok(mut d) = d.try_borrow_mut() {
            *d = img;
        }
    });
    BOOL(1)
}

unsafe extern "system" fn collect(h: HWND, all: LPARAM) -> BOOL {
    // SAFETY: `all` is the Vec in `own_windows`, alive for the call.
    unsafe { (*(all.0 as *mut Vec<HWND>)).push(h) };
    BOOL(1)
}

/// The windows of this program that are on the screen.
fn own_windows() -> Vec<HWND> {
    let mut all: Vec<HWND> = Vec::new();
    // SAFETY: the callback only pushes into `all`; a window that closed
    // meanwhile only makes the queries fail.
    unsafe {
        let _ = EnumWindows(Some(collect), LPARAM(&raw mut all as isize));
        let (me, shown) = (GetCurrentProcessId(), SHOWN.load(Ordering::Relaxed));
        all.retain(|h| {
            let mut pid = 0;
            GetWindowThreadProcessId(*h, Some(&mut pid));
            pid == me && h.0 as isize != shown && IsWindowVisible(*h).as_bool()
        });
    }
    all
}

/// The hidden window that holds the magnifiers. None: this Windows has none.
fn host() -> Option<HWND> {
    // SAFETY: plain window creation on this thread, which reads their messages.
    unsafe {
        MagInitialize().ok().ok()?;
        let host = CreateWindowExW(
            WS_EX_LAYERED,
            w!("Static"),
            w!(""),
            Default::default(),
            0,
            0,
            0,
            0,
            None,
            None,
            None,
            None,
        )
        .ok()?;
        let _ = ShowWindow(host, SW_HIDE);
        Some(host)
    }
}

/// A magnifier for pictures of this size. Never resized: Windows' own code
/// falls over when one that has drawn already gets another size.
fn magnifier(host: HWND, (width, height): (i32, i32)) -> Option<HWND> {
    // SAFETY: as above; `host` is this thread's.
    unsafe {
        let view = CreateWindowExW(
            Default::default(),
            WC_MAGNIFIERW,
            w!(""),
            WS_CHILD | WS_VISIBLE,
            0,
            0,
            width,
            height,
            Some(host),
            None,
            None,
            None,
        )
        .ok()?;
        // Called deprecated, and still what browsers use to leave windows out
        // of a shared screen.
        MagSetImageScalingCallback(view, Some(drawn)).ok().ok()?;
        Some(view)
    }
}

type Views = HashMap<(i32, i32), HWND>;

fn draw(host: HWND, views: &mut Views, [left, top, right, bottom]: [i32; 4]) -> Option<Bgra> {
    let size = (right - left, bottom - top);
    if size.0 <= 0 || size.1 <= 0 {
        return None;
    }
    let view = match views.get(&size) {
        Some(v) => *v,
        None => {
            if views.len() > 3 {
                for (_, old) in views.drain() {
                    // SAFETY: made by this thread.
                    let _ = unsafe { DestroyWindow(old) };
                }
            }
            let v = magnifier(host, size)?;
            views.insert(size, v);
            v
        }
    };
    let mut out = own_windows();
    out.push(host); // an empty list would leave the one before it in force
    DRAWN.with(|d| d.borrow_mut().take());
    // SAFETY: calls on this thread's own magnifier; the list lives through them.
    unsafe {
        MagSetWindowFilterList(view, MW_FILTERMODE_EXCLUDE, out.len() as i32, out.as_mut_ptr())
            .ok()
            .ok()?;
        MagSetWindowSource(
            view,
            RECT {
                left,
                top,
                right,
                bottom,
            },
        )
        .ok()
        .ok()?;
    }
    let img = DRAWN.with(|d| d.borrow_mut().take())?;
    // Another size than asked for would put every click in the wrong place.
    (img.width as i32 == size.0 && img.height as i32 == size.1).then_some(img)
}

fn viewer() -> Option<&'static Mutex<Viewer>> {
    static VIEWER: OnceLock<Option<Mutex<Viewer>>> = OnceLock::new();
    VIEWER
        .get_or_init(|| {
            let (asks, rx): (Sender<Ask>, Receiver<Ask>) = channel();
            let (ready, started) = channel();
            std::thread::Builder::new()
                .name("freefall-clear-view".into())
                .spawn(move || {
                    let mut m = MSG::default();
                    // SAFETY: a message loop of this thread; the first look
                    // makes its queue, so that no wake-up is lost.
                    unsafe {
                        let _ = PeekMessageW(&mut m, None, 0, 0, PM_NOREMOVE);
                        let host = host();
                        let _ = ready.send(host.map(|_| GetCurrentThreadId()));
                        let Some(host) = host else { return };
                        let mut views = Views::new();
                        while GetMessageW(&mut m, None, 0, 0).0 > 0 {
                            DispatchMessageW(&m);
                            while let Ok(ask) = rx.try_recv() {
                                let _ = ask.answer.send(draw(host, &mut views, ask.rect));
                            }
                        }
                    }
                })
                .ok()?;
            let thread = started.recv_timeout(WAIT).ok()??;
            Some(Mutex::new(Viewer { thread, asks }))
        })
        .as_ref()
}

fn ask(rect: [i32; 4]) -> Option<Bgra> {
    let (answer, got) = channel();
    {
        let v = viewer()?.lock().ok()?;
        v.asks.send(Ask { rect, answer }).ok()?;
        // SAFETY: wakes the loop above.
        unsafe { PostThreadMessageW(v.thread, WM_APP, WPARAM(0), LPARAM(0)) }.ok()?;
    }
    got.recv_timeout(WAIT).ok()?
}

/// The screen inside `rect` (`[left, top, right, bottom]`, physical pixels)
/// without this program's windows. None: take the ordinary picture.
pub fn picture(rect: [i32; 4]) -> Option<Bgra> {
    if !works() {
        return None;
    }
    let img = ask(rect);
    if img.is_some() {
        FAILED.store(0, Ordering::Relaxed);
    } else {
        FAILED.fetch_add(1, Ordering::Relaxed);
    }
    // With the monitor asleep or switched off the magnifier draws nothing but
    // black, and he answered that he saw an empty screen.
    if img.as_ref().is_some_and(black)
        && let Some(mut other) = super::sight::copied(rect)
    {
        for h in own_windows() {
            let mut r = RECT::default();
            // SAFETY: a valid out pointer; a window that closed only fails.
            if unsafe { GetWindowRect(h, &mut r) }.is_ok() {
                blacken(
                    &mut other,
                    [r.left - rect[0], r.top - rect[1], r.right - rect[0], r.bottom - rect[1]],
                );
            }
        }
        if !black(&other) {
            return Some(other);
        }
    }
    img
}

/// Nothing on it, looked at in every sixteenth row and column.
fn black(img: &Bgra) -> bool {
    let row = img.width as usize * 4;
    row > 0
        && img
            .data
            .chunks_exact(row)
            .step_by(16)
            .all(|r| r.chunks_exact(4).step_by(16).all(|p| p[..3].iter().all(|v| *v < 3)))
}

fn blacken(img: &mut Bgra, [left, top, right, bottom]: [i32; 4]) {
    let (w, h) = (img.width as i32, img.height as i32);
    let (left, right) = (left.clamp(0, w) as usize * 4, right.clamp(0, w) as usize * 4);
    for y in top.clamp(0, h)..bottom.clamp(0, h) {
        let row = y as usize * w as usize * 4;
        if left < right {
            img.data[row + left..row + right].fill(0);
        }
    }
}

/// Whether this program can leave itself out of its own picture, and may so be
/// seen by everyone else's.
pub fn works() -> bool {
    static FIRST: OnceLock<bool> = OnceLock::new();
    *FIRST.get_or_init(|| ask([0, 0, 64, 64]).is_some()) && FAILED.load(Ordering::Relaxed) < GIVE_UP
}

#[cfg(test)]
mod tests {
    use super::*;
    use windows::Win32::Graphics::Gdi::{GetDC, GetPixel, ReleaseDC};
    use windows::Win32::UI::WindowsAndMessaging::{
        WINDOW_STYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_POPUP,
    };

    #[test]
    fn a_black_picture_is_known_and_windows_are_blackened() {
        let mut img = Bgra {
            width: 64,
            height: 48,
            data: vec![0; 64 * 48 * 4],
        };
        assert!(black(&img));
        img.data.fill(90);
        assert!(!black(&img));
        blacken(&mut img, [-5, -5, 32, 24]);
        assert!(!black(&img) && img.data[0] == 0 && img.data[33 * 4] == 90 && img.data[24 * 64 * 4] == 90);
        blacken(&mut img, [30, -9, 900, 900]);
        blacken(&mut img, [0, 20, 40, 48]);
        blacken(&mut img, [50, 10, 20, 12]); // nothing: the wrong way round
        assert!(black(&img));
    }

    /// What any other program sees at a point: red, green, blue.
    fn others_see(x: i32, y: i32) -> [u8; 3] {
        // SAFETY: a plain read of the screen.
        let c = unsafe {
            let dc = GetDC(None);
            let c = GetPixel(dc, x, y).0;
            ReleaseDC(None, dc);
            c
        };
        [c as u8, (c >> 8) as u8, (c >> 16) as u8]
    }

    fn at(img: &Bgra, x: usize, y: usize) -> [u8; 3] {
        let i = (y * img.width as usize + x) * 4;
        [img.data[i + 2], img.data[i + 1], img.data[i]]
    }

    /// `cargo test -p freefall-windows left_out -- --ignored --nocapture`:
    /// shows a small square for a second and takes the focus from nothing.
    #[test]
    #[ignore = "needs a real desktop"]
    fn its_own_window_is_left_out_and_others_see_it() {
        super::super::init().unwrap();
        assert!(works(), "the magnifier works here");
        let (mut behind, mut colours) = (Vec::new(), Vec::new());
        for style in [6, 5] {
            // SS_WHITERECT, SS_GRAYRECT
            // SAFETY: a window of this thread, closed below.
            let h = unsafe {
                CreateWindowExW(
                    WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                    w!("Static"),
                    w!(""),
                    WS_POPUP | WS_VISIBLE | WINDOW_STYLE(style),
                    300,
                    300,
                    90,
                    90,
                    None,
                    None,
                    None,
                    None,
                )
            }
            .unwrap();
            let mut m = MSG::default();
            for _ in 0..12 {
                // SAFETY: this thread's own messages.
                unsafe {
                    while PeekMessageW(&mut m, None, 0, 0, windows::Win32::UI::WindowsAndMessaging::PM_REMOVE).as_bool()
                    {
                        DispatchMessageW(&m);
                    }
                }
                std::thread::sleep(Duration::from_millis(25));
            }
            let t = std::time::Instant::now();
            let without = picture([0, 0, 1280, 720]).unwrap();
            let took = t.elapsed();
            show(Some(h.0 as isize));
            let with = picture([0, 0, 1280, 720]).unwrap();
            show(None);
            println!(
                "others {:?}, asked for {:?}, left out {:?}, {took:?}",
                others_see(345, 345),
                at(&with, 345, 345),
                at(&without, 345, 345)
            );
            colours.push(others_see(345, 345));
            assert_eq!(
                at(&with, 345, 345),
                others_see(345, 345),
                "in the picture when the user asks for it"
            );
            behind.push(at(&without, 345, 345));
            // SAFETY: made above.
            unsafe { DestroyWindow(h) }.unwrap();
        }
        assert_ne!(colours[0], colours[1], "others see each of them");
        // Many in a row, of two sizes: never nothing, never slow.
        let t = std::time::Instant::now();
        for i in 0..40 {
            assert!(
                picture(if i % 9 == 0 {
                    [0, 0, 640, 480]
                } else {
                    [0, 0, 1280, 720]
                })
                .is_some()
            );
        }
        println!("40 pictures in {:?}", t.elapsed());
        assert_eq!(behind[0], behind[1], "what is behind them, whatever their colour");
    }
}
