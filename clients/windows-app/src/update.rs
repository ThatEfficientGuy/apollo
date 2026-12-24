//! One click brings the newest Apollo. The app asks GitHub which release is the
//! latest, fetches its installer, checks the SHA-256 GitHub gives for it, hands
//! over to a copy of itself, and ends. The copy waits, lets Windows replace the
//! program (one permission window, no questions), and opens Apollo again.
//!
//! Only `Program Files\Apollo` changes. Settings, history, memory, taught
//! lessons and models live in the user's own folders and are never touched.
//!
//! GitHub is asked only when the button is pressed.

use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use serde_json::Value;

use crate::http;

/// Where Apollo is published.
pub const REPO: &str = "ThatEfficientGuy/apollo";
/// The installer of the release: `Apollo-0.5.0-x64.msi`.
fn is_installer(name: &str) -> bool {
    name.starts_with("Apollo-") && name.ends_with("-x64.msi")
}

/// A file of a release, as GitHub describes it.
#[derive(Debug, Clone, PartialEq)]
pub struct File {
    pub url: String,
    pub bytes: u64,
    pub sha256: String,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Release {
    pub version: String,
    pub file: File,
}

/// What the button shows.
#[derive(Debug, Clone, Default, PartialEq)]
pub enum State {
    #[default]
    Idle,
    Asking,
    Latest,
    Getting(String),
    Ready(Release, PathBuf),
    Failed(String),
}

/// The three numbers of `v0.5.0`; None for anything else.
fn numbers(version: &str) -> Option<[u32; 3]> {
    let mut parts = version.trim().trim_start_matches('v').split('.');
    let mut next = || parts.next()?.parse::<u32>().ok();
    let all = [next()?, next()?, next()?];
    parts.next().is_none().then_some(all)
}

/// Whether `theirs` comes after `ours`. What cannot be read is never newer.
pub fn newer(theirs: &str, ours: &str) -> bool {
    matches!((numbers(theirs), numbers(ours)), (Some(a), Some(b)) if a > b)
}

/// The file of a release that `wanted` names, from GitHub's own description.
/// Without a SHA-256, or from anywhere but that repository, it is refused.
pub fn parse_release(v: &Value, repo: &str, wanted: impl Fn(&str) -> bool) -> Result<Release, String> {
    let version = v["tag_name"].as_str().ok_or("GitHub named no version")?;
    let asset = v["assets"]
        .as_array()
        .and_then(|a| a.iter().find(|a| a["name"].as_str().is_some_and(&wanted)))
        .ok_or("this release has no installer for Windows")?;
    let url = asset["browser_download_url"].as_str().unwrap_or_default();
    let home = format!("https://github.com/{repo}/releases/download/").to_ascii_lowercase();
    if !url.to_ascii_lowercase().starts_with(&home) {
        return Err("the download is not where it should be".into());
    }
    let sha256 = asset["digest"]
        .as_str()
        .and_then(|d| d.strip_prefix("sha256:"))
        .unwrap_or_default();
    if sha256.len() != 64 || !sha256.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err("GitHub gave no fingerprint to check the download with".into());
    }
    Ok(Release {
        version: version.trim_start_matches('v').to_string(),
        file: File {
            url: url.to_string(),
            bytes: asset["size"].as_u64().unwrap_or_default(),
            sha256: sha256.to_ascii_lowercase(),
        },
    })
}

/// The latest release of `repo`. None: nothing was published yet.
pub fn latest(repo: &str, wanted: impl Fn(&str) -> bool) -> Result<Option<Release>, String> {
    let r = http::get(
        &format!("https://api.github.com/repos/{repo}/releases/latest"),
        &[("Accept", "application/vnd.github+json")],
        Duration::from_secs(15),
    )?;
    match r.status {
        200 => parse_release(&r.json().unwrap_or_default(), repo, wanted).map(Some),
        404 => Ok(None),
        403 | 429 => Err("GitHub is busy. Try again in an hour.".into()),
        s => Err(format!("GitHub answered {s}")),
    }
}

