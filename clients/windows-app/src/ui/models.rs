//! The Models page: choose how Freefall thinks, the user's choice every time.
//!
//! - On this PC: Ollama and LM Studio, found and started on request, their
//!   models listed with whether each can see the screen; or a custom server.
//! - API key: pick the company, paste the key, it is checked with that company
//!   before it is saved, then that account's models are offered.
//! - Your plan (CLI): ChatGPT through a signed-in Codex CLI, no key. A
//!   signed-in Claude Code or Antigravity leads to the matching API key.
//!
//! Probing runs on worker threads; the page reads `Found` and never waits.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use super::kit::{Feel, icons as i};
use super::window::choice_row;
use super::*;
use crate::connect::{self, Account, LocalModel, Server, Verdict};
use crate::settings::{self, Kind, Provider, providers};

pub(super) enum KeyState {
    Checking,
    Done(Verdict, Vec<String>),
}

pub(super) enum TestState {
    Running(String),
    Done { spec: String, ok: bool, words: String },
}

/// What the workers found. Shared with them; the UI only reads it.
#[derive(Default)]
pub(super) struct Found {
    ollama: Option<Server>,
    lmstudio: Option<Server>,
    custom: Option<Result<Vec<LocalModel>, String>>,
    scanning: bool,
    accounts: Option<Result<Vec<Account>, String>>,
    accounts_busy: bool,
    keys: HashMap<String, KeyState>,
    /// A local server being started ("Ollama", "LM Studio").
    starting: Option<String>,
    pull: Option<String>,
    pull_result: Option<Result<(), String>>,
    test: Option<TestState>,
}

/// A model chosen on the page, not yet in use.
#[derive(Clone, PartialEq, Debug)]
pub(super) struct Pick {
    pub vendor: String,
    pub model: String,
    pub base_url: String,
}

pub(super) struct ModelsState {
    tab: Kind,
    api_vendor: &'static str,
    key_draft: String,
    url_draft: String,
    other_model: String,
    pub pick: Option<Pick>,
    pub private_draft: String,
    pub note: Option<String>,
    found: Arc<Mutex<Found>>,
    scanned: bool,
}

impl ModelsState {
    #[cfg(test)]
    pub fn for_pictures(s: &Settings) -> Self {
        let mut m = Self::new(s);
        m.scanned = true;
        let model = |name: &str, vision| LocalModel {
            name: name.into(),
            vision,
            bytes: None,
        };
        set(&m.found, |f| {
            f.ollama = Some(Server::Running(vec![
                model("qwen3.5:9b", Some(true)),
                model("llama3.2:3b", Some(false)),
            ]));
            f.lmstudio = Some(Server::NotInstalled);
        });
        m
    }

    pub fn new(s: &Settings) -> Self {
        let p = s.provider();
        ModelsState {
            tab: match p.kind {
                Kind::Api => Kind::Api,
                Kind::Plan => Kind::Plan,
                _ => Kind::Local,
            },
            api_vendor: if p.kind == Kind::Api { p.vendor } else { "openai" },
            key_draft: String::new(),
            url_draft: if s.provider == "openai-compatible" {
                s.base_url.clone()
            } else {
                String::new()
            },
            other_model: String::new(),
            pick: None,
            private_draft: s.private_app.clone(),
            note: None,
            found: Arc::new(Mutex::new(Found::default())),
            scanned: false,
        }
    }

    /// `--open models:<tab>`.
    pub fn open_tab(&mut self, tab: &str) {
        match tab.trim() {
            "local" => self.tab = Kind::Local,
            "api" => self.tab = Kind::Api,
            "plan" => self.tab = Kind::Plan,
            _ => {}
        }
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, Found> {
        self.found.lock().unwrap_or_else(|e| e.into_inner())
    }
}

/// Run `job` on a worker thread with the shared state, then wake the UI.
fn work(found: &Arc<Mutex<Found>>, ctx: &egui::Context, job: impl FnOnce(&Mutex<Found>) + Send + 'static) {
    let (found, ctx) = (found.clone(), ctx.clone());
    std::thread::spawn(move || {
        job(&found);
        ctx.request_repaint();
    });
}

fn set(found: &Mutex<Found>, f: impl FnOnce(&mut Found)) {
    f(&mut found.lock().unwrap_or_else(|e| e.into_inner()));
}

const KEY_PAGES: [(&str, &str); 5] = [
    ("openai", "platform.openai.com/api-keys"),
    ("anthropic", "console.anthropic.com/settings/keys"),
    ("gemini", "aistudio.google.com/apikey"),
    ("openrouter", "openrouter.ai/keys"),
    ("deepseek", "platform.deepseek.com/api_keys"),
];

impl App {
    pub(super) fn page_models(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Brain", "Where I do my thinking.");
        self.banner(ui);
        self.models_body(ui);
    }

