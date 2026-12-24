//! Model connections, the three ways the user can pick:
//!
//! - On this PC: Ollama and LM Studio (found, started on request, their
//!   models listed with whether each one can see images) or any
//!   OpenAI-compatible server the user names.
//! - API key: the key is checked with its company before it is saved (the
//!   macOS app's KeyCheck rules), then that account's models are listed.
//! - Your plan (CLI): which agent CLIs are signed in, asked of the brain
//!   (`freefall accounts --json`), which runs each CLI's own status command
//!   with its trust checks and keeps only a category.
//!
//! Everything here blocks: the UI runs it on worker threads.

use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;

use serde_json::Value;

use crate::http;

/// Freefall plans from screenshots: a model that cannot see images cannot act.
pub const RECOMMENDED_LOCAL: &str = "qwen3.5:9b";
const SMALL_LOCAL: &str = "qwen3.5:4b";
const GB: u64 = 1_000_000_000;

/// The model that fits the graphics card, and what to say about it. The big
/// one takes 9.2 GB while it works (measured, 2026-12-24): on a card with 8
/// it runs half beside it and is many times slower.
pub fn recommended_for(graphics: Option<u64>) -> (&'static str, &'static str) {
    match graphics {
        Some(m) if m >= 10 * GB => (RECOMMENDED_LOCAL, "Fits your graphics card. 6.6 GB, once."),
        Some(m) if m >= 5 * GB => (SMALL_LOCAL, "The one that fits your graphics card. 3.4 GB, once."),
        Some(_) => (
            SMALL_LOCAL,
            "3.4 GB, once. Without a big graphics card it answers slowly; an online model is quicker.",
        ),
        None => (SMALL_LOCAL, "3.4 GB, once."),
    }
}
pub const OLLAMA_URL: &str = "http://127.0.0.1:11434";
pub const LMSTUDIO_URL: &str = "http://127.0.0.1:1234";
const LOCAL_TIMEOUT: Duration = Duration::from_secs(4);
const API_TIMEOUT: Duration = Duration::from_secs(12);
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Debug, Clone, PartialEq)]
pub struct LocalModel {
    pub name: String,
    pub bytes: Option<u64>,
    /// Takes images: Some(true) sees the screen, Some(false) text only, None unknown.
    pub vision: Option<bool>,
}

#[derive(Debug, Clone, PartialEq)]
pub enum Server {
    NotInstalled,
    Stopped,
    Running(Vec<LocalModel>),
    Error(String),
}

fn no_window(cmd: &mut Command) -> &mut Command {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(CREATE_NO_WINDOW);
    }
    cmd
}

fn env_dir(var: &str) -> Option<PathBuf> {
    std::env::var_os(var).map(PathBuf::from).filter(|p| p.is_absolute())
}

/// An executable in an absolute PATH folder (never the current folder).
fn on_path(file: &str) -> Option<PathBuf> {
    let path = std::env::var_os("PATH")?;
    std::env::split_paths(&path)
        .filter(|d| d.is_absolute())
        .map(|d| d.join(file))
        .find(|p| p.is_file())
}

// ------------------------------------------------------------------ Ollama

pub fn find_ollama() -> Option<PathBuf> {
    env_dir("LOCALAPPDATA")
        .map(|d| d.join("Programs").join("Ollama").join("ollama.exe"))
        .filter(|p| p.is_file())
        .or_else(|| on_path("ollama.exe"))
}

/// A server that answers is used even without the usual install.
pub fn ollama(base: &str) -> Server {
    match ollama_models(base) {
        Ok(m) => Server::Running(m),
        Err(_) if find_ollama().is_none() => Server::NotInstalled,
        Err(e) if unreachable(&e) => Server::Stopped,
        Err(e) => Server::Error(e),
    }
}

fn unreachable(error: &str) -> bool {
    error.starts_with("could not reach") || error.starts_with("no answer")
}

