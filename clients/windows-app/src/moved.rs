//! Freefall became Apollo in 0.3.20. What the app keeps on this PC is moved to
//! folders of the new name at its start, before anything reads them. A folder
//! is renamed whole, in one step: it is never copied, merged or deleted. When
//! Windows refuses (a file is open), the old one is used and it is tried again
//! at the next start, so settings and memory are never missing.

use std::path::{Path, PathBuf};

const OLD: &str = "Freefall";
const NEW: &str = "Apollo";

/// Where the data is: the new folder, unless only the old one is there.
fn choose(old: PathBuf, new: PathBuf) -> PathBuf {
    if new.exists() || !old.exists() { new } else { old }
}

/// The app's folder under `base` (APPDATA, LOCALAPPDATA).
pub fn folder(base: &Path) -> PathBuf {
    choose(base.join(OLD), base.join(NEW))
}

/// One line for the log, or None when there is nothing to move.
fn carry(old: &Path, new: &Path) -> Option<String> {
    if !old.exists() {
        return None;
    }
    // An empty one hides nothing. A link is never that: removing it "works",
    // and what it leads to is lost from sight (0.3.22 lost the speech models).
    let link = std::fs::symlink_metadata(new).is_ok_and(|m| m.file_type().is_symlink());
    let empty = !link && std::fs::read_dir(new).is_ok_and(|mut d| d.next().is_none());
    if (link || new.exists()) && !(empty && std::fs::remove_dir(new).is_ok()) {
        return Some(format!(
            "both {} and {} exist: the second is used",
            old.display(),
            new.display()
        ));
    }
    Some(match std::fs::rename(old, new) {
        Ok(()) => format!("moved {} to {}", old.display(), new.display()),
        Err(e) => format!("{} stays for now ({e})", old.display()),
    })
}

/// Called once, by the first Apollo that runs, before its brain starts.
pub fn settle() -> Vec<String> {
    let dir = |name: &str| std::env::var_os(name).map(PathBuf::from).filter(|p| p.is_absolute());
    let mut pairs: Vec<(PathBuf, PathBuf)> = ["APPDATA", "LOCALAPPDATA"]
        .into_iter()
        .filter_map(dir)
        .map(|b| (b.join(OLD), b.join(NEW)))
        .collect();
    if let Some(home) = dir("USERPROFILE") {
        pairs.push((home.join(".freefall"), home.join(".apollo")));
    }
    pairs.iter().filter_map(|(old, new)| carry(old, new)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn base(name: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("apollo-moved-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    #[test]
    fn data_moves_once_and_whole() {
        let b = base("once");
        let (old, new) = (b.join(OLD), b.join(NEW));
        assert_eq!(folder(&b), new, "a new PC starts with the new name");
        std::fs::create_dir_all(old.join("history")).unwrap();
        std::fs::write(old.join("history").join("a.log"), "x").unwrap();
        assert_eq!(folder(&b), old, "not moved yet: the old one is used");
        assert!(carry(&old, &new).unwrap().starts_with("moved"));
        assert_eq!(std::fs::read_to_string(new.join("history").join("a.log")).unwrap(), "x");
        assert!(!old.exists() && folder(&b) == new);
        assert_eq!(carry(&old, &new), None);
        std::fs::remove_dir_all(b).unwrap();
    }

    #[test]
    fn nothing_is_overwritten_and_an_empty_folder_is_no_obstacle() {
        let b = base("both");
        let (old, new) = (b.join(OLD), b.join(NEW));
        std::fs::create_dir_all(&old).unwrap();
        std::fs::write(old.join("app.json"), "old").unwrap();
        std::fs::create_dir_all(&new).unwrap();
        assert!(carry(&old, &new).unwrap().starts_with("moved"));
        std::fs::create_dir_all(&old).unwrap();
        std::fs::write(old.join("app.json"), "other").unwrap();
        assert!(carry(&old, &new).unwrap().starts_with("both"));
        assert_eq!(std::fs::read_to_string(new.join("app.json")).unwrap(), "old");
        assert_eq!(std::fs::read_to_string(old.join("app.json")).unwrap(), "other");
        std::fs::remove_dir_all(b).unwrap();
    }

    /// The user's folder leads to another disk: the link moves, not the data.
    #[cfg(windows)]
    #[test]
    fn a_link_moves_and_what_it_leads_to_stays() {
        let b = base("link");
        let (old, new, far) = (b.join(OLD), b.join(NEW), b.join("far"));
        std::fs::create_dir_all(&far).unwrap();
        std::fs::write(far.join("tasks.sqlite"), "x").unwrap();
        let made = std::process::Command::new("cmd")
            .args(["/d", "/c", "mklink", "/J"])
            .args([&old, &far])
            .output()
            .unwrap();
        assert!(made.status.success());
        assert!(carry(&old, &new).unwrap().starts_with("moved"));
        assert_eq!(std::fs::read_to_string(new.join("tasks.sqlite")).unwrap(), "x");
        assert!(far.join("tasks.sqlite").exists() && !old.exists());
        std::fs::remove_dir(&new).unwrap();
        std::fs::remove_dir_all(b).unwrap();
    }

    /// The new folder is the link, and something made the old one again.
    #[cfg(windows)]
    #[test]
    fn a_link_that_is_in_use_is_never_taken_for_an_empty_folder() {
        for inside in [true, false] {
            let b = base(if inside { "kept" } else { "kept-empty" });
            let (old, new, far) = (b.join(OLD), b.join(NEW), b.join("far"));
            std::fs::create_dir_all(&far).unwrap();
            if inside {
                std::fs::write(far.join("tasks.sqlite"), "x").unwrap();
            }
            std::fs::create_dir_all(&old).unwrap();
            let made = std::process::Command::new("cmd")
                .args(["/d", "/c", "mklink", "/J"])
                .args([&new, &far])
                .output()
                .unwrap();
            assert!(made.status.success());
            assert!(carry(&old, &new).unwrap().starts_with("both"));
            assert!(std::fs::symlink_metadata(&new).unwrap().file_type().is_symlink());
            assert_eq!(new.join("tasks.sqlite").exists(), inside);
            assert_eq!(folder(&b), new);
            std::fs::remove_dir(&new).unwrap();
            std::fs::remove_dir_all(b).unwrap();
        }
    }

    #[cfg(windows)]
    #[test]
    fn a_folder_in_use_stays_and_is_used() {
        use std::os::windows::fs::OpenOptionsExt;
        let b = base("busy");
        let (old, new) = (b.join(OLD), b.join(NEW));
        std::fs::create_dir_all(&old).unwrap();
        std::fs::write(old.join("tasks.sqlite"), "x").unwrap();
        let held = std::fs::OpenOptions::new()
            .read(true)
            .share_mode(1)
            .open(old.join("tasks.sqlite"))
            .unwrap();
        assert!(carry(&old, &new).unwrap().contains("stays for now"));
        assert_eq!(folder(&b), old);
        drop(held);
        assert!(carry(&old, &new).unwrap().starts_with("moved"));
        std::fs::remove_dir_all(b).unwrap();
    }
}
