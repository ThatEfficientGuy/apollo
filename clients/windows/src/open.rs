//! Decide what Windows may open before passing anything to the shell.

use std::fs;
use std::path::PathBuf;

use freefall_client_core::lines::{MAX_WEB_CHARS, strip_web_scheme};
use freefall_client_core::privacy::TargetBinding;

use crate::winlist;

#[derive(Debug, PartialEq, Eq)]
pub enum Folder {
    Downloads,
    Documents,
    Desktop,
    Pictures,
    Music,
    Videos,
}

pub fn known_folder(name: &str) -> Option<Folder> {
    Some(match name.to_ascii_lowercase().as_str() {
        "downloads" => Folder::Downloads,
        "documents" => Folder::Documents,
        "desktop" => Folder::Desktop,
        "pictures" => Folder::Pictures,
        "music" => Folder::Music,
        "videos" => Folder::Videos,
        _ => return None,
    })
}

pub fn browser(image: &str) -> bool {
    let file = image.rsplit(['\\', '/']).next().unwrap_or_default();
    matches!(
        file.to_ascii_lowercase().as_str(),
        "brave.exe" | "chrome.exe" | "msedge.exe" | "firefox.exe" | "opera.exe" | "vivaldi.exe"
    )
}

/// The host of an address, as an address bar shows it (often without its
/// scheme), without "www." or "m.". None: no web page.
fn host(address: &str) -> Option<String> {
    let address = address.trim();
    let rest = match strip_web_scheme(address) {
        Some(rest) => rest,
        None if address.contains("://") || address.starts_with("about:") => return None,
        None => address,
    };
    let host = rest.split(['/', '?', '#', ':']).next()?.to_lowercase();
    if !host.contains('.') || host.contains(char::is_whitespace) {
        return None;
    }
    let host = host.strip_prefix("www.").or(host.strip_prefix("m.")).unwrap_or(&host);
    Some(host.to_string())
}

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Here {
    /// The page in front is on another site: a link opens as usual.
    Elsewhere,
    /// The site itself was asked for, and it is in front.
    Already,
    /// The current tab is on that site, or is an empty new tab.
    CurrentTab,
}

/// Where a link goes when the address bar in front reads `current`.
pub fn here(current: &str, url: &str) -> Here {
    let Some(target) = host(url) else {
        return Here::Elsewhere;
    };
    let current = current.trim();
    let new_tab = ["about:newtab", "about:home"].contains(&current)
        || current.split_once("://").is_some_and(|(scheme, page)| {
            ["chrome", "brave", "edge", "vivaldi", "opera"].contains(&scheme)
                && ["newtab", "startpage", "startpageshared", "new-tab-page"].contains(&page.trim_end_matches('/'))
        });
    if new_tab {
        return Here::CurrentTab;
    }
    if host(current).as_deref() != Some(&target) {
        return Here::Elsewhere;
    }
    let after = strip_web_scheme(url)
        .and_then(|r| r.split_once('/'))
        .map_or("", |(_, path)| path);
    if after.is_empty() {
        Here::Already
    } else {
        Here::CurrentTab
    }
}

fn valid_url(url: &str) -> bool {
    let Some(rest) = strip_web_scheme(url) else {
        return false;
    };
    if url.chars().count() > MAX_WEB_CHARS
        || url.chars().any(|c| c.is_whitespace() || c.is_control())
        || url.contains(['\\', '"', '<', '>'])
    {
        return false;
    }
    let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
    // Keep credentials and escaped delimiters out of the host, as the brain does.
    if authority.contains(['@', '%', '^', '|']) {
        return false;
    }
    let port_ok = |port: &str| port.bytes().all(|b| b.is_ascii_digit()) && port.parse::<u16>().is_ok_and(|n| n > 0);
    if let Some(ip) = authority.strip_prefix('[') {
        return ip.split_once(']').is_some_and(|(addr, rest)| {
            addr.parse::<std::net::Ipv6Addr>().is_ok()
                && (rest.is_empty() || rest.strip_prefix(':').is_some_and(port_ok))
        });
    }
    let host = match authority.split_once(':') {
        Some((host, port)) if port_ok(port) => host,
        Some(_) => return false,
        None => authority,
    };
    !host.trim_matches('.').is_empty() && !host.contains(['[', ']'])
}