pub fn ollama_models(base: &str) -> Result<Vec<LocalModel>, String> {
    let r = http::get(&format!("{base}/api/tags"), &[], LOCAL_TIMEOUT)?;
    if r.status != 200 {
        return Err(format!("Ollama answered {}", r.status));
    }
    let mut models = parse_ollama_tags(&r.json().unwrap_or_default());
    for m in &mut models {
        let body = serde_json::json!({ "model": m.name }).to_string();
        if let Ok(r) = http::request(
            "POST",
            &format!("{base}/api/show"),
            &[],
            Some(body.as_bytes()),
            LOCAL_TIMEOUT,
            4 << 20,
        ) && r.status == 200
        {
            m.vision = ollama_vision(&r.json().unwrap_or_default());
        }
    }
    Ok(models)
}

pub fn parse_ollama_tags(v: &Value) -> Vec<LocalModel> {
    v["models"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(|m| {
                    Some(LocalModel {
                        name: m["name"].as_str()?.to_string(),
                        bytes: m["size"].as_u64(),
                        vision: None,
                    })
                })
                .collect()
        })
        .unwrap_or_default()
}

/// From `/api/show`: `capabilities` lists "vision" for image models (Ollama
/// 0.6 and later); older servers do not say.
pub fn ollama_vision(v: &Value) -> Option<bool> {
    let caps = v["capabilities"].as_array()?;
    Some(caps.iter().any(|c| c.as_str() == Some("vision")))
}

/// Start Ollama: its own app (tray icon, server) when installed that way,
/// else `ollama serve` in the background. Returns at once; poll `ollama`.
pub fn start_ollama() -> Result<(), String> {
    let exe = find_ollama().ok_or("Ollama is not installed. Get it at ollama.com/download")?;
    let app = exe.with_file_name("ollama app.exe");
    let mut cmd = if app.is_file() {
        Command::new(app)
    } else {
        let mut c = Command::new(&exe);
        c.arg("serve");
        no_window(&mut c);
        c
    };
    cmd.spawn()
        .map(|_| ())
        .map_err(|e| format!("could not start Ollama: {e}"))
}

/// Download a model through Ollama's own API; `progress` gets plain lines.
pub fn pull_ollama(base: &str, model: &str, mut progress: impl FnMut(String)) -> Result<(), String> {
    let body = serde_json::json!({ "model": model, "stream": true }).to_string();
    let mut pending = Vec::new();
    let mut last_error = None;
    let mut done = false;
    let status = http::stream(
        "POST",
        &format!("{base}/api/pull"),
        &[],
        Some(body.as_bytes()),
        Duration::from_secs(600),
        |chunk| {
            pending.extend_from_slice(chunk);
            while let Some(i) = pending.iter().position(|&b| b == b'\n') {
                let line: Vec<u8> = pending.drain(..=i).collect();
                let Ok(v) = serde_json::from_slice::<Value>(&line) else {
                    continue;
                };
                if let Some(e) = v["error"].as_str() {
                    last_error = Some(e.to_string());
                    return false;
                }
                let status = v["status"].as_str().unwrap_or_default();
                if status == "success" {
                    done = true;
                }
                progress(pull_line(status, v["completed"].as_u64(), v["total"].as_u64()));
            }
            true
        },
    )?;
    match (status, last_error, done) {
        (_, Some(e), _) => Err(e),
        (200, None, true) => Ok(()),
        (200, None, false) => Err("the download stopped before it finished".into()),
        (s, None, _) => Err(format!("Ollama answered {s}")),
    }
}

pub fn pull_line(status: &str, completed: Option<u64>, total: Option<u64>) -> String {
    match (completed, total) {
        (Some(c), Some(t)) if t > 0 => format!("Downloading {}% of {}", c * 100 / t, size(t)),
        _ if status == "success" => "Downloaded".into(),
        _ => status.to_string(),
    }
}

pub fn size(bytes: u64) -> String {
    let gb = bytes as f64 / 1e9;
    if gb >= 1.0 {
        format!("{gb:.1} GB")
    } else {
        format!("{:.0} MB", bytes as f64 / 1e6)
    }
}

