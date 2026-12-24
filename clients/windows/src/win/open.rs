//! Run a checked open request. Only a web link goes to a bound executable.

use std::ffi::{OsStr, OsString};
use std::os::windows::ffi::OsStringExt;
use std::path::PathBuf;
use std::process::Command;

use freefall_client_core::privacy::TargetBinding;
use windows::Win32::System::Com::CoTaskMemFree;
use windows::Win32::UI::Shell::{
    BHID_EnumItems, FOLDERID_AppsFolder, FOLDERID_CommonPrograms, FOLDERID_Desktop, FOLDERID_Documents,
    FOLDERID_Downloads, FOLDERID_Music, FOLDERID_Pictures, FOLDERID_Programs, FOLDERID_PublicDesktop, FOLDERID_Videos,
    IEnumShellItems, IShellItem, KF_FLAG_DEFAULT, SHGetKnownFolderItem, SHGetKnownFolderPath, SIGDN_NORMALDISPLAY,
    SIGDN_PARENTRELATIVEPARSING, ShellExecuteW,
};
use windows::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;
use windows::core::{GUID, HSTRING, w};

use super::probe;
use crate::open::{self, Action, Folder};

fn known_path(id: &GUID) -> Result<PathBuf, String> {
    // SAFETY: the shell returns a terminated string owned by the caller.
    // Copy it before freeing the allocation, including non-Unicode paths.
    unsafe {
        let path = SHGetKnownFolderPath(id, KF_FLAG_DEFAULT, None).map_err(|_| "open_not_found")?;
        let owned = OsString::from_wide(path.as_wide());
        CoTaskMemFree(Some(path.0.cast()));
        Ok(owned.into())
    }
}

/// The packaged (Store) app Windows lists under exactly this name: its
/// application ID as Windows gives it, never made from the request.
fn store_app(name: &str) -> Option<OsString> {
    let name = name.trim().to_lowercase();
    // SAFETY: COM is initialized on this thread (win/mod.rs). Each string is
    // copied, then freed.
    unsafe {
        let text = |item: &IShellItem, kind| {
            let raw = item.GetDisplayName(kind).ok()?;
            let text = raw.to_string().ok();
            CoTaskMemFree(Some(raw.0.cast()));
            text
        };
        let apps: IShellItem = SHGetKnownFolderItem(&FOLDERID_AppsFolder, KF_FLAG_DEFAULT, None).ok()?;
        let list: IEnumShellItems = apps.BindToHandler(None, &BHID_EnumItems).ok()?;
        loop {
            let mut one = [None];
            let mut got = 0;
            if list.Next(&mut one, Some(&mut got)).is_err() || got == 0 {
                return None;
            }
            let item = one[0].take()?;
            if text(&item, SIGDN_NORMALDISPLAY).is_none_or(|t| t.trim().to_lowercase() != name) {
                continue;
            }
            // Others in this list have a shortcut, or are web links.
            let id = text(&item, SIGDN_PARENTRELATIVEPARSING)?;
            if id.contains('!') && !id.contains(['/', '\\', ':']) {
                return Some(format!("shell:AppsFolder\\{id}").into());
            }
        }
    }
}

fn shell_open(target: &OsStr) -> Result<(), String> {
    let file = HSTRING::from(target);
    // SAFETY: both strings live through the call. No arguments or working directory.
    let result = unsafe { ShellExecuteW(None, w!("open"), &file, None, None, SW_SHOWNORMAL) };
    // ShellExecute returns a status code disguised as an instance handle.
    if result.0 as isize <= 32 {
        return Err("open_failed".into());
    }
    Ok(())
}