/// Fetch `file` to `to`. The name appears only when size and SHA-256 are right.
pub fn fetch(file: &File, to: &Path, mut progress: impl FnMut(u64, u64)) -> Result<(), String> {
    let part = to.with_extension("part");
    let told = |e: std::io::Error| format!("cannot write {}: {e}", part.display());
    let mut out = std::fs::File::create(&part).map_err(told)?;
    let (mut got, mut failed) = (0u64, None);
    let status = http::stream("GET", &file.url, &[], None, Duration::from_secs(60), |chunk| {
        got += chunk.len() as u64;
        if got > file.bytes {
            return false;
        }
        if let Err(e) = out.write_all(chunk) {
            failed = Some(e);
            return false;
        }
        progress(got, file.bytes);
        true
    });
    drop(out);
    let result = match (status, failed) {
        (Err(e), _) => Err(e),
        (_, Some(e)) => Err(told(e)),
        (Ok(200), _) if got != file.bytes => Err("the download stopped before it finished".into()),
        (Ok(200), _) if sha256(&part)? != file.sha256 => Err("the download is not the file GitHub described".into()),
        (Ok(200), _) => std::fs::rename(&part, to).map_err(|e| format!("cannot keep {}: {e}", to.display())),
        (Ok(s), _) => Err(format!("the download answered {s}")),
    };
    if result.is_err() {
        let _ = std::fs::remove_file(&part);
    }
    result
}

pub fn sha256(path: &Path) -> Result<String, String> {
    let mut file = std::fs::File::open(path).map_err(|e| format!("cannot read {}: {e}", path.display()))?;
    digest(&mut file)
}

/// SHA-256 by Windows' own library, piece by piece (Ollama's setup is 2 GB).
#[cfg(windows)]
fn digest(from: &mut impl Read) -> Result<String, String> {
    use windows::Win32::Security::Cryptography::*;
    let mut hash = BCRYPT_HASH_HANDLE::default();
    // SAFETY: the pseudo handle needs no opening; the hash is destroyed below.
    unsafe { BCryptCreateHash(BCRYPT_SHA256_ALG_HANDLE, &mut hash, None, None, 0) }
        .ok()
        .map_err(|e| e.message())?;
    let mut buf = vec![0u8; 1 << 20];
    let mut run = || -> Result<[u8; 32], String> {
        loop {
            let n = from.read(&mut buf).map_err(|e| e.to_string())?;
            if n == 0 {
                break;
            }
            // SAFETY: `hash` is alive and the slice outlives the call.
            unsafe { BCryptHashData(hash, &buf[..n], 0) }
                .ok()
                .map_err(|e| e.message())?;
        }
        let mut out = [0u8; 32];
        // SAFETY: a SHA-256 is 32 bytes long.
        unsafe { BCryptFinishHash(hash, &mut out, 0) }
            .ok()
            .map_err(|e| e.message())?;
        Ok(out)
    };
    let result = run();
    // SAFETY: created above, destroyed once.
    unsafe {
        let _ = BCryptDestroyHash(hash);
    }
    Ok(result?.iter().map(|b| format!("{b:02x}")).collect())
}

#[cfg(not(windows))]
fn digest(_: &mut impl Read) -> Result<String, String> {
    Err("only on Windows".into())
}

/// The program this is, when the installer put it there: a build from the
/// source code has nothing to replace.
pub fn installed() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    let programs = std::env::var_os("ProgramFiles").map(PathBuf::from)?;
    exe.starts_with(programs.join("Apollo")).then_some(exe)
}

/// `%LOCALAPPDATA%\Apollo\updates`: the installer and the copy that uses it.
fn folder() -> Result<PathBuf, String> {
    let base = std::env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .ok_or("no LOCALAPPDATA folder")?;
    let dir = crate::moved::folder(&base).join("updates");
    std::fs::create_dir_all(&dir).map_err(|e| format!("cannot create {}: {e}", dir.display()))?;
    Ok(dir)
}