// ---------------------------------------------------------------- LM Studio

pub fn find_lmstudio() -> Option<PathBuf> {
    env_dir("USERPROFILE")
        .map(|d| d.join(".lmstudio").join("bin").join("lms.exe"))
        .filter(|p| p.is_file())
        .or_else(|| on_path("lms.exe"))
}

pub fn lmstudio(base: &str) -> Server {
    match lmstudio_models(base) {
        Ok(m) => Server::Running(m),
        Err(_) if find_lmstudio().is_none() => Server::NotInstalled,
        Err(e) if unreachable(&e) => Server::Stopped,
        Err(e) => Server::Error(e),
    }
}

/// LM Studio's REST API says which models take images (`type: "vlm"`); its
/// OpenAI-compatible list does not, so it is only the fallback.
pub fn lmstudio_models(base: &str) -> Result<Vec<LocalModel>, String> {
    if let Ok(r) = http::get(&format!("{base}/api/v0/models"), &[], LOCAL_TIMEOUT)
        && r.status == 200
    {
        return Ok(parse_lmstudio(&r.json().unwrap_or_default()));
    }
    openai_models(&format!("{base}/v1"), &[])
}

pub fn parse_lmstudio(v: &Value) -> Vec<LocalModel> {
    v["data"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter(|m| m["type"].as_str() != Some("embeddings"))
                .filter_map(|m| {
                    Some(LocalModel {
                        name: m["id"].as_str()?.to_string(),
                        bytes: None,
                        vision: m["type"].as_str().map(|t| t == "vlm"),
                    })
                })
                .collect()
        })
        .unwrap_or_default()
}

pub fn start_lmstudio() -> Result<(), String> {
    let lms = find_lmstudio().ok_or("LM Studio is not installed. Get it at lmstudio.ai")?;
    let mut cmd = Command::new(lms);
    cmd.args(["server", "start"]);
    no_window(&mut cmd)
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("could not start LM Studio's server: {e}"))
}

/// Any OpenAI-compatible server (`<base>/models`).
pub fn openai_models(base: &str, headers: &[(&str, &str)]) -> Result<Vec<LocalModel>, String> {
    let r = http::get(
        &format!("{}/models", base.trim_end_matches('/')),
        headers,
        LOCAL_TIMEOUT,
    )?;
    if r.status != 200 {
        return Err(format!("the server answered {}", r.status));
    }
    Ok(r.json()
        .and_then(|v| v["data"].as_array().cloned())
        .unwrap_or_default()
        .iter()
        .filter_map(|m| m["id"].as_str())
        .map(|id| LocalModel {
            name: id.to_string(),
            bytes: None,
            vision: None,
        })
        .collect())
}

/// The brain sends keys only to https URLs, or http on this computer.
pub fn base_url_allowed(url: &str) -> Result<(), String> {
    let u = http::parse(url)?;
    if u.https || http::is_loopback(&u) {
        Ok(())
    } else {
        Err("Use https, or http only for a server on this PC (127.0.0.1 or localhost).".into())
    }
}

// --------------------------------------------------------------- API keys

#[derive(Debug, Clone, PartialEq)]
pub enum Verdict {
    /// The company accepted the key.
    Valid,
    /// Accepted, but over its limit or out of credit.
    Limited,
    /// The company refused the key.
    Refused,
    /// No answer we can trust (offline, a server error): the user decides.
    Unreachable(String),
}

impl Verdict {
    pub fn saves(&self) -> bool {
        matches!(self, Verdict::Valid | Verdict::Limited)
    }

    pub fn words(&self, company: &str) -> String {
        match self {
            Verdict::Valid => format!("Key checked with {company} and saved in Windows Credential Manager."),
            Verdict::Limited => format!(
                "{company} accepted the key and it's saved, but it says the key is over its limit or out of credit."
            ),
            Verdict::Refused => format!("{company} refused this key. Check it and paste it again."),
            Verdict::Unreachable(why) => format!("Couldn't check the key ({why}). Save it anyway, or try again."),
        }
    }
}