    /// The page without its title: also the wizard's model step.
    pub(super) fn models_body(&mut self, ui: &mut egui::Ui) {
        if !self.models.scanned {
            self.models.scanned = true;
            self.scan_local();
            self.scan_accounts();
        }
        self.in_use(ui);
        self.pick_footer(ui);
        let kinds = [Kind::Local, Kind::Api, Kind::Plan];
        let tile = |kind: Kind, glyph, title, detail, color| kit::Tile {
            glyph,
            title,
            detail,
            on: self.models.tab == kind,
            color,
        };
        let tiles = [
            tile(Kind::Local, i::LOCK, "On this PC", "Free and private.", OK),
            tile(Kind::Api, i::GLOBE, "With a key", "GPT, Claude, Gemini…", ACCENT_LIGHT),
            tile(
                Kind::Plan,
                i::PERSON,
                "ChatGPT plan",
                "Uses the plan you pay for.",
                ACCENT_LIGHT,
            ),
        ];
        if let Some(n) = kit::grid(ui, &tiles, 3, 112.0, true) {
            self.models.tab = kinds[n];
        }
        ui.add_space(4.0);
        match self.models.tab {
            Kind::Local => self.local_tab(ui),
            Kind::Api => kit::sheet(ui, |ui| self.api_tab(ui)),
            _ => self.plan_tab(ui),
        }
        kit::more(ui, "More options", |ui| {
            if self.models.tab == Kind::Local {
                self.local_more(ui);
            }
            if self.settings.provider != "fake" {
                kit::sheet(ui, |ui| {
                    let mut demo = false;
                    kit::row(
                        ui,
                        i::EYE,
                        kit::FAINT,
                        "Demo",
                        "No model. It shows how I look, and does nothing.",
                        |ui| {
                            demo = kit::button(ui, None, "Use it", Feel::Plain).clicked();
                        },
                    );
                    if demo {
                        self.use_pick(Pick {
                            vendor: "fake".into(),
                            model: String::new(),
                            base_url: String::new(),
                        });
                    }
                });
            }
        });
    }

    /// Thinking, screen detail and a server of one's own.
    fn local_more(&mut self, ui: &mut egui::Ui) {
        if self.settings.provider == "ollama" {
            kit::sheet(ui, |ui| {
                let idle = !self.running && !self.listening && self.recording.is_none();
                let mut on = self.settings.ollama_thinking;
                let line = if idle {
                    "Better plans, slower answers."
                } else {
                    "Turn listening off to change this."
                };
                ui.add_enabled_ui(idle, |ui| {
                    if kit::switch_row(ui, i::IDEA, "Think longer", line, &mut on) {
                        let mut s = self.settings.clone();
                        s.ollama_thinking = on;
                        self.apply(s);
                    }
                });
            });
        }
        self.detail_choice(ui);
        let custom = self.models.lock().custom.clone();
        kit::sheet(ui, |ui| {
            ui.label(kit::title("Your own server", 15.0));
            ui.label(kit::quiet("vLLM, llama.cpp, LocalAI: anything that speaks like OpenAI.").size(12.5));
            kit::bar(ui, 38.0, |ui| {
                ui.add(kit::field(&mut self.models.url_draft, "http://127.0.0.1:8000/v1").desired_width(300.0));
                if kit::button(ui, None, "Connect", Feel::Plain).clicked() {
                    let url = self.models.url_draft.trim().trim_end_matches('/').to_string();
                    match connect::base_url_allowed(&url) {
                        Ok(()) => work(&self.models.found, &self.ctx, move |f| {
                            let r = connect::openai_models(&url, &[]);
                            set(f, |f| f.custom = Some(r));
                        }),
                        Err(e) => set(&self.models.found, |f| f.custom = Some(Err(e))),
                    }
                }
            });
            match custom {
                Some(Ok(models)) => {
                    let url = self.models.url_draft.trim().trim_end_matches('/').to_string();
                    self.model_rows(ui, "openai-compatible", &url, &models);
                }
                Some(Err(e)) => {
                    ui.label(RichText::new(e).color(DANGER).size(12.5));
                }
                None => {}
            }
        });
    }