/// Ask, and when there is something newer, fetch it. For a worker thread.
pub fn look(ours: &str, state: &Arc<Mutex<State>>, wake: impl Fn()) {
    let set = |s: State| {
        *state.lock().unwrap_or_else(|e| e.into_inner()) = s;
        wake();
    };
    set(State::Asking);
    let release = match latest(REPO, is_installer) {
        Ok(Some(r)) if newer(&r.version, ours) => r,
        Ok(_) => return set(State::Latest),
        Err(e) => return set(State::Failed(e)),
    };
    let to = match folder() {
        Ok(d) => d.join("Apollo.msi"),
        Err(e) => return set(State::Failed(e)),
    };
    let mut shown = u64::MAX;
    let got = fetch(&release.file, &to, |got, all| {
        let percent = got * 100 / all.max(1);
        if percent != shown {
            shown = percent;
            set(State::Getting(format!("Version {}: {percent}%", release.version)));
        }
    });
    set(match got {
        Ok(()) => State::Ready(release, to),
        Err(e) => State::Failed(e),
    });
}

/// Start the copy that replaces the program. The app ends right after.
pub fn hand_over(release: &Release, msi: &Path) -> Result<(), String> {
    let exe = installed().ok_or("this Apollo was not put here by its installer")?;
    let copy = folder()?.join("Apollo-update.exe");
    std::fs::copy(&exe, &copy).map_err(|e| format!("cannot prepare the update: {e}"))?;
    std::process::Command::new(&copy)
        .arg("--finish-update")
        .args([msi, exe.as_path()])
        .args([&release.file.sha256, &std::process::id().to_string()])
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("cannot start the update: {e}"))
}

/// The copy's whole life: `--finish-update <msi> <exe> <sha256> <pid>`.
#[cfg(windows)]
pub fn finish(args: &[String]) {
    use std::os::windows::fs::OpenOptionsExt;
    let [msi, exe, sha, pid] = args else { return };
    wait_for(pid.parse().unwrap_or_default());
    let code = (|| {
        // Open for reading by others, for writing by none, until it is
        // installed: what was checked is what Windows installs.
        let mut held = std::fs::OpenOptions::new().read(true).share_mode(1).open(msi).ok()?;
        if digest(&mut held).ok()? != *sha {
            return None;
        }
        let system = PathBuf::from(std::env::var_os("SystemRoot")?).join("System32");
        let status = std::process::Command::new(system.join("msiexec.exe"))
            .args(["/i", msi, "/passive", "/norestart"])
            .status();
        status.ok()?.code()
    })();
    let code = code.unwrap_or(-1);
    if matches!(code, 0 | 3010) {
        let _ = std::fs::remove_file(msi);
    }
    let _ = std::process::Command::new(exe)
        .args(["--updated", &code.to_string()])
        .spawn();
}

/// Until the app that asked has ended, a minute at most.
#[cfg(windows)]
fn wait_for(pid: u32) {
    use windows::Win32::Foundation::CloseHandle;
    use windows::Win32::System::Threading::{OpenProcess, PROCESS_SYNCHRONIZE, WaitForSingleObject};
    // SAFETY: the handle is ours and closed once.
    unsafe {
        if let Ok(process) = OpenProcess(PROCESS_SYNCHRONIZE, false, pid) {
            let _ = WaitForSingleObject(process, 60_000);
            let _ = CloseHandle(process);
        }
    }
    // Its brain ends with it, a moment later.
    std::thread::sleep(Duration::from_secs(2));
}