pub fn classify(status: u16) -> Verdict {
    match status {
        200..=299 => Verdict::Valid,
        401 | 403 => Verdict::Refused,
        402 | 429 => Verdict::Limited,
        s => Verdict::Unreachable(format!("the company answered {s}")),
    }
}

/// The check request for a vendor: URL and headers (the macOS app's KeyCheck routes).
pub fn key_route(vendor: &str, key: &str) -> Option<(String, Vec<(String, String)>)> {
    let bearer = || vec![("Authorization".to_string(), format!("Bearer {key}"))];
    Some(match vendor {
        "openai" => ("https://api.openai.com/v1/models".into(), bearer()),
        "anthropic" => (
            "https://api.anthropic.com/v1/models?limit=100".into(),
            vec![
                ("x-api-key".into(), key.to_string()),
                ("anthropic-version".into(), "2023-06-01".into()),
            ],
        ),
        "gemini" => (
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200".into(),
            vec![("x-goog-api-key".into(), key.to_string())],
        ),
        "openrouter" => ("https://openrouter.ai/api/v1/key".into(), bearer()),
        "deepseek" => ("https://api.deepseek.com/models".into(), bearer()),
        _ => return None,
    })
}

/// Check `key` with its company; on success also the account's models
/// (OpenRouter: its public catalog of image-taking models).
pub fn check_key(vendor: &str, key: &str) -> (Verdict, Vec<String>) {
    let key = key.trim();
    let Some((url, headers)) = key_route(vendor, key) else {
        return (Verdict::Unreachable("no check for this provider".into()), Vec::new());
    };
    let h: Vec<(&str, &str)> = headers.iter().map(|(k, v)| (k.as_str(), v.as_str())).collect();
    let r = match http::get(&url, &h, API_TIMEOUT) {
        Ok(r) => r,
        Err(e) => return (Verdict::Unreachable(e), Vec::new()),
    };
    let verdict = classify(r.status);
    if !verdict.saves() {
        return (verdict, Vec::new());
    }
    let models = if vendor == "openrouter" {
        openrouter_vision_models().unwrap_or_default()
    } else {
        parse_models(vendor, &r.json().unwrap_or_default())
    };
    (verdict, models)
}

/// Model ids from a provider's list, chat models only, sorted.
pub fn parse_models(vendor: &str, v: &Value) -> Vec<String> {
    let mut ids: Vec<String> = match vendor {
        "gemini" => v["models"]
            .as_array()
            .map(|a| {
                a.iter()
                    .filter(|m| {
                        m["supportedGenerationMethods"]
                            .as_array()
                            .is_some_and(|g| g.iter().any(|x| x.as_str() == Some("generateContent")))
                    })
                    .filter_map(|m| m["name"].as_str().map(|n| n.trim_start_matches("models/").to_string()))
                    .collect()
            })
            .unwrap_or_default(),
        _ => v["data"]
            .as_array()
            .map(|a| a.iter().filter_map(|m| m["id"].as_str().map(str::to_string)).collect())
            .unwrap_or_default(),
    };
    ids.retain(|id| chat_model(vendor, id));
    ids.sort();
    ids.dedup();
    ids
}

/// Drops what cannot plan: embeddings, speech, images, moderation.
pub fn chat_model(vendor: &str, id: &str) -> bool {
    let id = id.to_ascii_lowercase();
    const NOT_CHAT: [&str; 13] = [
        "embed",
        "tts",
        "whisper",
        "dall-e",
        "moderation",
        "transcribe",
        "audio",
        "realtime",
        "image",
        "davinci",
        "babbage",
        "aqa",
        "imagen",
    ];
    if NOT_CHAT.iter().any(|w| id.contains(w)) {
        return false;
    }
    match vendor {
        "gemini" => id.starts_with("gemini") || id.starts_with("gemma"),
        _ => true,
    }
}