    /// How many pixels of the screen the model gets: also a step of the first run.
    pub(super) fn detail_choice(&mut self, ui: &mut egui::Ui) {
        kit::sheet(ui, |ui| {
            if self.wizard.is_none() {
                ui.label(kit::title("How closely I look at the screen", 15.0));
            }
            for &(edge, label, help) in settings::IMAGE_EDGES {
                if choice_row(ui, self.settings.local_image_edge == edge, label, help)
                    && self.settings.local_image_edge != edge
                {
                    let mut s = self.settings.clone();
                    s.local_image_edge = edge;
                    self.apply(s);
                }
            }
        });
    }

    /// The model in use, who gets the screen, and Test.
    fn in_use(&mut self, ui: &mut egui::Ui) {
        let spec = self.settings.provider_spec();
        let test = self.test_line(&spec);
        let line = match &test {
            Some((_, words)) => words.clone(),
            None => self.privacy_lines().first().cloned().unwrap_or_default(),
        };
        let color = match &test {
            Some((true, _)) => OK,
            Some((false, _)) => DANGER,
            None => ACCENT_LIGHT,
        };
        kit::sheet(ui, |ui| {
            let mut press = false;
            kit::row(ui, i::CHIP, color, &self.model_line(), &line, |ui| {
                let busy = matches!(self.models.lock().test, Some(TestState::Running(_)));
                if busy {
                    busy_indicator(ui);
                } else {
                    press = kit::button(ui, None, "Test", Feel::Plain).clicked();
                }
            });
            if press {
                self.test(self.settings.clone());
            }
        });
    }

    /// The last test of `spec`, in words: (passed, line).
    fn test_line(&self, spec: &str) -> Option<(bool, String)> {
        match &self.models.lock().test {
            Some(TestState::Running(s)) if s == spec => Some((true, "Testing: one tiny request…".into())),
            Some(TestState::Done { spec: s, ok, words }) if s == spec => Some((
                *ok,
                if *ok {
                    format!("Connected. {}", words.trim_start_matches("ok").trim())
                } else {
                    format!("Not working: {}", words.trim_start_matches("FAIL").trim())
                },
            )),
            _ => None,
        }
    }

    // ------------------------------------------------------------- this PC

    fn local_tab(&mut self, ui: &mut egui::Ui) {
        let (ollama, lmstudio, starting, pull, pull_result, scanning) = {
            let f = self.models.lock();
            (
                f.ollama.clone(),
                f.lmstudio.clone(),
                f.starting.clone(),
                f.pull.clone(),
                f.pull_result.clone(),
                f.scanning,
            )
        };
        let has_eyes = matches!(&ollama, Some(Server::Running(m)) if m.iter().any(sees));
        let ollama_up = matches!(&ollama, Some(Server::Running(_)));
        for (vendor, label, state, get) in [
            ("ollama", "Ollama", ollama, "https://ollama.com/download"),
            ("lmstudio", "LM Studio", lmstudio, "https://lmstudio.ai"),
        ] {
            let busy = starting.as_deref() == Some(label);
            // One is enough: the one that is not there only shows when
            // neither is.
            if vendor == "lmstudio" && ollama_up && matches!(state, Some(Server::NotInstalled)) {
                continue;
            }
            kit::sheet(ui, |ui| {
                self.server_block(ui, vendor, label, state, busy, get);
                if vendor == "ollama" && ollama_up && !has_eyes {
                    let mut press = false;
                    let (model, about) = connect::recommended_for(freefall_windows::win::graphics::memory());
                    let name = format!("Get {model}");
                    let line = pull.clone().unwrap_or(about.into());
                    kit::row(ui, i::DOWN, ACCENT_LIGHT, &name, &line, |ui| {
                        if pull.is_some() {
                            busy_indicator(ui);
                        } else {
                            press = kit::button(ui, None, "Download", Feel::Main).clicked();
                        }
                    });
                    if press {
                        self.pull(model);
                    }
                }
                if let (Some(Err(e)), "ollama") = (&pull_result, vendor) {
                    ui.label(RichText::new(format!("Download failed: {e}")).color(DANGER).size(12.5));
                }
            });
        }
        if scanning {
            busy_indicator(ui);
        } else if kit::sized_button(ui, Some(i::REFRESH), "Look again", Feel::Plain, 0.0, 30.0).clicked() {
            self.scan_local();
        }
        ui.add_space(6.0);
    }