/// How it went, told by the Apollo that opens afterwards: (fine, words).
pub fn outcome(code: &str, version: &str) -> (bool, String) {
    match code {
        "0" | "3010" => (
            true,
            format!("I'm now version {version}. I still know everything you taught me."),
        ),
        "1602" | "1223" | "1625" => (
            false,
            "Windows did not get your permission, so nothing changed. Press Update to try again.".into(),
        ),
        "1618" => (
            false,
            "Windows is installing something else. Try the update again in a moment.".into(),
        ),
        "-1" => (
            false,
            "The update file was not right, so I did not use it. Nothing changed.".into(),
        ),
        c => (
            false,
            format!("The update did not finish (Windows says {c}). Nothing changed."),
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn release(url: &str, digest: Value) -> Value {
        json!({ "tag_name": "v0.6.0", "assets": [
            { "name": "SHA256SUMS", "browser_download_url": "x", "size": 1 },
            { "name": "Apollo-0.6.0-x64.msi", "browser_download_url": url, "size": 7, "digest": digest },
        ]})
    }

    #[test]
    fn only_a_later_version_is_newer() {
        assert!(newer("0.5.1", "0.5.0") && newer("v0.10.0", "0.9.9") && newer("1.0.0", "0.99.0"));
        for theirs in ["0.5.0", "0.4.9", "", "latest", "0.6", "0.6.0.1", "0.6.0-beta"] {
            assert!(!newer(theirs, "0.5.0"), "{theirs}");
        }
    }

    #[test]
    fn the_installer_is_taken_only_from_its_own_release_with_a_fingerprint() {
        let sha = "a".repeat(64);
        let good = format!("https://github.com/{REPO}/releases/download/v0.6.0/Apollo-0.6.0-x64.msi");
        let r = parse_release(&release(&good, json!(format!("sha256:{sha}"))), REPO, is_installer).unwrap();
        assert_eq!(
            (r.version.as_str(), r.file.bytes, r.file.sha256),
            ("0.6.0", 7, sha.clone())
        );
        for (url, digest) in [
            (
                "https://example.com/Apollo-0.6.0-x64.msi",
                json!(format!("sha256:{sha}")),
            ),
            (
                "https://github.com/somebody/else/releases/download/v1/Apollo-0.6.0-x64.msi",
                json!(format!("sha256:{sha}")),
            ),
            (good.as_str(), Value::Null),
            (good.as_str(), json!("md5:1234")),
        ] {
            assert!(
                parse_release(&release(url, digest), REPO, is_installer).is_err(),
                "{url}"
            );
        }
        assert!(parse_release(&json!({ "tag_name": "v1.0.0", "assets": [] }), REPO, is_installer).is_err());
    }

    #[cfg(windows)]
    #[test]
    fn a_fingerprint_is_the_usual_one() {
        assert_eq!(
            digest(&mut "abc".as_bytes()).unwrap(),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(
            digest(&mut std::io::empty()).unwrap(),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
    }

    /// Asks the real GitHub: `cargo test -- --ignored real_releases`.
    #[cfg(windows)]
    #[test]
    #[ignore = "needs the internet"]
    fn real_releases_are_read_and_a_wrong_file_is_refused() {
        let ollama = latest("ollama/ollama", |n| n == "OllamaSetup.exe").unwrap().unwrap();
        assert!(
            numbers(&ollama.version).is_some() && ollama.file.bytes > 500_000_000,
            "{ollama:?}"
        );
        let small = latest("cli/cli", |n| n.ends_with("_checksums.txt")).unwrap().unwrap();
        let to = std::env::temp_dir().join(format!("apollo-update-test-{}.txt", std::process::id()));
        let mut seen = 0;
        fetch(&small.file, &to, |got, _| seen = got).unwrap();
        assert_eq!(
            (seen, sha256(&to).unwrap()),
            (small.file.bytes, small.file.sha256.clone())
        );
        std::fs::remove_file(&to).unwrap();
        let wrong = File {
            sha256: "0".repeat(64),
            ..small.file
        };
        assert!(fetch(&wrong, &to, |_, _| {}).unwrap_err().contains("not the file"));
        assert!(
            !to.exists() && !to.with_extension("part").exists(),
            "nothing wrong is kept"
        );
        assert_eq!(latest("cli/there-is-no-such-project", |_| true).unwrap(), None);
    }

    #[test]
    fn a_build_from_the_source_is_never_replaced() {
        assert_eq!(installed(), None);
    }

    #[test]
    fn how_it_went_is_told() {
        assert!(outcome("0", "0.6.0").0 && outcome("0", "0.6.0").1.contains("0.6.0"));
        for code in ["1602", "1603", "1618", "-1"] {
            assert!(!outcome(code, "0.6.0").0, "{code}");
        }
    }
}