pub fn openrouter_vision_models() -> Result<Vec<String>, String> {
    let r = http::get("https://openrouter.ai/api/v1/models", &[], API_TIMEOUT)?;
    let v = r.json().ok_or("bad OpenRouter catalog")?;
    let mut ids: Vec<String> = v["data"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter(|m| {
                    m["architecture"]["input_modalities"]
                        .as_array()
                        .is_some_and(|x| x.iter().any(|i| i.as_str() == Some("image")))
                })
                .filter_map(|m| m["id"].as_str().map(str::to_string))
                .collect()
        })
        .unwrap_or_default();
    ids.sort();
    Ok(ids)
}

// ---------------------------------------------------------- CLIs, via the brain

#[derive(Debug, Clone, PartialEq)]
pub struct Account {
    pub id: String,
    pub account: String,
    pub binary: String,
    /// signed-in, api-key-only, signed-out, unknown, timed-out or missing.
    pub state: String,
    /// Freefall can use this sign-in as a model (ChatGPT through Codex).
    pub usable: bool,
}

pub fn parse_accounts(text: &str) -> Result<Vec<Account>, String> {
    let line = text
        .lines()
        .rev()
        .find(|l| l.trim_start().starts_with('{'))
        .ok_or("no answer from the brain")?;
    let v: Value = serde_json::from_str(line).map_err(|e| e.to_string())?;
    Ok(v["accounts"]
        .as_array()
        .ok_or("bad answer from the brain")?
        .iter()
        .map(|a| Account {
            id: a["id"].as_str().unwrap_or_default().to_string(),
            account: a["account"].as_str().unwrap_or_default().to_string(),
            binary: a["binary"].as_str().unwrap_or_default().to_string(),
            state: a["state"].as_str().unwrap_or("unknown").to_string(),
            usable: a["usable"].as_bool().unwrap_or(false),
        })
        .collect())
}

fn brain_cli(python: &Path, args: &[&str], env: &[(String, String)], timeout: Duration) -> Result<String, String> {
    run_module(python, "freefall.cli", args, env, timeout)
}

/// `<spec> ready|missing` for each speech model.
pub fn speech_status(python: &Path) -> Result<String, String> {
    brain_cli(python, &["speech-model", "status"], &[], Duration::from_secs(30))
}

/// Review text travels only to this child, never on a command line.
pub fn lessons(python: &Path, change: &Value) -> Result<String, String> {
    run_module(
        python,
        "freefall.learning",
        &[],
        &[("FREEFALL_LESSON_EDIT".into(), change.to_string())],
        Duration::from_secs(10),
    )
}

fn run_module(
    python: &Path,
    module: &str,
    args: &[&str],
    env: &[(String, String)],
    timeout: Duration,
) -> Result<String, String> {
    let mut cmd = Command::new(python);
    cmd.args(["-I", "-B", "-m", module])
        .args(args)
        .envs(env.iter().map(|(k, v)| (k, v)))
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    no_window(&mut cmd);
    let child = cmd.spawn().map_err(|e| format!("could not start the brain: {e}"))?;
    let (tx, rx) = std::sync::mpsc::channel();
    let pid = child.id();
    std::thread::spawn(move || {
        let _ = tx.send(child.wait_with_output());
    });
    match rx.recv_timeout(timeout) {
        Ok(Ok(out)) => Ok(String::from_utf8_lossy(&out.stdout).into_owned()),
        Ok(Err(e)) => Err(e.to_string()),
        Err(_) => {
            kill(pid);
            Err(format!("no answer within {} s", timeout.as_secs()))
        }
    }
}

fn kill(pid: u32) {
    let mut cmd = Command::new("taskkill");
    cmd.args(["/PID", &pid.to_string(), "/T", "/F"]);
    let _ = no_window(&mut cmd).status();
}