    fn server_block(
        &mut self,
        ui: &mut egui::Ui,
        vendor: &str,
        label: &str,
        state: Option<Server>,
        starting: bool,
        get: &str,
    ) {
        let (color, line) = match &state {
            None => (kit::FAINT, "Looking…".to_string()),
            Some(Server::NotInstalled) => (kit::FAINT, "Not on this PC yet. It is free.".into()),
            Some(Server::Stopped) if starting => (WARN, "Starting…".into()),
            Some(Server::Stopped) => (WARN, "Installed, not running.".into()),
            Some(Server::Running(m)) if m.is_empty() => (WARN, "Running, but it has no model yet.".into()),
            Some(Server::Running(_)) => (OK, "Running. Pick a model that sees your screen.".into()),
            Some(Server::Error(e)) => (DANGER, e.clone()),
        };
        let mut start = false;
        kit::row(ui, i::CHIP, color, label, &line, |ui| match &state {
            None => busy_indicator(ui),
            Some(Server::NotInstalled) => {
                ui.hyperlink_to(format!("Get {label}"), get);
            }
            Some(Server::Stopped) if starting => busy_indicator(ui),
            Some(Server::Stopped) => start = kit::button(ui, None, "Start", Feel::Main).clicked(),
            _ => {}
        });
        if start {
            self.start_server(vendor, label);
        }
        if let Some(Server::Running(models)) = &state {
            let url = settings::provider(vendor).default_url.unwrap_or_default().to_string();
            self.model_rows(ui, vendor, &url, models);
        }
    }

    fn model_rows(&mut self, ui: &mut egui::Ui, vendor: &str, url: &str, models: &[LocalModel]) {
        let mut sorted: Vec<&LocalModel> = models.iter().collect();
        // Image models first: they are the ones that can act.
        sorted.sort_by_key(|m| (!sees(m), m.name.clone()));
        for m in sorted {
            let pick = Pick {
                vendor: vendor.into(),
                model: m.name.clone(),
                base_url: url.into(),
            };
            let on = self.models.pick.as_ref() == Some(&pick) || self.models.pick.is_none() && self.is_current(&pick);
            let mut detail = match (m.vision, settings::looks_visual(&m.name)) {
                (Some(true), _) => "Sees your screen".to_string(),
                (Some(false), _) => "Text only. It can't see your screen.".to_string(),
                (None, true) => "Should see your screen, going by its name".to_string(),
                (None, false) => "It may not see your screen".to_string(),
            };
            if let Some(b) = m.bytes {
                detail.push_str(&format!(" · {}", connect::size(b)));
            }
            if choice_row(ui, on, &m.name, &detail) {
                self.models.pick = Some(pick);
            }
        }
    }

    fn is_current(&self, p: &Pick) -> bool {
        let s = &self.settings;
        s.provider == p.vendor
            && s.provider_spec().split_once(':').map(|(_, m)| m) == Some(p.model.as_str())
            && (s.provider_spec().is_empty() || s.base_url().unwrap_or_default() == p.base_url || p.base_url.is_empty())
    }

    // --------------------------------------------------------------- API key

