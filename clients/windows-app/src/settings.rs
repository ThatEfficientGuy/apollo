//! The app's settings, kept in `%APPDATA%\Apollo\app.json`. Model keys are
//! never kept here: they live in Windows Credential Manager
//! ([`crate::credentials`]) and reach the brain as environment variables.

use std::path::PathBuf;

use freefall_client_core::protocol::Mode;
use serde::{Deserialize, Serialize};

/// How a provider is reached: the three choices on the Models page.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    /// A model server on this PC: nothing leaves it.
    Local,
    /// A company's API with the user's key.
    Api,
    /// The user's plan through a signed-in CLI (ChatGPT through Codex).
    Plan,
    /// The scripted demo: no key, no network, never acts.
    Demo,
}

/// A planner provider the app offers, with the key variable the brain reads.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Provider {
    /// The vendor in the brain's provider spec (`vendor:model`).
    pub vendor: &'static str,
    pub label: &'static str,
    pub kind: Kind,
    /// The model picked when the user names none (the brain's first-model picks).
    pub default_model: &'static str,
    /// The environment variable the brain reads the key from. None: no key.
    pub key_env: Option<&'static str>,
    /// The server address when the user names none (local servers only).
    pub default_url: Option<&'static str>,
}

const fn api(vendor: &'static str, label: &'static str, model: &'static str, key: &'static str) -> Provider {
    Provider {
        vendor,
        label,
        kind: Kind::Api,
        default_model: model,
        key_env: Some(key),
        default_url: None,
    }
}

const fn local(vendor: &'static str, label: &'static str, model: &'static str, url: &'static str) -> Provider {
    Provider {
        vendor,
        label,
        kind: Kind::Local,
        default_model: model,
        key_env: None,
        default_url: Some(url),
    }
}

pub const PROVIDERS: [Provider; 10] = [
    local("ollama", "Ollama", "qwen3.5:9b", "http://localhost:11434/v1"),
    local("lmstudio", "LM Studio", "", "http://localhost:1234/v1"),
    local("openai-compatible", "Custom server", "", "http://localhost:8000/v1"),
    api("openai", "OpenAI", "gpt-6-luna", "OPENAI_API_KEY"),
    api("anthropic", "Anthropic", "claude-haiku-5-5", "ANTHROPIC_API_KEY"),
    api("gemini", "Gemini", "gemini-3.1-flash-lite", "GEMINI_API_KEY"),
    api(
        "openrouter",
        "OpenRouter",
        "anthropic/claude-haiku-5.5",
        "OPENROUTER_API_KEY",
    ),
    api("deepseek", "DeepSeek", "deepseek-flash", "DEEPSEEK_API_KEY"),
    Provider {
        vendor: "chatgpt",
        label: "ChatGPT plan",
        kind: Kind::Plan,
        default_model: "default",
        key_env: None,
        default_url: None,
    },
    Provider {
        vendor: "fake",
        label: "Demo",
        kind: Kind::Demo,
        default_model: "demo",
        key_env: None,
        default_url: None,
    },
];

pub fn provider(vendor: &str) -> Provider {
    PROVIDERS
        .iter()
        .copied()
        .find(|p| p.vendor == vendor)
        .unwrap_or(PROVIDERS[PROVIDERS.len() - 1])
}

pub fn providers(kind: Kind) -> impl Iterator<Item = Provider> {
    PROVIDERS.into_iter().filter(move |p| p.kind == kind)
}

/// Model names that take images, for servers that do not say (the brain's
/// first_model.VISION_HINTS, kept in step).
pub const VISION_HINTS: [&str; 13] = [
    "qwen3-vl",
    "qwen2.5vl",
    "qwen3.5",
    "holo",
    "llava",
    "llama3.2-vision",
    "minicpm-v",
    "moondream",
    "gemma3",
    "granite3.2-vision",
    "mistral-small3",
    "-vl",
    "vision",
];