/// Every app's notes (the brain's `notes --json`), after an optional change:
/// `["add", app, text]`, `["delete", app, "2"]` or nothing to list. Ok holds
/// the notes; Err says why a change was refused (the notes may still list).
pub fn notes(python: &Path, change: &[&str]) -> Result<Vec<(String, Vec<String>)>, String> {
    let mut args = vec!["notes", "--json"];
    args.extend_from_slice(change);
    let out = brain_cli(python, &args, &[], Duration::from_secs(30))?;
    let v: Value = out
        .lines()
        .rev()
        .find_map(|l| serde_json::from_str(l.trim()).ok())
        .ok_or("the brain gave no answer")?;
    if !v["ok"].as_bool().unwrap_or(false) {
        return Err(v["error"].as_str().unwrap_or("notes unavailable").to_string());
    }
    Ok(parse_notes(&v))
}

/// What the brain knows by heart: requests with their steps, and how much of
/// the conversations is kept.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Known {
    /// Shown or told by the user: (its name, its steps).
    pub taught: Vec<(String, Vec<String>)>,
    /// Worked out by Apollo itself.
    pub learned: Vec<(String, Vec<String>)>,
    pub conversations: u64,
}

/// `Known` (the brain's `taught --json`), after forgetting one request when
/// it is named, or every conversation.
pub fn taught(python: &Path, forget: Option<&str>, conversations: bool) -> Result<Known, String> {
    let mut args = vec!["taught", "--json"];
    if conversations {
        args.push("--forget-conversations");
    }
    if let Some(name) = forget {
        args.extend(["--forget", name]);
    }
    let out = brain_cli(python, &args, &[], Duration::from_secs(30))?;
    let v: Value = out
        .lines()
        .rev()
        .find_map(|l| serde_json::from_str(l.trim()).ok())
        .ok_or("the brain gave no answer")?;
    if !v["ok"].as_bool().unwrap_or(false) {
        return Err(v["error"].as_str().unwrap_or("the list is unavailable").to_string());
    }
    Ok(parse_known(&v))
}

fn parse_known(v: &Value) -> Known {
    let text = |v: &Value| v.as_str().map(str::to_string);
    let mut known = Known {
        conversations: v["conversations"].as_u64().unwrap_or(0),
        ..Known::default()
    };
    for r in v["taught"].as_array().into_iter().flatten() {
        let (Some(name), Some(steps)) = (text(&r["name"]), r["steps"].as_array()) else {
            continue;
        };
        let row = (name, steps.iter().filter_map(text).collect());
        if r["how"].as_str() == Some("worked") {
            known.learned.push(row);
        } else {
            known.taught.push(row);
        }
    }
    known
}

fn parse_notes(v: &Value) -> Vec<(String, Vec<String>)> {
    v["apps"]
        .as_object()
        .map(|apps| {
            apps.iter()
                .map(|(app, lines)| {
                    let lines = lines
                        .as_array()
                        .map(|a| a.iter().filter_map(|l| l.as_str().map(str::to_string)).collect())
                        .unwrap_or_default();
                    (app.clone(), lines)
                })
                .collect()
        })
        .unwrap_or_default()
}

/// Which agent CLIs are signed in (the brain's `accounts --json`).
pub fn accounts(python: &Path) -> Result<Vec<Account>, String> {
    parse_accounts(&brain_cli(
        python,
        &["accounts", "--json"],
        &[],
        Duration::from_secs(30),
    )?)
}