    fn api_tab(&mut self, ui: &mut egui::Ui) {
        ui.horizontal_wrapped(|ui| {
            for p in providers(Kind::Api) {
                if ui
                    .add(egui::Button::new(p.label).selected(self.models.api_vendor == p.vendor))
                    .clicked()
                {
                    self.models.api_vendor = p.vendor;
                    self.models.key_draft.clear();
                    self.models.other_model.clear();
                }
            }
        });
        let p = settings::provider(self.models.api_vendor);
        let var = p.key_env.unwrap_or_default();
        let saved = credentials::load(var);
        // A saved key with no model list yet: list its models (the same
        // request as the check, to the same company).
        if let Some(key) = &saved
            && !self.models.lock().keys.contains_key(p.vendor)
        {
            self.check_key(p, key.clone(), false);
        }
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            ui.add(
                kit::field(
                    &mut self.models.key_draft,
                    if saved.is_some() {
                        "A key is saved. Paste a new one to replace it"
                    } else {
                        "Paste your key"
                    },
                )
                .password(true)
                .desired_width(320.0),
            );
            let checking = matches!(self.models.lock().keys.get(p.vendor), Some(KeyState::Checking));
            if checking {
                busy_indicator(ui);
            } else if ui
                .add_enabled(
                    !self.models.key_draft.trim().is_empty(),
                    primary_button("Check and save"),
                )
                .clicked()
            {
                let key = self.models.key_draft.trim().to_string();
                self.check_key(p, key, true);
            }
            if saved.is_some() && ui.small_button("Remove key").clicked() {
                let _ = credentials::delete(var);
                self.models.lock().keys.remove(p.vendor);
                self.send(ToEngine::Configure(Box::new(self.settings.clone())));
            }
        });
        let site = KEY_PAGES
            .iter()
            .find(|(v, _)| *v == p.vendor)
            .map(|(_, s)| *s)
            .unwrap_or_default();
        ui.horizontal(|ui| {
            ui.label(RichText::new("Get a key at").color(MUTED).size(12.0));
            ui.hyperlink_to(RichText::new(site).size(12.0), format!("https://{site}"));
            ui.label(
                RichText::new("· Windows keeps it. It only goes to this company.")
                    .color(MUTED)
                    .size(12.0),
            );
        });
        let (verdict, models) = match self.models.lock().keys.get(p.vendor) {
            Some(KeyState::Done(v, m)) => (Some(v.clone()), m.clone()),
            _ => (None, Vec::new()),
        };
        if let Some(v) = &verdict {
            ui.label(
                RichText::new(v.words(p.label))
                    .color(if v.saves() { OK } else { DANGER })
                    .size(12.0),
            );
            if matches!(v, Verdict::Unreachable(_))
                && !self.models.key_draft.trim().is_empty()
                && ui.button("Save anyway").clicked()
            {
                match credentials::save(var, self.models.key_draft.trim()) {
                    Ok(()) => {
                        self.models.key_draft.clear();
                        self.models.note = Some("Saved without a check.".into());
                        self.send(ToEngine::Configure(Box::new(self.settings.clone())));
                    }
                    Err(e) => self.error = Some(e),
                }
            }
        }
        if saved.is_none() && verdict.is_none() {
            return;
        }
        ui.add_space(6.0);
        sub_head(ui, "Model");
        let current = self
            .models
            .pick
            .as_ref()
            .filter(|k| k.vendor == p.vendor)
            .map(|k| k.model.clone())
            .unwrap_or_else(|| {
                if self.settings.provider == p.vendor {
                    self.settings
                        .provider_spec()
                        .split_once(':')
                        .map(|(_, m)| m.to_string())
                        .unwrap_or_default()
                } else {
                    p.default_model.to_string()
                }
            });
        let mut chosen = current.clone();
        egui::ComboBox::from_id_salt(("api-model", p.vendor))
            .selected_text(model_label(&p, &chosen))
            .width(360.0)
            .height(320.0)
            .show_ui(ui, |ui| {
                ui.selectable_value(
                    &mut chosen,
                    p.default_model.to_string(),
                    model_label(&p, p.default_model),
                );
                for m in models.iter().filter(|m| m.as_str() != p.default_model) {
                    ui.selectable_value(&mut chosen, m.clone(), m.as_str());
                }
            });
        ui.horizontal(|ui| {
            ui.label(RichText::new("Or type a model name").color(MUTED).size(12.0));
            let r = ui.add(kit::field(&mut self.models.other_model, "").desired_width(220.0));
            if r.lost_focus() && !self.models.other_model.trim().is_empty() {
                chosen = self.models.other_model.trim().to_string();
            }
        });
        if chosen != current
            || self.models.pick.as_ref().is_none_or(|k| k.vendor != p.vendor) && self.settings.provider != p.vendor
        {
            self.models.pick = Some(Pick {
                vendor: p.vendor.into(),
                model: chosen,
                base_url: String::new(),
            });
        }
    }

    fn check_key(&mut self, p: Provider, key: String, save: bool) {
        self.models.lock().keys.insert(p.vendor.into(), KeyState::Checking);
        let var = p.key_env.unwrap_or_default();
        let vendor = p.vendor.to_string();
        let (to_engine, settings) = (self.to_engine.clone(), self.settings.clone());
        if save {
            self.models.key_draft.clear();
        }
        work(&self.models.found, &self.ctx, move |f| {
            let (verdict, models) = connect::check_key(&vendor, &key);
            if save && verdict.saves() {
                if let Err(e) = credentials::save(var, &key) {
                    set(f, |f| {
                        f.keys
                            .insert(vendor.clone(), KeyState::Done(Verdict::Unreachable(e), Vec::new()));
                    });
                    return;
                }
                // The brain reads keys when it starts: restart it with the new one.
                let _ = to_engine.send(ToEngine::Configure(Box::new(settings)));
            }
            set(f, |f| {
                f.keys.insert(vendor, KeyState::Done(verdict, models));
            });
        });
        if !save {
            // A saved key: no draft to keep for "Save anyway".
        }
    }

    // ------------------------------------------------------------- your plan

    fn plan_tab(&mut self, ui: &mut egui::Ui) {
        let (accounts, busy) = {
            let f = self.models.lock();
            (f.accounts.clone(), f.accounts_busy)
        };
        ui.horizontal(|ui| {
            ui.label(
                RichText::new("I only ask each program whether it is signed in.")
                    .color(MUTED)
                    .size(12.0),
            );
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if busy {
                    busy_indicator(ui);
                } else if ui.small_button("Check again").clicked() {
                    self.scan_accounts();
                }
            });
        });
        let accounts = match accounts {
            None => return,
            Some(Err(e)) => {
                ui.label(RichText::new(format!("Couldn't check: {e}")).color(DANGER).size(12.0));
                return;
            }
            Some(Ok(a)) => a,
        };
        for a in accounts {
            let (state_text, state_color) = match a.state.as_str() {
                "signed-in" => ("Found · signed in", OK),
                "api-key-only" => ("Found · signed in with an API key", WARN),
                "signed-out" => ("Found · not signed in", WARN),
                "missing" => ("Not found", MUTED),
                "timed-out" => ("No answer", WARN),
                _ => ("Found · sign-in unknown", WARN),
            };
            kit::sheet(ui, |ui| {
                ui.horizontal(|ui| {
                    let title = match a.id.as_str() {
                        "codex" => "ChatGPT · Codex CLI",
                        "claude" => "Claude Code",
                        _ => "Antigravity",
                    };
                    ui.label(kit::title(title, 14.5));
                    ui.label(RichText::new(state_text).color(state_color).size(12.0));
                });
                match (a.id.as_str(), a.state.as_str()) {
                    ("codex", "signed-in") => {
                        ui.label(
                            RichText::new("Uses your ChatGPT plan through the Codex CLI. No API key.")
                                .color(MUTED)
                                .size(12.0),
                        );
                        let pick = Pick {
                            vendor: "chatgpt".into(),
                            model: "default".into(),
                            base_url: String::new(),
                        };
                        if self.settings.provider == "chatgpt" && self.models.pick.is_none() {
                            ui.label(RichText::new("In use").color(OK).size(12.0));
                        } else if ui.add(primary_button("Use ChatGPT")).clicked() {
                            self.models.pick = Some(pick);
                        }
                    }
                    ("codex", "missing") => {
                        ui.label(
                            RichText::new("Install it, then sign in with ChatGPT, in a terminal:")
                                .color(MUTED)
                                .size(12.0),
                        );
                        ui.label(
                            RichText::new("npm install -g @openai/codex\ncodex login")
                                .monospace()
                                .size(12.0),
                        );
                    }
                    ("codex", "api-key-only") => {
                        ui.label(
                                RichText::new("Codex is signed in with an API key, not ChatGPT. Run codex logout, then codex login and choose ChatGPT.")
                                    .color(MUTED)
                                    .size(12.0),
                            );
                    }
                    ("codex", _) => {
                        ui.label(
                            RichText::new("Sign in with ChatGPT in a terminal, then Check again:")
                                .color(MUTED)
                                .size(12.0),
                        );
                        ui.label(RichText::new("codex login").monospace().size(12.0));
                    }
                    ("claude", _) => {
                        ui.label(
                                RichText::new("Anthropic lets only its own apps use a Claude plan. Use Claude with an Anthropic API key instead.")
                                    .color(MUTED)
                                    .size(12.0),
                            );
                        if ui.button("Add Anthropic key").clicked() {
                            self.models.tab = Kind::Api;
                            self.models.api_vendor = "anthropic";
                        }
                    }
                    _ => {
                        ui.label(
                            RichText::new("Apollo can't use Antigravity yet. A Gemini API key works today.")
                                .color(MUTED)
                                .size(12.0),
                        );
                        if ui.button("Add Gemini key").clicked() {
                            self.models.tab = Kind::Api;
                            self.models.api_vendor = "gemini";
                        }
                    }
                }
            });
        }
    }

    // ------------------------------------------------------- pick, use, test

    fn pick_footer(&mut self, ui: &mut egui::Ui) {
        let Some(pick) = self.models.pick.clone() else { return };
        if self.is_current(&pick) && self.settings.provider == pick.vendor {
            self.models.pick = None;
            return;
        }
        let mut next = self.settings.clone();
        next.provider = pick.vendor.clone();
        next.model = pick.model.clone();
        next.base_url = pick.base_url.clone();
        let spec = next.provider_spec();
        let label = settings::provider(&pick.vendor).label;
        let test = self.test_line(&spec);
        let line = test
            .as_ref()
            .map_or("Chosen, not in use yet.".to_string(), |(_, words)| words.clone());
        let color = match &test {
            Some((false, _)) => DANGER,
            Some((true, _)) => OK,
            None => ACCENT_LIGHT,
        };
        kit::rise(ui, egui::Id::new(("pick", &spec)), 0.0, |ui| {
            card(ui, ACCENT_LIGHT, |ui| {
                let (mut take, mut test, mut drop) = (false, false, false);
                kit::row(ui, i::CHIP, color, &format!("{label} · {}", pick.model), &line, |ui| {
                    take = kit::button(ui, Some(i::CHECK), "Use it", Feel::Main).clicked();
                    let busy = matches!(self.models.lock().test, Some(TestState::Running(_)));
                    if busy {
                        busy_indicator(ui);
                    } else {
                        test = kit::button(ui, None, "Test", Feel::Plain).clicked();
                    }
                    drop = kit::button(ui, Some(i::CROSS), "", Feel::Plain)
                        .on_hover_text("Cancel")
                        .clicked();
                });
                if take {
                    self.use_pick(pick.clone());
                } else if test {
                    self.test(next.clone());
                } else if drop {
                    self.models.pick = None;
                }
            });
        });
    }

    pub(super) fn use_pick(&mut self, pick: Pick) {
        let p = settings::provider(&pick.vendor);
        if p.kind == Kind::Local && pick.model.trim().is_empty() {
            self.error = Some("Pick a model first.".into());
            return;
        }
        if let Some(var) = p.key_env
            && credentials::load(var).is_none()
        {
            self.error = Some(format!("Save a {} key first.", p.label));
            return;
        }
        let mut s = self.settings.clone();
        s.provider = pick.vendor;
        s.model = if p.kind == Kind::Plan && pick.model == "default" {
            String::new()
        } else {
            pick.model
        };
        s.base_url = if p.kind == Kind::Local {
            pick.base_url
        } else {
            String::new()
        };
        self.models.pick = None;
        self.apply(s);
        self.log_line(&format!("model {}", self.settings.provider_spec()));
    }

    /// One tiny request to `s`'s model through the brain (`freefall ping`).
    fn test(&mut self, s: Settings) {
        let Some(python) = engine::brain_python() else {
            self.error = Some("Apollo's brain isn't installed.".into());
            return;
        };
        let spec = s.provider_spec();
        self.models.lock().test = Some(TestState::Running(spec.clone()));
        let env = engine::brain_env(&s);
        work(&self.models.found, &self.ctx, move |f| {
            let (ok, words) = connect::ping(&python, &spec, &env);
            set(f, |f| f.test = Some(TestState::Done { spec, ok, words }));
        });
    }

    // --------------------------------------------------------------- workers

    /// Something was installed: the lists are asked for again.
    pub(super) fn scan_again(&mut self) {
        if self.models.scanned {
            self.scan_local();
        }
    }

    fn scan_local(&mut self) {
        self.models.lock().scanning = true;
        work(&self.models.found, &self.ctx, |f| {
            let ollama = connect::ollama(connect::OLLAMA_URL);
            set(f, |f| f.ollama = Some(ollama));
            let lm = connect::lmstudio(connect::LMSTUDIO_URL);
            set(f, |f| {
                f.lmstudio = Some(lm);
                f.scanning = false;
            });
        });
    }

    fn scan_accounts(&mut self) {
        let Some(python) = engine::brain_python() else {
            self.models.lock().accounts = Some(Err("Apollo's brain isn't installed".into()));
            return;
        };
        self.models.lock().accounts_busy = true;
        work(&self.models.found, &self.ctx, move |f| {
            let r = connect::accounts(&python);
            set(f, |f| {
                f.accounts = Some(r);
                f.accounts_busy = false;
            });
        });
    }

    fn start_server(&mut self, vendor: &str, label: &str) {
        let vendor = vendor.to_string();
        self.models.lock().starting = Some(label.to_string());
        work(&self.models.found, &self.ctx, move |f| {
            let started = if vendor == "ollama" {
                connect::start_ollama()
            } else {
                connect::start_lmstudio()
            };
            if let Err(e) = started {
                set(f, |f| {
                    f.starting = None;
                    let s = Some(Server::Error(e));
                    if vendor == "ollama" {
                        f.ollama = s
                    } else {
                        f.lmstudio = s
                    }
                });
                return;
            }
            // Up to 40 s for the server to answer.
            for _ in 0..40 {
                std::thread::sleep(std::time::Duration::from_secs(1));
                let state = if vendor == "ollama" {
                    connect::ollama(connect::OLLAMA_URL)
                } else {
                    connect::lmstudio(connect::LMSTUDIO_URL)
                };
                let up = matches!(state, Server::Running(_));
                set(f, |f| {
                    if vendor == "ollama" {
                        f.ollama = Some(state)
                    } else {
                        f.lmstudio = Some(state)
                    }
                });
                if up {
                    break;
                }
            }
            set(f, |f| f.starting = None);
        });
    }

    fn pull(&mut self, model: &str) {
        let model = model.to_string();
        set(&self.models.found, |f| {
            f.pull = Some("Starting the download".into());
            f.pull_result = None;
        });
        let ctx = self.ctx.clone();
        work(&self.models.found, &self.ctx, move |f| {
            let r = connect::pull_ollama(connect::OLLAMA_URL, &model, |line| {
                set(f, |f| f.pull = Some(line));
                ctx.request_repaint();
            });
            let ollama = connect::ollama(connect::OLLAMA_URL);
            set(f, |f| {
                f.pull = None;
                f.pull_result = Some(r);
                f.ollama = Some(ollama);
            });
        });
    }
}

