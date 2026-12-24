//! The menus of the program in front, when they are Windows' own (Notepad,
//! Notepad++, 7-Zip...): every entry with its tick, read without opening
//! one, and an entry chosen the way a click chooses it. The brain picks the
//! entry by its words and asks the user first where that is needed.

use serde_json::{Value, json};
use windows::Win32::Foundation::{HWND, LPARAM, WPARAM};
use windows::Win32::UI::WindowsAndMessaging::{
    GW_OWNER, GetClassNameW, GetForegroundWindow, GetMenu, GetMenuItemCount, GetMenuItemInfoW, GetWindow, HMENU,
    MENUITEMINFOW, MFS_CHECKED, MFS_DISABLED, MFT_SEPARATOR, MIIM_FTYPE, MIIM_ID, MIIM_STATE, MIIM_STRING,
    MIIM_SUBMENU, PostMessageW, SMTO_ABORTIFHUNG, SendMessageTimeoutW, WM_COMMAND, WM_INITMENU, WM_INITMENUPOPUP,
};
use windows::core::PWSTR;

use super::probe;

/// More entries than any program has; a broken menu ends here.
const MOST: usize = 3000;

pub fn run(args: &[&str]) -> Result<Value, String> {
    // SAFETY: reads which window is in front.
    let h = unsafe { GetForegroundWindow() };
    match args {
        ["list"] => Ok(json!({"entries": list(h)?, "program": program(h), "window": h.0 as isize})),
        // The words are sent back too: an entry that is another one by now
        // (another program came to the front) is not chosen.
        ["pick", id, path] => {
            let id: u32 = id.parse().map_err(|_| "unknown_request")?;
            let entry = list(h)?
                .into_iter()
                .find(|e| e["id"] == json!(id) && e["path"] == json!(path))
                .ok_or("not_there")?;
            if entry["off"] == json!(true) {
                return Err("disabled".into());
            }
            // SAFETY: what a click in the menu posts.
            unsafe { PostMessageW(Some(h), WM_COMMAND, WPARAM(id as usize), LPARAM(0)) }.map_err(|_| "refused")?;
            Ok(json!({"path": path}))
        }
        ["dismiss", owner] => {
            // Only a dialog of that very program, and only what Cancel does.
            let owner: isize = owner.parse().map_err(|_| "unknown_request")?;
            let mut class = [0u16; 16];
            // SAFETY: reads, and what a click on Cancel posts.
            unsafe {
                let len = GetClassNameW(h, &mut class) as usize;
                let of = GetWindow(h, GW_OWNER).map(|w| w.0 as isize).unwrap_or(0);
                if String::from_utf16_lossy(&class[..len]) != "#32770" || of != owner {
                    return Err("not_there".into());
                }
                PostMessageW(Some(h), WM_COMMAND, WPARAM(2), LPARAM(0)).map_err(|_| "refused")?;
            }
            Ok(json!({}))
        }
        _ => Err("unknown_request".into()),
    }
}

fn program(h: HWND) -> Option<String> {
    let mut pid = 0u32;
    // SAFETY: reads.
    unsafe { windows::Win32::UI::WindowsAndMessaging::GetWindowThreadProcessId(h, Some(&mut pid)) };
    probe::image_path(pid).and_then(|p| p.rsplit('\\').next().map(str::to_lowercase))
}

fn list(h: HWND) -> Result<Vec<Value>, String> {
    // SAFETY: menus are shared by all programs of a desktop, for reading.
    let bar = unsafe { GetMenu(h) };
    if bar.is_invalid() {
        return Err("no_menu".into());
    }
    let mut out = Vec::new();
    // SAFETY: as in `walk`.
    unsafe {
        SendMessageTimeoutW(
            h,
            WM_INITMENU,
            WPARAM(bar.0 as usize),
            LPARAM(0),
            SMTO_ABORTIFHUNG,
            200,
            None,
        )
    };
    walk(h, bar, "", 0, &mut out);
    Ok(out)
}

fn walk(h: HWND, menu: HMENU, above: &str, depth: usize, out: &mut Vec<Value>) {
    // SAFETY: reads; a menu that is gone has -1 entries.
    let count = unsafe { GetMenuItemCount(Some(menu)) }.max(0);
    for at in 0..count {
        if out.len() >= MOST {
            return;
        }
        let mut words = [0u16; 260];
        let mut item = MENUITEMINFOW {
            cbSize: size_of::<MENUITEMINFOW>() as u32,
            fMask: MIIM_ID | MIIM_STATE | MIIM_STRING | MIIM_SUBMENU | MIIM_FTYPE,
            dwTypeData: PWSTR(words.as_mut_ptr()),
            cch: words.len() as u32 - 1,
            ..Default::default()
        };
        // SAFETY: the buffer is ours and its length is told.
        if unsafe { GetMenuItemInfoW(menu, at as u32, true, &mut item) }.is_err() || item.fType.contains(MFT_SEPARATOR)
        {
            continue;
        }
        let text = String::from_utf16_lossy(&words[..(item.cch as usize).min(words.len())]);
        let (name, keys) = named(&text);
        if name.is_empty() {
            continue;
        }
        let path = if above.is_empty() {
            name
        } else {
            format!("{above} > {name}")
        };
        if item.hSubMenu.is_invalid() {
            out.push(json!({
                "path": path, "id": item.wID, "keys": keys,
                "on": item.fState.contains(MFS_CHECKED), "off": item.fState.0 & MFS_DISABLED.0 != 0,
            }));
        } else if depth < 5 {
            // Programs set ticks and grey entries when a menu is about to
            // open: told that it is, as when the user opens it.
            // SAFETY: a program that hangs is given up after 200 ms.
            unsafe {
                SendMessageTimeoutW(
                    h,
                    WM_INITMENUPOPUP,
                    WPARAM(item.hSubMenu.0 as usize),
                    LPARAM(at as isize),
                    SMTO_ABORTIFHUNG,
                    200,
                    None,
                )
            };
            walk(h, item.hSubMenu, &path, depth + 1, out);
        }
    }
}

/// "&Word Wrap\tCtrl+W" as it reads, and its keys.
fn named(text: &str) -> (String, String) {
    let (name, keys) = text.split_once('\t').unwrap_or((text, ""));
    let name = name.replace("&&", "\u{1}").replace('&', "").replace('\u{1}', "&");
    (
        name.trim()
            .trim_end_matches("...")
            .trim_end_matches('…')
            .trim()
            .to_string(),
        keys.trim().to_string(),
    )
}

#[cfg(test)]
mod tests {
    use super::named;

    #[test]
    fn an_entry_reads_as_on_the_screen() {
        assert_eq!(named("&Word Wrap"), ("Word Wrap".into(), String::new()));
        assert_eq!(named("Find &Next\tF3"), ("Find Next".into(), "F3".into()));
        assert_eq!(
            named("&Save As...\tCtrl+Shift+S"),
            ("Save As".into(), "Ctrl+Shift+S".into())
        );
        assert_eq!(named("Search && Replace…"), ("Search & Replace".into(), String::new()));
    }
}