/// Schemes of game launchers whose Start menu entries are `.url` files, not
/// `.lnk` shortcuts (a Steam install of Blender is `Blender.url` pointing at
/// `steam://rungameid/365670`). Web, file and other schemes never qualify:
/// `open "https://..."` has its own checks.
const LAUNCHER_SCHEMES: &[&str] = &[
    "steam",
    "com.epicgames.launcher",
    "goggalaxy",
    "uplay",
    "origin2",
    "battlenet",
];

/// True for a Start menu `.url` file whose target is a game launcher.
fn launcher_url(path: &std::path::Path) -> bool {
    let Ok(text) = fs::read(path) else { return false };
    if text.len() > 8192 {
        return false;
    }
    let text = String::from_utf8_lossy(&text);
    let mut urls = text
        .lines()
        .filter_map(|line| line.trim().strip_prefix("URL="))
        .map(str::trim);
    let (Some(url), None) = (urls.next(), urls.next()) else {
        return false;
    };
    let Some((scheme, rest)) = url.split_once("://") else {
        return false;
    };
    !rest.is_empty()
        && !url.chars().any(|c| c.is_control() || c.is_whitespace())
        && LAUNCHER_SCHEMES.iter().any(|s| s.eq_ignore_ascii_case(scheme))
}

/// The file a `.lnk` shortcut leads to, as it is written in it (MS-SHLLINK,
/// LinkInfo). `None` when it says none, or in letters that are not plain:
/// then Windows is left to find out.
fn target_of(link: &[u8]) -> Option<PathBuf> {
    let u32_at = |at: usize| {
        link.get(at..at + 4)
            .map(|b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]) as usize)
    };
    let text_at = |at: usize| {
        let rest = link.get(at..)?;
        let text = &rest[..rest.iter().position(|b| *b == 0)?];
        text.is_ascii().then(|| String::from_utf8_lossy(text).into_owned())
    };
    if u32_at(0)? != 0x4C {
        return None;
    }
    let flags = u32_at(0x14)?;
    if flags & 2 == 0 {
        return None;
    }
    let mut info = 0x4C;
    if flags & 1 != 0 {
        info += 2 + usize::from(u16::from_le_bytes([*link.get(info)?, *link.get(info + 1)?]));
    }
    if u32_at(info + 8)? & 1 == 0 {
        return None; // on another computer
    }
    let base = text_at(info + u32_at(info + 16)?)?;
    let suffix = text_at(info + u32_at(info + 24)?).unwrap_or_default();
    (base.as_bytes().get(1) == Some(&b':')).then(|| PathBuf::from(base + &suffix))
}

/// A shortcut to a program that is no longer there. Two were called FreeCAD:
/// the one of the version before led to a folder that was gone, was found
/// first, and "Open FreeCAD" failed (user's test, 2026-12-23).
fn dead(path: &std::path::Path) -> bool {
    if fs::metadata(path).map_or(true, |m| m.len() > 65_536) {
        return false;
    }
    let target = fs::read(path).ok().and_then(|link| target_of(&link));
    target.is_some_and(|t| !t.exists() && t.ancestors().last().is_some_and(std::path::Path::exists))
}

/// A program by its own name in the folders programs are put in, for one that
/// has no shortcut that works: `FreeCAD 1.1\bin\freecad.exe`.
pub fn program_in(name: &str, homes: impl IntoIterator<Item = PathBuf>) -> Option<PathBuf> {
    let name = name.trim().to_lowercase();
    if name.len() < 3 || !name.chars().all(|c| c.is_alphanumeric() || " .+-".contains(c)) {
        return None;
    }
    let exe = format!("{}.exe", name.replace(' ', ""));
    let mut found: Option<(std::time::SystemTime, PathBuf)> = None;
    for home in homes {
        for entry in fs::read_dir(home).into_iter().flatten().flatten() {
            let folder = entry.file_name().to_string_lossy().to_lowercase();
            if !folder.replace(' ', "").starts_with(&name.replace(' ', "")) {
                continue;
            }
            for place in [entry.path(), entry.path().join("bin")] {
                let program = place.join(&exe);
                if let Ok(made) = fs::metadata(&program).and_then(|m| m.modified())
                    && found.as_ref().is_none_or(|(known, _)| made > *known)
                {
                    found = Some((made, program));
                }
            }
        }
    }
    found.map(|(_, program)| program)
}