pub fn looks_visual(model: &str) -> bool {
    let m = model.to_ascii_lowercase();
    VISION_HINTS.iter().any(|h| m.contains(h))
}

/// The brain's environment variable for a provider's server address
/// (`FREEFALL_<VENDOR>_BASE_URL`, config.py).
pub fn base_url_env(vendor: &str) -> String {
    format!("FREEFALL_{}_BASE_URL", vendor.to_ascii_uppercase().replace('-', "_"))
}

/// Speech-to-text choices for push to talk: (label, brain `stt` spec).
/// An empty spec turns push to talk off.
pub const SPEECH: [(&str, &str); 6] = [
    ("Off", ""),
    ("Whisper", "whisper:turbo"),
    ("Whisper, small", "whisper:small"),
    ("Parakeet", "parakeet:v3"),
    ("OpenAI", "openai:gpt-4o-mini-transcribe"),
    ("Gemini", "gemini:gemini-3.1-flash-lite"),
];

/// A speech spec that runs on this computer (a model the brain downloads).
pub fn speech_is_local(spec: &str) -> bool {
    ["whisper:", "parakeet:", "canary:"].iter().any(|p| spec.starts_with(p))
}

/// Talk key choices (global-hotkey's accelerator syntax).
pub const TALK_KEYS: [&str; 4] = ["Control+Space", "Control+Shift+Space", "Control+Alt+Space", "F8"];

/// Quick-ask key choices: the key that opens the ask bar. Alt+Space replaces
/// Windows' own Alt+Space window menu while Freefall runs.
pub const ASK_KEYS: [&str; 4] = ["Alt+Space", "Alt+Shift+Space", "Control+Alt+K", "F9"];

/// A key's name as people write it (`Control+Space` -> `Ctrl+Space`).
pub fn key_label(key: &str) -> String {
    key.replace("Control", "Ctrl")
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    /// Planner vendor, one of [`PROVIDERS`].
    pub provider: String,
    /// Planner model; empty: the provider's default.
    pub model: String,
    /// The server address for a local provider; empty: its default.
    pub base_url: String,
    /// `dry-run`, `background`, `guide` or `drive`.
    pub mode: String,
    /// Private mode: the executable name of the one app Freefall sees and
    /// acts in (`notepad`). Empty: the full primary display.
    pub private_app: String,
    pub require_brave_pair: bool,
    /// The brain's speech-to-text spec; empty: push to talk off.
    pub stt: String,
    pub talk_key: String,
    /// Opens the quick-ask bar.
    pub ask_key: String,
    /// The user accepted the Drive consent (real mouse and keyboard).
    pub drive_consent: bool,
    /// The first-run page was seen.
    pub onboarded: bool,
    /// Long edge, in pixels, of screenshots sent to a vision model on this PC
    /// that points on a 0-1000 grid (Qwen3.5, Qwen3-VL). 0: as captured.
    pub local_image_edge: u32,
    /// Remember recent requests and stated preferences (memory.rs) and give
    /// them to the model as context, as the macOS app does by default.
    pub memory: bool,
    /// Propose local lessons and recall only those reviewed by the user.
    pub learning: bool,
    /// Opt in to extra reasoning on supported local Ollama models.
    pub ollama_thinking: bool,
    /// How his message boxes look, changed by voice (look.rs).
    pub look: crate::look::Look,
}

/// Screen detail for models on this PC: (long edge, label, help). Measured
/// with Qwen3.5 9B on a GTX 1080 Ti, a full-screen step at 1920 px took about
/// 8 s, at 1024 px about 3 s.
pub const IMAGE_EDGES: &[(u32, &str, &str)] = &[
    (
        0,
        "Full detail",
        "I read the smallest text. The slowest. This is how I start.",
    ),
    (1024, "Balanced", "Quicker. Small text gets harder to read."),
    (768, "Fastest", "The quickest. I miss small text and small buttons."),
];