/// One tiny request to `spec` through the brain (`ping --json`), with the
/// environment the brain gets (keys, base URLs). (ok, plain words).
pub fn ping(python: &Path, spec: &str, env: &[(String, String)]) -> (bool, String) {
    match brain_cli(
        python,
        &["ping", "--spec", spec, "--json"],
        env,
        Duration::from_secs(120),
    ) {
        Ok(out) => match out
            .lines()
            .rev()
            .find_map(|l| serde_json::from_str::<Value>(l.trim()).ok())
        {
            Some(v) => (
                v["ok"].as_bool().unwrap_or(false),
                v["message"].as_str().unwrap_or("no answer").to_string(),
            ),
            None => (false, "the brain gave no answer".into()),
        },
        Err(e) => (false, e),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn what_it_was_taught_is_told_from_what_it_learned() {
        let known = parse_known(&json!({"ok": true, "conversations": 3, "taught": [
            {"name": "good night", "steps": ["Close Discord"], "how": "said"},
            {"name": "night light", "steps": ["Open Settings"], "how": "worked"},
            {"steps": ["no name"]},
        ]}));
        assert_eq!(
            known.taught,
            [("good night".to_string(), vec!["Close Discord".to_string()])]
        );
        assert_eq!(known.learned[0].0, "night light");
        assert_eq!((known.learned.len(), known.conversations), (1, 3));
        assert_eq!(parse_known(&json!({"ok": true})), Known::default());
    }

    #[test]
    fn ollama_lists_models_and_says_which_see_images() {
        let tags = json!({"models": [{"name": "qwen3-vl:8b", "size": 6_100_000_000u64}, {"name": "llama3.2:3b", "size": 2_000_000_000u64}, {"nope": 1}]});
        let m = parse_ollama_tags(&tags);
        assert_eq!(m.len(), 2);
        assert_eq!((m[0].name.as_str(), m[0].bytes), ("qwen3-vl:8b", Some(6_100_000_000)));
        assert_eq!(
            ollama_vision(&json!({"capabilities": ["completion", "vision"]})),
            Some(true)
        );
        assert_eq!(
            ollama_vision(&json!({"capabilities": ["completion", "tools"]})),
            Some(false)
        );
        assert_eq!(
            ollama_vision(&json!({"modelfile": "..."})),
            None,
            "older servers do not say"
        );
    }

    #[test]
    fn lmstudio_marks_vision_models_and_drops_embeddings() {
        let v = json!({"data": [
            {"id": "qwen2.5-vl-7b", "type": "vlm"},
            {"id": "llama-3.1-8b", "type": "llm"},
            {"id": "nomic-embed", "type": "embeddings"}
        ]});
        let m = parse_lmstudio(&v);
        assert_eq!(
            m.iter().map(|x| (x.name.as_str(), x.vision)).collect::<Vec<_>>(),
            [("qwen2.5-vl-7b", Some(true)), ("llama-3.1-8b", Some(false))]
        );
    }

    #[test]
    fn key_checks_read_like_the_mac_app() {
        assert_eq!(classify(200), Verdict::Valid);
        assert_eq!(classify(401), Verdict::Refused);
        assert_eq!(classify(403), Verdict::Refused);
        assert_eq!(classify(429), Verdict::Limited);
        assert_eq!(classify(402), Verdict::Limited);
        assert!(matches!(classify(500), Verdict::Unreachable(_)));
        assert!(Verdict::Valid.saves() && Verdict::Limited.saves());
        assert!(!Verdict::Refused.saves() && !Verdict::Unreachable(String::new()).saves());
    }

    #[test]
    fn keys_go_only_in_headers_to_the_companys_own_api() {
        for vendor in ["openai", "anthropic", "gemini", "openrouter", "deepseek"] {
            let (url, headers) = key_route(vendor, "SECRET").unwrap();
            assert!(url.starts_with("https://"), "{vendor}");
            assert!(!url.contains("SECRET"), "{vendor}: never in the URL");
            assert!(headers.iter().any(|(_, v)| v.contains("SECRET")), "{vendor}");
        }
        assert_eq!(key_route("ollama", "x"), None);
    }

    #[test]
    fn model_lists_keep_chat_models_only() {
        let openai = json!({"data": [{"id": "gpt-6-luna"}, {"id": "text-embedding-3-large"}, {"id": "tts-1"}, {"id": "whisper-1"}, {"id": "gpt-image-1"}, {"id": "o5-mini"}]});
        assert_eq!(parse_models("openai", &openai), ["gpt-6-luna", "o5-mini"]);
        let gemini = json!({"models": [
            {"name": "models/gemini-3.1-flash-lite", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/imagen-4", "supportedGenerationMethods": ["predict"]}
        ]});
        assert_eq!(parse_models("gemini", &gemini), ["gemini-3.1-flash-lite"]);
        let anthropic = json!({"data": [{"id": "claude-opus-5-5"}, {"id": "claude-haiku-5-5"}]});
        assert_eq!(
            parse_models("anthropic", &anthropic),
            ["claude-haiku-5-5", "claude-opus-5-5"]
        );
    }

    #[test]
    fn keys_reach_only_https_or_this_pc() {
        assert!(base_url_allowed("https://gateway.example/v1").is_ok());
        assert!(base_url_allowed("http://127.0.0.1:8000/v1").is_ok());
        assert!(base_url_allowed("http://localhost:1234/v1").is_ok());
        assert!(base_url_allowed("http://192.168.1.5:8000/v1").is_err());
        assert!(base_url_allowed("ftp://x").is_err());
    }

    #[test]
    fn accounts_from_the_brain_parse() {
        let out = "note: something\n{\"accounts\": [{\"id\": \"codex\", \"account\": \"ChatGPT\", \"binary\": \"codex\", \"state\": \"signed-in\", \"usable\": true}, {\"id\": \"claude\", \"account\": \"Claude\", \"binary\": \"claude\", \"state\": \"missing\", \"usable\": false}]}\n";
        let a = parse_accounts(out).unwrap();
        assert_eq!(a.len(), 2);
        assert!(a[0].usable && a[0].state == "signed-in");
        assert_eq!(a[1].state, "missing");
        assert!(parse_accounts("nothing").is_err());
    }

    /// Against the real servers and APIs on this machine: `cargo test -- --ignored live`.
    #[test]
    #[ignore = "network and local servers"]
    fn live_connections() {
        eprintln!("ollama installed: {:?}", find_ollama().is_some());
        eprintln!("ollama: {:?}", ollama(OLLAMA_URL));
        eprintln!("lm studio installed: {:?}", find_lmstudio().is_some());
        eprintln!("lm studio: {:?}", lmstudio(LMSTUDIO_URL));
        let (verdict, models) = check_key("openai", "sk-freefall-not-a-real-key");
        eprintln!("fake OpenAI key: {verdict:?} ({} models)", models.len());
        assert_eq!(verdict, Verdict::Refused);
        let catalog = openrouter_vision_models().unwrap();
        eprintln!(
            "OpenRouter image models: {} (e.g. {:?})",
            catalog.len(),
            catalog.first()
        );
        assert!(!catalog.is_empty());
        if let Some(py) = crate::engine::brain_python() {
            eprintln!("accounts: {:?}", accounts(&py));
        }
    }

    #[test]
    fn pull_progress_reads_plainly() {
        assert_eq!(
            pull_line("pulling abc", Some(50_000_000), Some(200_000_000)),
            "Downloading 25% of 200 MB"
        );
        assert_eq!(
            pull_line("pulling abc", Some(3_050_000_000), Some(6_100_000_000)),
            "Downloading 50% of 6.1 GB"
        );
        assert_eq!(pull_line("success", None, None), "Downloaded");
        assert_eq!(
            pull_line("verifying sha256 digest", None, None),
            "verifying sha256 digest"
        );
    }

    #[test]
    fn the_model_that_fits_the_graphics_card() {
        // As cards tell their size: 11, 8, 6 and 24 GB, and one that shares the PC's memory.
        let model = |gib: f64| recommended_for(Some((gib * 1024.0 * 1024.0 * 1024.0) as u64)).0;
        assert_eq!(
            (model(10.9), model(23.5), model(9.8)),
            ("qwen3.5:9b", "qwen3.5:9b", "qwen3.5:9b")
        );
        assert_eq!(
            (model(7.9), model(5.9), model(0.125)),
            ("qwen3.5:4b", "qwen3.5:4b", "qwen3.5:4b")
        );
        assert!(recommended_for(Some(128 << 20)).1.contains("slowly") && !recommended_for(None).1.contains("slowly"));
    }
}