pub fn run(target: &str, bound: Option<TargetBinding>) -> Result<&'static str, String> {
    // Drive mode: an app that is already running is brought forward, never
    // started a second time, with or without a Start menu entry.
    let name = target.trim();
    if bound.is_none() && !name.contains(':') && open::known_folder(name).is_none() {
        let raws = probe::raw_windows();
        if let Some(window) = crate::winlist::running_app_window(&raws, name, &probe::image_path) {
            return Ok(if bring_forward(window) {
                "app-focused"
            } else {
                return Err("open_focus_failed".into());
            });
        }
    }
    // The Start menu and the desktop, the user's own and everybody's.
    let menus = [
        (FOLDERID_CommonPrograms, true),
        (FOLDERID_Programs, true),
        (FOLDERID_Desktop, false),
        (FOLDERID_PublicDesktop, false),
    ]
    .iter()
    .filter_map(|(id, deep)| {
        Some(open::Place {
            dir: known_path(id).ok()?,
            deep: *deep,
        })
    });
    let desktop_chat = bound.is_none() && name.eq_ignore_ascii_case("ChatGPT");
    let action = match open::resolve(target, bound, probe::image_path, probe::start_time, menus) {
        // The packaged desktop app has no .lnk on some Windows installs.
        // Its fixed application ID selects App, never a user-supplied shell path.
        Err(e) if desktop_chat && e == "open_not_found" => {
            shell_open(OsStr::new(r"shell:AppsFolder\OpenAI.Codex_2p2nqsd0c76g0!App"))?;
            return Ok("app");
        }
        Err("open_not_found") if bound.is_none() => {
            let homes = ["ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"]
                .iter()
                .filter_map(std::env::var_os)
                .map(PathBuf::from)
                .chain(std::env::var_os("LOCALAPPDATA").map(|d| PathBuf::from(d).join("Programs")));
            let program = store_app(name).or_else(|| open::program_in(name, homes).map(Into::into));
            shell_open(&program.ok_or("open_not_found")?)?;
            return Ok("app");
        }
        other => other?,
    };
    match action {
        Action::DefaultBrowser => {
            shell_open(OsStr::new(target))?;
            Ok("url")
        }
        Action::Browser(image) => {
            let binding = bound.ok_or("off_target_app")?;
            if super::bridge::restricted(binding)? {
                let ok = super::bridge::exchange(target, binding)?;
                return Ok(if ok { "url-verified" } else { "url" });
            }
            Command::new(image).arg(target).spawn().map_err(|_| "open_failed")?;
            Ok("url")
        }
        Action::AlreadyOpen => Ok("app-open"),
        Action::Folder(folder) => {
            let id = match folder {
                Folder::Downloads => FOLDERID_Downloads,
                Folder::Documents => FOLDERID_Documents,
                Folder::Desktop => FOLDERID_Desktop,
                Folder::Pictures => FOLDERID_Pictures,
                Folder::Music => FOLDERID_Music,
                Folder::Videos => FOLDERID_Videos,
            };
            shell_open(known_path(&id)?.as_os_str())?;
            Ok("folder")
        }
        Action::Shortcut(path) => {
            shell_open(path.as_os_str())?;
            Ok("app")
        }
    }
}

/// Make `window` the foreground window. Windows lets a program do that only
/// in some cases, so when the plain call is refused, input is shared with the
/// thread that owns the foreground for a moment (the usual way to do it).
/// GlazeWM then shows the window's workspace.
pub(super) fn bring_forward(window: isize) -> bool {
    use windows::Win32::Foundation::HWND;
    use windows::Win32::System::Threading::{AttachThreadInput, GetCurrentThreadId};
    use windows::Win32::UI::WindowsAndMessaging::{
        BringWindowToTop, GetForegroundWindow, GetWindowThreadProcessId, IsIconic, IsWindow, SW_RESTORE,
        SetForegroundWindow, ShowWindow,
    };
    // SAFETY: plain window calls on a handle IsWindow checked; a handle that
    // goes stale meanwhile makes them fail harmlessly.
    unsafe {
        let h = HWND(window as *mut _);
        if !IsWindow(Some(h)).as_bool() {
            return false;
        }
        if IsIconic(h).as_bool() {
            let _ = ShowWindow(h, SW_RESTORE);
        }
        // The window takes a moment to be the one in front, more when GlazeWM
        // has to show its workspace first. Looked at once, it was reported as
        // "Windows did not bring it to the front" (user report).
        let arrived = |most: u64| {
            let until = std::time::Instant::now() + std::time::Duration::from_millis(most);
            while GetForegroundWindow() != h {
                if std::time::Instant::now() > until {
                    return false;
                }
                std::thread::sleep(std::time::Duration::from_millis(10));
            }
            true
        };
        if SetForegroundWindow(h).as_bool() && arrived(400) {
            return true;
        }
        let front = GetWindowThreadProcessId(GetForegroundWindow(), None);
        let me = GetCurrentThreadId();
        if front == 0 || front == me || !AttachThreadInput(me, front, true).as_bool() {
            return false;
        }
        let _ = BringWindowToTop(h);
        let _ = SetForegroundWindow(h);
        let _ = AttachThreadInput(me, front, false);
        arrived(400)
    }
}