fn sees(m: &LocalModel) -> bool {
    m.vision.unwrap_or_else(|| settings::looks_visual(&m.name))
}

fn model_label(p: &Provider, model: &str) -> String {
    if model == p.default_model {
        format!("{model}  (recommended)")
    } else {
        model.to_string()
    }
}

fn sub_head(ui: &mut egui::Ui, text: &str) {
    ui.label(RichText::new(text).color(INK).strong());
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn image_models_sort_first_and_names_fill_in_when_servers_do_not_say() {
        let m = |name: &str, vision| LocalModel {
            name: name.into(),
            bytes: None,
            vision,
        };
        assert!(sees(&m("anything", Some(true))));
        assert!(!sees(&m("qwen3-vl:8b", Some(false))), "the server's word wins");
        assert!(sees(&m("qwen3-vl:8b", None)));
        assert!(!sees(&m("llama3.2:3b", None)));
    }

    #[test]
    fn the_recommended_model_is_marked() {
        let p = settings::provider("openai");
        assert_eq!(model_label(&p, "gpt-6-luna"), "gpt-6-luna  (recommended)");
        assert_eq!(model_label(&p, "o5-mini"), "o5-mini");
    }

    #[test]
    fn every_api_provider_says_where_to_get_a_key() {
        for p in providers(Kind::Api) {
            assert!(KEY_PAGES.iter().any(|(v, _)| *v == p.vendor), "{}", p.vendor);
        }
    }
}