/// Where shortcuts are looked for. The Start menu is searched with its
/// folders, the desktop is not: what lies in a folder there is documents.
pub struct Place {
    pub dir: PathBuf,
    pub deep: bool,
}

impl From<PathBuf> for Place {
    fn from(dir: PathBuf) -> Self {
        Place { dir, deep: true }
    }
}

/// Search every place before accepting a prefix. A later exact match wins
/// even if the prefix was ambiguous before it. The same name in two places
/// is one app.
fn shortcut(name: &str, places: impl IntoIterator<Item = impl Into<Place>>) -> Option<PathBuf> {
    let name = name.to_lowercase();
    if name.is_empty() {
        return None;
    }
    let mut prefix: Option<(String, PathBuf)> = None;
    let mut ambiguous = false;
    for place in places {
        let Place { dir, deep } = place.into();
        let mut dirs = vec![dir];
        while let Some(dir) = dirs.pop() {
            let Ok(entries) = fs::read_dir(dir) else { continue };
            for entry in entries.flatten() {
                // Do not follow directory links out of the Start menu.
                let Ok(kind) = entry.file_type() else { continue };
                let path = entry.path();
                if kind.is_dir() {
                    if deep {
                        dirs.push(path);
                    }
                    continue;
                }
                let Some(ext) = path.extension().and_then(|e| e.to_str()) else {
                    continue;
                };
                let usable = ext.eq_ignore_ascii_case("lnk") || ext.eq_ignore_ascii_case("url") && launcher_url(&path);
                if !kind.is_file() || !usable {
                    continue;
                }
                let Some(stem) = path.file_stem().and_then(|s| s.to_str()) else {
                    continue;
                };
                let stem = stem.to_lowercase();
                if stem.contains("uninstall") {
                    continue;
                }
                if stem != name && !stem.starts_with(&name) || ext.eq_ignore_ascii_case("lnk") && dead(&path) {
                    continue;
                }
                if stem == name {
                    return Some(path);
                }
                if stem.starts_with(&name) {
                    match &prefix {
                        Some((known, _)) => ambiguous |= *known != stem,
                        None => prefix = Some((stem, path)),
                    }
                }
            }
        }
    }
    if ambiguous { None } else { prefix.map(|(_, path)| path) }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Action {
    DefaultBrowser,
    Browser(String),
    Folder(Folder),
    Shortcut(PathBuf),
    AlreadyOpen,
}

pub fn resolve(
    target: &str,
    bound: Option<TargetBinding>,
    image_path: impl Fn(u32) -> Option<String>,
    start_time: impl Fn(u32) -> Option<u64>,
    menus: impl IntoIterator<Item = impl Into<Place>>,
) -> Result<Action, &'static str> {
    let link = target.contains(':');
    if link && !valid_url(target) {
        return Err("open_invalid_url");
    }
    let name = target.trim();
    let folder = known_folder(name);
    if let Some(app) = bound {
        let image = image_path(app.pid).ok_or("off_target_app")?;
        // Check after reading the path so a reused pid cannot pick the executable.
        if start_time(app.pid) != Some(app.start_time) || folder.is_some() {
            return Err("off_target_app");
        }
        return match link {
            true if browser(&image) => Ok(Action::Browser(image)),
            false if winlist::exe_matches(&image, name) => Ok(Action::AlreadyOpen),
            _ => Err("off_target_app"),
        };
    }
    if link {
        Ok(Action::DefaultBrowser)
    } else if let Some(folder) = folder {
        Ok(Action::Folder(folder))
    } else {
        shortcut(name, menus).map(Action::Shortcut).ok_or("open_not_found")
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_link_stays_in_the_tab_that_shows_its_site() {
        let video = "https://www.youtube.com/results?search_query=employee+of+the+year";
        let front = "https://www.youtube.com";
        for current in [
            "https://www.youtube.com/shorts/yl0RvGKsqoM",
            "youtube.com/watch?v=1",
            "m.youtube.com",
            "https://www.youtube.com/",
        ] {
            assert_eq!(here(current, video), Here::CurrentTab, "{current}");
            assert_eq!(here(current, front), Here::Already, "{current}");
            assert_eq!(here(current, "https://youtube.com/"), Here::Already, "{current}");
        }
        for current in [
            "",
            "youtube",
            "how to use youtube.com",
            "https://www.google.com/search?q=youtube.com",
            "https://youtube.com.evil.example/",
            "https://music.youtube.com/",
            "brave://settings/",
            "file:///C:/youtube.com",
            "about:blank",
        ] {
            assert_eq!(here(current, video), Here::Elsewhere, "{current}");
        }
        for current in [
            "brave://newtab/",
            "chrome://newtab",
            "about:newtab",
            "chrome://new-tab-page/",
        ] {
            assert_eq!(here(current, front), Here::CurrentTab, "{current}");
        }
        assert_eq!(here(front, "mailto:a@b.example"), Here::Elsewhere);
    }

    const NOWHERE: [PathBuf; 0] = [];

    /// A shortcut as Windows writes it, with the parts that are read.
    fn link_to(target: &str) -> Vec<u8> {
        let mut link = vec![0u8; 0x4C];
        link[0] = 0x4C;
        link[0x14] = 3; // an ID list and LinkInfo
        link.extend([4, 0, 9, 9, 9, 9]);
        let end = 28 + target.len() as u32 + 1;
        for n in [end + 1, 28, 1, 0, 28, 0, end] {
            link.extend(n.to_le_bytes());
        }
        link.extend(target.as_bytes());
        link.extend([0, 0]);
        link
    }

    #[test]
    fn a_shortcut_to_a_program_that_is_gone_is_passed_over() {
        let root = std::env::temp_dir().join(format!("freefall-open-dead-{}", std::process::id()));
        let (old, new, programs) = (
            root.join("menu/A 1.1.3"),
            root.join("menu/B 1.1"),
            root.join("programs"),
        );
        fs::create_dir_all(&old).unwrap();
        fs::create_dir_all(&new).unwrap();
        fs::create_dir_all(programs.join("FreeCAD 1.1/bin")).unwrap();
        let program = programs.join("FreeCAD 1.1/bin/freecad.exe");
        fs::write(&program, b"").unwrap();
        let find = |name| resolve(name, None, |_| None, |_| None, [root.join("menu")]);
        fs::write(
            old.join("FreeCAD.lnk"),
            link_to(root.join("gone/freecad.exe").to_str().unwrap()),
        )
        .unwrap();
        for name in ["FreeCAD", "freeca"] {
            assert_eq!(find(name), Err("open_not_found"), "{name}");
        }
        assert_eq!(program_in("FreeCAD", [programs.clone()]), Some(program.clone()));
        for name in ["", "Fr", "Blender", "..\\x", "FreeCAD 2"] {
            assert_eq!(program_in(name, [programs.clone()]), None, "{name}");
        }
        fs::write(new.join("FreeCAD.lnk"), link_to(program.to_str().unwrap())).unwrap();
        for name in ["FreeCAD", "freeca"] {
            assert_eq!(find(name), Ok(Action::Shortcut(new.join("FreeCAD.lnk"))), "{name}");
        }
        // What cannot be read is left to Windows, and so is a drive that is not there.
        fs::write(old.join("Odd.lnk"), b"L").unwrap();
        assert_eq!(find("Odd"), Ok(Action::Shortcut(old.join("Odd.lnk"))));
        assert!(!dead(&old.join("Odd.lnk")));
        assert_eq!(target_of(&link_to("C:\\a\\b.exe")), Some(PathBuf::from("C:\\a\\b.exe")));
        assert_eq!(target_of(&link_to("\\\\server\\b.exe")), None);
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn the_desktop_counts_but_not_the_folders_on_it() {
        let root = std::env::temp_dir().join(format!("freefall-open-desktop-{}", std::process::id()));
        let (menu, desktop) = (root.join("menu"), root.join("desktop"));
        fs::create_dir_all(&menu).unwrap();
        fs::create_dir_all(desktop.join("Old work")).unwrap();
        let jester = desktop.join("Jester Agent.lnk");
        for path in [
            &jester,
            &desktop.join("Old work").join("Secret.lnk"),
            &desktop.join("Report.docx"),
            &desktop.join("Strata.lnk"),
            &menu.join("Strata.lnk"),
        ] {
            fs::write(path, b"").unwrap();
        }
        let find = |name| {
            let places = [
                Place::from(menu.clone()),
                Place {
                    dir: desktop.clone(),
                    deep: false,
                },
            ];
            resolve(name, None, |_| None, |_| None, places)
        };
        assert_eq!(find("Jester Agent"), Ok(Action::Shortcut(jester.clone())));
        assert_eq!(find("jest"), Ok(Action::Shortcut(jester)));
        assert_eq!(find("Stra"), Ok(Action::Shortcut(menu.join("Strata.lnk"))));
        for name in ["Secret", "Report"] {
            assert_eq!(find(name), Err("open_not_found"));
        }
        fs::remove_dir_all(root).unwrap();
    }

    fn full(target: &str) -> Result<Action, &'static str> {
        resolve(target, None, |_| unreachable!(), |_| unreachable!(), NOWHERE)
    }

    #[test]
    fn only_web_links_with_a_host_reach_the_browser() {
        for url in [
            "https://youtube.com",
            "HTTP://localhost:8080/path?q=a%20b&lang=en#top",
            "https://[::1]:443/",
            "https://exemple.org/été",
        ] {
            assert_eq!(full(url), Ok(Action::DefaultBrowser), "{url}");
        }
        let prefix = "https://example.org/";
        let limit = format!("{prefix}{}", "é".repeat(2048 - prefix.len()));
        assert_eq!(full(&limit), Ok(Action::DefaultBrowser));
        assert_eq!(full(&format!("{limit}x")), Err("open_invalid_url"));
        for invalid in [
            "file:///C:/secret",
            "javascript:alert(1)",
            "mailto:a@example.org",
            "ms-settings:privacy",
            "word:word",
            "http:example.org",
            "https://",
            "http:///path",
            "https://?q=x",
            "https://#part",
            "https://:8080",
            "http://user@",
            "https://example.org:99999",
            "https://[]",
            "http://a b",
            "https://example.org/\u{a0}",
            "https://example.org/\0",
            "http://a\nb",
            r"http://\host",
        ] {
            assert_eq!(full(invalid), Err("open_invalid_url"), "{invalid:?}");
        }
    }

    #[test]
    fn only_known_folder_names_resolve_without_a_shortcut() {
        for (name, folder) in [
            ("downloads", Folder::Downloads),
            ("DOCUMENTS", Folder::Documents),
            ("DeskTop", Folder::Desktop),
            ("Pictures", Folder::Pictures),
            ("Music", Folder::Music),
            ("Videos", Folder::Videos),
        ] {
            assert_eq!(full(name), Ok(Action::Folder(folder)));
        }
        for other in ["Home", "Download", r"Downloads\private", "../Desktop"] {
            assert_eq!(full(other), Err("open_not_found"));
        }
    }

    #[test]
    fn private_links_use_only_the_same_live_browser() {
        let app = TargetBinding {
            pid: 42,
            start_time: 10,
        };
        let private = |target, image: &str, time| {
            resolve(
                target,
                Some(app),
                |pid| (pid == app.pid).then(|| image.to_string()),
                |_| time,
                NOWHERE,
            )
        };
        let link = "https://example.org";
        for exe in [
            "BRAVE.EXE",
            "chrome.exe",
            "msedge.exe",
            "firefox.exe",
            "opera.exe",
            "vivaldi.exe",
        ] {
            let path = format!(r"C:\Program Files\Browser\{exe}");
            assert_eq!(private(link, &path, Some(10)), Ok(Action::Browser(path)));
        }
        for exe in ["brave", "notbrave.exe", "chrome.exe.old", r"C:\firefox.exe\notes.exe"] {
            assert_eq!(private(link, exe, Some(10)), Err("off_target_app"));
        }
        for stale in [None, Some(11)] {
            assert_eq!(private(link, "brave.exe", stale), Err("off_target_app"));
        }
        assert_eq!(private("Brave", "brave.exe", Some(10)), Ok(Action::AlreadyOpen));
        assert_eq!(private("Edge", "brave.exe", Some(10)), Err("off_target_app"));
        assert_eq!(private("Music", "music.exe", Some(10)), Err("off_target_app"));
        assert_eq!(private("file:///tmp", "brave.exe", Some(10)), Err("open_invalid_url"));
    }

    #[test]
    fn exact_shortcut_beats_prefix_across_both_menus() {
        let root = std::env::temp_dir().join(format!("freefall-open-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let shared = root.join("shared");
        let user = root.join("user");
        fs::create_dir_all(shared.join("Tools")).unwrap();
        fs::create_dir(&user).unwrap();
        let beta = shared.join("Tools").join("Brave Beta.LNK");
        let stable = user.join("Brave.lnk");
        for path in [
            &beta,
            &stable,
            &user.join("Brave Beta UnInstall.lnk"),
            &user.join("Brave Beta Extra.exe"),
        ] {
            fs::write(path, b"").unwrap();
        }
        let find = |name| resolve(name, None, |_| None, |_| None, [shared.clone(), user.clone()]);
        assert_eq!(find("BRAVE"), Ok(Action::Shortcut(stable)));
        assert_eq!(find("Brave B"), Ok(Action::Shortcut(beta)));
        for name in ["Bra", "Brave Beta Uninstall", "Brave Beta Extra", "missing"] {
            assert_eq!(find(name), Err("open_not_found"));
        }
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn game_launcher_entries_open_but_web_and_file_links_do_not() {
        let root = std::env::temp_dir().join(format!("freefall-open-url-{}", std::process::id()));
        let steam = root.join("Steam");
        fs::create_dir_all(&steam).unwrap();
        let entry = |name: &str, url: &str| {
            let path = steam.join(format!("{name}.url"));
            fs::write(
                &path,
                format!("[InternetShortcut]\r\nIDList=\r\nURL={url}\r\nIconIndex=0\r\n"),
            )
            .unwrap();
            path
        };
        // As Steam writes it for Blender on the user's PC.
        let blender = entry("Blender", "steam://rungameid/365670");
        let epic = entry("Fortnite", "com.epicgames.launcher://apps/Fortnite?action=launch");
        for (name, url) in [
            ("Web Page", "https://example.com"),
            ("Local File", "file:///C:/Windows/System32/calc.exe"),
            ("Settings", "ms-settings:privacy"),
            ("Bare Steam", "steam://"),
            ("Spaced", "steam://run game"),
        ] {
            entry(name, url);
        }
        fs::write(
            steam.join("Two Urls.url"),
            "URL=steam://rungameid/1\nURL=https://example.com\n",
        )
        .unwrap();
        let find = |name| resolve(name, None, |_| None, |_| None, [root.clone()]);
        assert_eq!(find("blender"), Ok(Action::Shortcut(blender)));
        assert_eq!(find("Fortnite"), Ok(Action::Shortcut(epic)));
        for name in ["Web Page", "Local File", "Settings", "Bare Steam", "Spaced", "Two Urls"] {
            assert_eq!(find(name), Err("open_not_found"), "{name}");
        }
        fs::remove_dir_all(root).unwrap();
    }
}