#[cfg(test)]
mod tests {
    /// Reads the Windows app list; opens nothing.
    #[test]
    fn store_apps_are_found_by_their_exact_name() {
        super::super::init().unwrap();
        // SAFETY: as in `store_app`.
        assert_eq!(super::store_app("no app has this name"), None);
        assert_eq!(super::store_app(""), None);
        let found = super::store_app("Settings").or_else(|| super::store_app("Paramètres"));
        if let Some(id) = found {
            assert!(id.to_string_lossy().starts_with(r"shell:AppsFolder\"));
        }
    }

    /// Opens a real page in the default browser: `cargo test -p freefall-windows -- --ignored live_open`.
    #[test]
    #[ignore = "requires paired isolated Brave"]
    fn live_bound_tab() {
        let pid = std::env::var("FREEFALL_TEST_PID").unwrap().parse().unwrap();
        let binding = super::TargetBinding {
            pid,
            start_time: super::probe::start_time(pid).unwrap(),
        };
        let url = std::env::var("FREEFALL_TEST_URL").unwrap();
        assert_eq!(super::run(&url, Some(binding)), Ok("url-verified"));
    }

    /// Starts the test window, minimizes it, then opens it by name: it must
    /// come back to the front instead of a second copy starting.
    /// `cargo test -p freefall-windows -- --ignored live_open_running`.
    #[test]
    #[ignore = "shows the test window"]
    fn live_open_running_app_brings_it_forward() {
        use windows::Win32::UI::WindowsAndMessaging::{
            FindWindowW, GetForegroundWindow, GetWindowThreadProcessId, SW_MINIMIZE, ShowWindow,
        };
        // The test window is built beside this test binary's folder (target\debug).
        let fixture = std::env::current_exe()
            .unwrap()
            .ancestors()
            .map(|d| d.join("freefall-fixture.exe"))
            .find(|p| p.is_file())
            .expect("build the test window first: cargo build -p freefall-windows --bins");
        let mut child = std::process::Command::new(fixture)
            .stdout(std::process::Stdio::piped())
            .spawn()
            .unwrap_or_else(|e| panic!("spawn {e}"));
        std::thread::sleep(std::time::Duration::from_millis(1500));
        // SAFETY: plain window calls on the test window.
        let h = unsafe { FindWindowW(windows::core::w!("FreefallFixture"), None) }.unwrap();
        unsafe {
            let _ = ShowWindow(h, SW_MINIMIZE);
        }
        std::thread::sleep(std::time::Duration::from_millis(500));
        let result = super::run("freefall-fixture", None);
        std::thread::sleep(std::time::Duration::from_millis(300));
        let mut pid = 0;
        // SAFETY: reading the foreground window's process id.
        unsafe { GetWindowThreadProcessId(GetForegroundWindow(), Some(&mut pid)) };
        let _ = child.kill();
        let _ = child.wait();
        assert_eq!(result, Ok("app-focused"));
        assert_eq!(pid, child.id(), "the test window is in front");
    }

    #[test]
    #[ignore = "opens a browser tab"]
    fn live_open_a_web_page() {
        assert_eq!(super::run("https://www.youtube.com", None), Ok("url"));
    }
}