impl Default for Settings {
    fn default() -> Self {
        Settings {
            provider: "fake".into(),
            model: String::new(),
            base_url: String::new(),
            mode: "dry-run".into(),
            private_app: String::new(),
            require_brave_pair: false,
            stt: String::new(),
            talk_key: TALK_KEYS[0].into(),
            ask_key: ASK_KEYS[0].into(),
            drive_consent: false,
            onboarded: false,
            local_image_edge: 0,
            memory: true,
            learning: true,
            ollama_thinking: false,
            look: Default::default(),
        }
    }
}

impl Settings {
    pub fn path() -> Option<PathBuf> {
        let base = std::env::var_os("APPDATA").map(PathBuf::from)?;
        Some(crate::moved::folder(&base).join("app.json"))
    }

    pub fn load() -> Settings {
        let mut read: Settings = Self::path()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .and_then(|t| serde_json::from_str(&t).ok())
            .unwrap_or_default();
        read.look = read.look.fixed();
        read
    }

    pub fn save(&self) -> Result<(), String> {
        let path = Self::path().ok_or("no APPDATA folder")?;
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir).map_err(|e| format!("cannot create {}: {e}", dir.display()))?;
        }
        let text = serde_json::to_string_pretty(self).map_err(|e| e.to_string())?;
        std::fs::write(&path, text).map_err(|e| format!("cannot write {}: {e}", path.display()))
    }

    pub fn mode(&self) -> Mode {
        Mode::parse(&self.mode).unwrap_or(Mode::DryRun)
    }

    pub fn provider(&self) -> Provider {
        provider(&self.provider)
    }

    /// The server address the brain uses for a local provider, if any.
    pub fn base_url(&self) -> Option<String> {
        let p = self.provider();
        let url = self.base_url.trim().trim_end_matches('/');
        match (p.kind, url.is_empty()) {
            (Kind::Local, false) => Some(url.to_string()),
            (Kind::Local, true) => p.default_url.map(str::to_string),
            _ => None,
        }
    }

    /// The brain's planner spec, `vendor:model`.
    pub fn provider_spec(&self) -> String {
        let p = self.provider();
        let model = if self.model.trim().is_empty() {
            p.default_model
        } else {
            self.model.trim()
        };
        format!("{}:{model}", p.vendor)
    }

    pub fn private_app(&self) -> Option<String> {
        let name = self.private_app.trim().trim_end_matches(".exe");
        (!name.is_empty()).then(|| name.to_string())
    }
}

pub fn mode_label(mode: Mode) -> &'static str {
    match mode {
        Mode::DryRun => "Practice",
        Mode::Background => "One app",
        Mode::Guide => "Show me",
        Mode::Drive => "Hands-on",
    }
}

pub const MODES: [Mode; 4] = [Mode::Drive, Mode::Background, Mode::Guide, Mode::DryRun];

pub fn mode_help(mode: Mode) -> &'static str {
    match mode {
        Mode::DryRun => "I only say what I would do.",
        Mode::Guide => "I point and explain. You click.",
        Mode::Background => "I work in one app. Your mouse stays free.",
        Mode::Drive => "I click and type for you.",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_default_is_the_offline_demo_in_dry_run() {
        let s = Settings::default();
        assert_eq!(s.provider_spec(), "fake:demo");
        assert_eq!(s.mode(), Mode::DryRun);
        assert!(!s.drive_consent);
    }

    #[test]
    fn a_named_model_wins_over_the_default() {
        let s = Settings {
            provider: "anthropic".into(),
            model: " claude-opus-5-5 ".into(),
            ..Settings::default()
        };
        assert_eq!(s.provider_spec(), "anthropic:claude-opus-5-5");
        let s = Settings {
            provider: "openrouter".into(),
            ..Settings::default()
        };
        assert_eq!(s.provider_spec(), "openrouter:anthropic/claude-haiku-5.5");
    }

    #[test]
    fn every_connection_kind_has_providers_and_local_ones_an_address() {
        for kind in [Kind::Local, Kind::Api, Kind::Plan, Kind::Demo] {
            assert!(providers(kind).next().is_some(), "{kind:?}");
        }
        assert!(providers(Kind::Local).all(|p| p.default_url.is_some() && p.key_env.is_none()));
        assert!(providers(Kind::Api).all(|p| p.key_env.is_some() && p.default_url.is_none()));
        assert_eq!(
            provider("nope").vendor,
            "fake",
            "an unknown vendor falls back to the safe demo"
        );
    }

    #[test]
    fn local_servers_get_their_address_and_apis_none() {
        let s = Settings {
            provider: "lmstudio".into(),
            model: "qwen2.5-vl-7b".into(),
            ..Settings::default()
        };
        assert_eq!(s.provider_spec(), "lmstudio:qwen2.5-vl-7b");
        assert_eq!(s.base_url().as_deref(), Some("http://localhost:1234/v1"));
        let s = Settings {
            provider: "openai-compatible".into(),
            base_url: "http://127.0.0.1:8000/v1/".into(),
            model: "m".into(),
            ..Settings::default()
        };
        assert_eq!(s.base_url().as_deref(), Some("http://127.0.0.1:8000/v1"));
        assert_eq!(base_url_env("openai-compatible"), "FREEFALL_OPENAI_COMPATIBLE_BASE_URL");
        let s = Settings {
            provider: "openai".into(),
            base_url: "http://x".into(),
            ..Settings::default()
        };
        assert_eq!(s.base_url(), None);
    }

    #[test]
    fn the_chatgpt_plan_uses_codexs_default_model() {
        let s = Settings {
            provider: "chatgpt".into(),
            ..Settings::default()
        };
        assert_eq!(s.provider_spec(), "chatgpt:default");
    }

    #[test]
    fn vision_names_follow_the_brains_hints() {
        assert!(looks_visual("qwen3-vl:8b") && looks_visual("llava:13b") && looks_visual("Qwen2.5-VL-7B"));
        assert!(!looks_visual("llama3.2:3b"));
    }

    #[test]
    fn private_app_drops_the_exe_suffix() {
        let s = Settings {
            private_app: "Notepad.exe".into(),
            ..Settings::default()
        };
        assert_eq!(s.private_app().as_deref(), Some("Notepad"));
        assert_eq!(Settings::default().private_app(), None);
    }

    #[test]
    fn old_files_fill_in_missing_fields() {
        let s: Settings = serde_json::from_str(r#"{"provider":"openai"}"#).unwrap();
        assert_eq!(s.provider, "openai");
        assert_eq!(s.talk_key, TALK_KEYS[0]);
        assert_eq!(s.ask_key, "Alt+Space");
        // Nothing chosen: every pixel of the screen, so that no text is missed.
        assert_eq!(s.local_image_edge, 0);
        assert!(!s.ollama_thinking);
        let enabled = Settings {
            ollama_thinking: true,
            ..s.clone()
        };
        let saved = serde_json::to_string(&enabled).unwrap();
        assert!(serde_json::from_str::<Settings>(&saved).unwrap().ollama_thinking);
        assert!(IMAGE_EDGES.iter().any(|&(edge, ..)| edge == s.local_image_edge));
    }

    #[test]
    fn the_quick_ask_and_talk_keys_never_collide() {
        for ask in ASK_KEYS {
            assert!(!TALK_KEYS.contains(&ask), "{ask}");
        }
        assert_eq!(key_label("Control+Alt+K"), "Ctrl+Alt+K");
    }

    #[test]
    fn on_device_speech_is_told_apart_from_hosted() {
        assert!(speech_is_local("whisper:turbo"));
        assert!(speech_is_local("parakeet:v3"));
        assert!(!speech_is_local("openai:gpt-4o-mini-transcribe"));
        assert!(!speech_is_local(""));
    }
}
