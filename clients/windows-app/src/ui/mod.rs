//! The app state and every window: the companion (root viewport), the
//! answer card, the quick-ask bar, the main window (window.rs: a sidebar of
//! pages, models.rs: the Models page, wizard.rs: first run) and the
//! confirmation window.

mod browser;
mod effects;
mod flight;
mod models;
#[cfg(test)]
mod pictures;
mod pointer;
pub(crate) use pointer::outline as pointer_outline;
mod identity;
mod kit;
mod marks;
mod message;
mod setup;
mod skills;
mod widgets;
mod window;
mod wizard;

use widgets::*;
use window::Page;

use std::str::FromStr;
use std::sync::Arc;
use std::sync::atomic::AtomicU32;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::time::{Duration, Instant};

use eframe::egui::{self, Align2, Color32, CornerRadius, FontId, Margin, Pos2, RichText, Stroke, Vec2, ViewportId};
use freefall_client_core::protocol::Mode;
use global_hotkey::hotkey::HotKey;
use global_hotkey::{GlobalHotKeyEvent, GlobalHotKeyManager, HotKeyState};

use crate::audio::{self, Level, Recording};
use crate::credentials;
use crate::engine::{self, BrainState, FromEngine, ToEngine};
use crate::settings::{Settings, key_label, mode_label};
use crate::tray::{Tray, TrayEvent, TrayMsg};
use crate::winutil;

// Light blue, as in the design the user picked: white surfaces, sky-blue
// accents, dark ink for text.
/// Deep sky blue: filled buttons and selection (white text sits on it).
const ACCENT: Color32 = Color32::from_rgb(31, 134, 199);
/// Freefall's sky blue: the pointer, rings, dots and links.
const ACCENT_LIGHT: Color32 = Color32::from_rgb(59, 167, 232);
/// Pale sky: tints behind blue labels and the listening rings.
const SKY: Color32 = Color32::from_rgb(230, 243, 252);
/// The panel and cards.
const CARD: Color32 = Color32::WHITE;
/// A sunken area inside a card (the "Now" task, segmented controls).
const SURFACE: Color32 = Color32::from_rgb(243, 248, 251);
const CARD_EDGE: Color32 = Color32::from_rgb(214, 230, 242);
/// Headings and body text.
const INK: Color32 = Color32::from_rgb(20, 33, 43);
const MUTED: Color32 = Color32::from_rgb(90, 107, 120);
const DANGER: Color32 = Color32::from_rgb(217, 83, 79);
const OK: Color32 = Color32::from_rgb(47, 168, 107);

/// The single-instance event (winutil::single_instance), set by main.
/// What was moved from Freefall's folders at this start (moved.rs), for the log.
pub static MOVED: std::sync::OnceLock<Vec<String>> = std::sync::OnceLock::new();
pub static LAUNCH_EVENT: std::sync::atomic::AtomicIsize = std::sync::atomic::AtomicIsize::new(0);

/// How long the answer card stays after a request ends.
const CARD_LINGER: Duration = Duration::from_secs(10);

/// Messages from the tray and hotkey handlers (other threads).
enum Msg {
    Tray(TrayEvent),
    /// Freefall was launched again (Start menu, search): show the window.
    Show,
    Hotkey(u32, HotKeyState),
}

#[derive(Clone, PartialEq)]
enum LineKind {
    Said,
    Ok,
    Failed,
    Note,
}

#[derive(Clone)]
struct TaskView {
    request: String,
    lines: Vec<(LineKind, String)>,
    outcome: Option<Result<String, String>>,
    /// What Freefall did, one line per action, for the "Now" card.
    steps: Vec<Step>,
    started: Instant,
}

/// One action of a task: what it did, how long it took, whether it failed.
#[derive(Clone)]
struct Step {
    text: String,
    /// The same while it happens ("Opening Blender").
    doing: String,
    began: Instant,
    took: Option<f32>,
    failed: bool,
}

/// A command line as a short step, while it happens and once it is done
/// ("Opening Blender", "Opened Blender"), or None for lines that are not
/// actions (say, done, wait).
fn step_text(line: &str) -> Option<(String, String)> {
    let line = line.trim();
    let (verb, rest) = line.split_once(' ').unwrap_or((line, ""));
    let quoted = |s: &str| s.trim().trim_matches('"').to_string();
    let (doing, done, what) = match verb.to_ascii_lowercase().as_str() {
        "open" => {
            let what = quoted(rest);
            let what = what
                .strip_prefix("https://")
                .or_else(|| what.strip_prefix("http://"))
                .map(|u| u.split('/').next().unwrap_or(u).trim_start_matches("www.").to_string())
                .unwrap_or(what);
            ("Opening", "Opened", what)
        }
        "press" if rest.trim_start().starts_with('#') => ("Pressing", "Pressed", "a button".into()),
        "press" | "hotkey" | "key" => ("Pressing", "Pressed", key_label(&rest.replace(' ', "+"))),
        "type" => {
            let text = rest.trim_start();
            let text = if text.starts_with('#') {
                text.split_once(' ').map_or("", |(_, t)| t)
            } else {
                text
            };
            ("Typing", "Typed", text.trim().to_string())
        }
        "click" | "left_click" => ("Clicking", "Clicked", String::new()),
        "double" | "double_click" => ("Double-clicking", "Double-clicked", String::new()),
        "right" | "right_click" | "rightclick" => ("Right-clicking", "Right-clicked", String::new()),
        "scroll" => ("Scrolling", "Scrolled", String::new()),
        "drag" => ("Dragging", "Dragged", String::new()),
        "focus" => ("Going to", "Focused", "a field".into()),
        "copy" => ("Copying", "Copied", "a picture".into()),
        _ => return None,
    };
    let text = |verb: &str| format!("{verb} {what}").trim().chars().take(80).collect();
    Some((text(doing), text(done)))
}

struct Pending<T> {
    text: String,
    /// Why it is asked, and the kind of thing it is (a confirmation's icon).
    why: String,
    kind: String,
    seconds: f64,
    since: Instant,
    reply: Sender<T>,
}

/// The quick-ask bar's state while it is open.
#[derive(Default)]
struct QuickAsk {
    text: String,
    /// Frames shown so far: focus is asked for on the first ones.
    frames: u32,
    /// It had the keyboard once; losing it then closes the bar.
    was_focused: bool,
    /// The window that was in front before the bar opened: it gets the
    /// front back, so the request starts on the app the user was in.
    previous: isize,
}

/// The action target is independent of the top-center dock.
struct Companion {
    target: Option<Pos2>,
    origin: Option<Pos2>,
    /// The cursor, in or out of the cloud.
    flight: flight::Flight,
    /// What it does out there: the thread to the cloud, puffs, gestures.
    stage: effects::Stage,
    /// When it was last given something to do.
    acted_at: f64,
    /// `--flight` (a developer check): fly round the screen, over and over.
    tour: bool,
    tour_beat: usize,
    /// How smooth a preview is: frames, the slowest one and when it was, the
    /// last one, and when they were last printed.
    frames: Option<(u32, f64, f64, f64, f64)>,
}
pub const COMPANION_SIZE: [f32; 2] = [424.0, 248.0];
/// The cursor's window while the cursor is in the cloud. Out of it, the window
/// covers the screen (see `cursor_window`).
const FOLDED: Vec2 = Vec2::new(64.0, 64.0);
/// The cursor waits where it last acted while a task goes on, this long.
const WAIT_THERE: f64 = 20.0;
/// The question before a risky step.
const CONFIRM_SIZE: [f32; 2] = [440.0, 172.0];
pub const PARKED: [f32; 2] = [-32000.0, -32000.0];

pub struct App {
    settings: Settings,
    /// The Models page: what was found, checks running, the choice being made.
    models: models::ModelsState,
    /// The first-run wizard, while it is open.
    wizard: Option<wizard::Wizard>,
    /// What to install, and what is being fetched.
    setup: setup::Setup,
    /// The Update button's state, shared with its worker.
    update: Arc<std::sync::Mutex<crate::update::State>>,
    /// How the last update went, told once: (fine, words).
    updated: Option<(bool, String)>,
    browser: browser::Browser,
    identity: identity::Editor,
    skills: skills::SkillsState,
    /// A clone of egui's context for worker threads to wake the UI.
    ctx: egui::Context,
    to_engine: Sender<ToEngine>,
    from_engine: Receiver<FromEngine>,
    msgs: Receiver<Msg>,
    tray: Option<Tray>,
    hotkeys: Option<GlobalHotKeyManager>,
    talk_key: Option<HotKey>,
    ask_key: Option<HotKey>,
    /// The quick-ask bar, while it is open.
    quick: Option<QuickAsk>,
    recording: Option<Recording>,
    level: Level,
    brain: BrainState,
    brain_notes: Vec<String>,
    status: String,
    running: bool,
    current: Option<TaskView>,
    history: Vec<TaskView>,
    ended_at: Option<Instant>,
    companion: Companion,
    panel_open: bool,
    /// "Close yourself": the cursor and its cloud are gone until Freefall is
    /// used again. The main window stays, to bring it back.
    dismissed: bool,
    /// The user is teaching something: it watches, and says so.
    pub(crate) teaching: bool,
    panel_focus: bool,
    page: Page,
    /// The page on screen, since when, and whether it came from the right.
    page_shown: (Page, f64, i32),
    ask_text: String,
    consent: Option<Pending<bool>>,
    confirm: Option<Pending<bool>>,
    confirm_anchor: Option<Pos2>,
    drive_ask: bool,
    error: Option<String>,
    last_exclude: Option<Instant>,
    windows_seen: usize,
    /// `--ask TEXT`: a request sent once the brain is ready.
    pending_ask: Option<String>,
    /// `--talk-wav FILE` (testing): a recording sent as push to talk once the
    /// brain is ready, through the same path as the microphone.
    pending_wav: Option<String>,
    started: Instant,
    log: Option<std::fs::File>,
    /// Listening, but told to sleep: only its wake words are acted on.
    asleep: bool,
    /// He writes down what is said ("write what I say").
    writes: bool,
    /// Speech model download: its last progress line while it runs.
    download: Option<String>,
    /// The last error written to the log and shown (opening the panel).
    error_shown: Option<String>,
    /// Continuous listening is on (the mic streams to the brain).
    listening: bool,
    /// Speech is being heard right now (the brain's VAD).
    mic_feedback: String,
    speaking: bool,
    /// What was heard while listening, newest last: (text, action).
    heard: Vec<(String, String)>,
    /// When speech last turned out not to be meant for Freefall.
    ignored_at: Option<Instant>,
    /// Something about the app itself, asked for in the running request.
    itself: Option<String>,
    /// What he says, over the screen (message.rs), and what the user told him
    /// to leave there.
    message: Option<message::Message>,
    pinned: Option<String>,
    /// The last thing worth reading again, for "bring the message back".
    last_said: String,
    /// This request was about the box itself: its outcome is not a message.
    quiet: bool,
    look_before: Option<crate::look::Look>,
    /// Numbers over the screen, or a grid.
    marks: Option<marks::Marks>,
    /// Changes of its look to try in a preview.
    rehearsal: std::collections::VecDeque<String>,
    shots: usize,
    /// The companion's state and since when (for one-shot motions).
    pointer: (pointer::State, Instant),
    /// The state before it (its colour fades over).
    pointer_before: pointer::State,
    reply_at: Instant,
    /// `--pointer-gallery`: show every companion state (a developer check).
    gallery: bool,
}

/// The brain's summary of an action as a question: `press return (the focused
/// element is field "Search", where Return may send)` is `Press Enter in “Search”?`.
fn question(summary: &str) -> String {
    let (action, about) = match summary.split_once(" (") {
        Some((action, rest)) => (action, rest.strip_suffix(')').unwrap_or(rest)),
        None => (summary, ""),
    };
    let name = about.split('"').nth(1).filter(|n| !n.trim().is_empty());
    let verb = action.split_whitespace().next().unwrap_or("");
    match (action, name) {
        ("press return", Some(name)) => format!("Press Enter in “{}”? It may send it.", short(name, 40)),
        ("press return", None) => "Press Enter here? It may send something.".into(),
        _ => match (verb, name) {
            ("click" | "double_click", Some(name)) => format!("Click “{}”?", short(name, 50)),
            _ => {
                let mut said = summary.to_string();
                if let Some(first) = said.get(..1) {
                    let first = first.to_uppercase();
                    said.replace_range(..1, &first);
                }
                format!("{}?", said.trim_end_matches(['.', '?']))
            }
        },
    }
}

/// The middle of the cloud, in screen points: flights start and end there.
fn cloud_center(ppp: f32) -> Pos2 {
    let [x, y, w, _] = winutil::work_area();
    Pos2::new((x + w * 0.5) / ppp - 6.0, y / ppp + 24.0)
}

impl App {
    pub fn new(cc: &eframe::CreationContext<'_>) -> Self {
        style(&cc.egui_ctx);
        let ctx = cc.egui_ctx.clone();
        let wake: engine::Waker = Arc::new(move || ctx.request_repaint());

        let (to_engine, engine_rx) = channel();
        let (engine_tx, from_engine) = channel();
        let preview = std::env::args().any(|arg| arg == "--preview-companion");
        if !preview {
            engine::spawn(engine_rx, engine_tx, wake.clone());
        }

        let (msg_tx, msgs) = channel();
        let mut error = None;
        let settings = Settings::load();
        let tray = match Tray::build(settings.mode()) {
            Ok(t) => Some(t),
            Err(e) => {
                error = Some(e);
                None
            }
        };
        {
            let (tx, wake) = (msg_tx.clone(), wake.clone());
            Tray::listen(move |e| {
                let _ = tx.send(Msg::Tray(e));
                wake();
            });
        }
        let hotkeys = GlobalHotKeyManager::new()
            .map_err(|e| error = Some(format!("talk key: {e}")))
            .ok();
        {
            let (tx, wake) = (msg_tx.clone(), wake.clone());
            GlobalHotKeyEvent::set_event_handler(Some(move |e: GlobalHotKeyEvent| {
                let _ = tx.send(Msg::Hotkey(e.id, e.state));
                wake();
            }));
        }
        {
            let (tx, wake) = (msg_tx.clone(), wake.clone());
            winutil::on_launch_again(LAUNCH_EVENT.load(std::sync::atomic::Ordering::Relaxed), move || {
                let _ = tx.send(Msg::Show);
                wake();
            });
        }
        let _ = to_engine.send(ToEngine::Configure(Box::new(settings.clone())));
        let mut app = App::with(cc.egui_ctx.clone(), settings, to_engine, from_engine, msgs, preview);
        app.tray = tray;
        app.hotkeys = hotkeys;
        app.error = error;
        if !preview {
            app.log = open_log();
            app.pending_ask = arg("--ask");
            app.updated = arg("--updated").map(|code| crate::update::outcome(&code, release()));
            if let Some((_, words)) = app.updated.clone() {
                app.log_line(&format!("update: {words}"));
            }
            app.pending_wav = arg("--talk-wav");
        }
        app.start(preview)
    }

    /// The app at rest: no window, no tray, no keys.
    fn with(
        ctx: egui::Context,
        settings: Settings,
        to_engine: Sender<ToEngine>,
        from_engine: Receiver<FromEngine>,
        msgs: Receiver<Msg>,
        preview: bool,
    ) -> Self {
        App {
            models: models::ModelsState::new(&settings),
            browser: browser::Browser::default(),
            identity: Default::default(),
            skills: skills::SkillsState::default(),
            wizard: (!settings.onboarded).then(wizard::Wizard::default),
            setup: Default::default(),
            update: Default::default(),
            updated: None,
            ctx,
            settings,
            to_engine,
            from_engine,
            msgs,
            tray: None,
            hotkeys: None,
            talk_key: None,
            ask_key: None,
            quick: None,
            recording: None,
            level: Arc::new(AtomicU32::new(0)),
            brain: BrainState::Starting,
            brain_notes: Vec::new(),
            status: String::new(),
            running: false,
            current: None,
            history: Vec::new(),
            ended_at: None,
            companion: Companion {
                target: None,
                origin: None,
                flight: Default::default(),
                stage: Default::default(),
                acted_at: 0.0,
                tour: preview && std::env::args().any(|a| a == "--flight"),
                tour_beat: usize::MAX,
                frames: preview.then_some((0, 0.0, 0.0, 0.0, 0.0)),
            },
            panel_open: false,
            dismissed: false,
            teaching: false,
            panel_focus: false,
            listening: false,
            asleep: false,
            writes: false,
            mic_feedback: String::new(),
            speaking: false,
            heard: Vec::new(),
            ignored_at: None,
            itself: None,
            message: None,
            pinned: None,
            last_said: String::new(),
            quiet: false,
            look_before: None,
            marks: arg("--marks").and_then(|m| marks::Marks::read(&m)),
            rehearsal: Default::default(),
            shots: 0,
            pointer: (pointer::State::Idle, Instant::now()),
            pointer_before: pointer::State::Idle,
            reply_at: Instant::now(),
            gallery: std::env::args().any(|a| a == "--pointer-gallery"),
            page: Page::Home,
            page_shown: (Page::Home, 0.0, 0),
            ask_text: String::new(),
            consent: None,
            confirm: None,
            confirm_anchor: None,
            drive_ask: false,
            error: None,
            last_exclude: None,
            windows_seen: 0,
            pending_ask: None,
            pending_wav: None,
            started: Instant::now(),
            log: None,
            download: None,
            error_shown: None,
        }
    }

    fn start(self, preview: bool) -> Self {
        let mut app = self;
        if preview {
            // Exercise the real pointer and confirmation with no engine, hotkeys or audio.
            if std::env::args().any(|s| s == "--reply") {
                app.wizard = None;
                app.begin("Tell me a joke".into());
                // `--say <file>`: this text; `--box "size +|place left"`: then
                // these changes of its look, one every two seconds.
                let text = arg("--say").and_then(|f| std::fs::read_to_string(f).ok());
                app.note(
                    LineKind::Said,
                    text.unwrap_or_else(|| {
                        "Why did the scarecrow win an award?\nHe was outstanding in his field.".into()
                    }),
                );
                app.rehearsal = arg("--box")
                    .map(|b| b.split('|').map(str::to_string).collect())
                    .unwrap_or_default();
                app.status = "Working".into();
                app.running = false;
                app.ended_at = Some(Instant::now());
                return app;
            }
            if app.companion.tour {
                app.wizard = None;
                app.begin("Close Blender".into());
                app.status = "Working: Closing Blender".into();
                return app;
            }
            app.listening = true;
            app.companion.target = winutil::cursor_pos().map(|[x, y]| Pos2::new(x, y));
            app.wizard = None;
            app.confirm = Some(Pending {
                text: "Preview only".into(),
                why: "Nothing is done here.".into(),
                kind: "click".into(),
                seconds: 20.0,
                since: Instant::now(),
                reply: channel().0,
            });
            return app;
        }
        app.register_hotkeys();
        // Opened by the user: its window shows at once (the tray icon alone
        // looked like nothing happened). `--background` starts it in the
        // tray only, for a start at sign-in.
        if app.wizard.is_some() || arg("--open").is_none() && !std::env::args().any(|a| a == "--background") {
            app.open_panel(Page::Home);
        } else if let Some(open) = arg("--open")
            && let Some(page) = Page::from_arg(&open)
        {
            app.open_panel(page);
            if let Some((_, tab)) = open.split_once(':') {
                app.models.open_tab(tab);
            }
        }
        app
    }

    /// Register the talk key and the quick-ask key (again after a change).
    fn register_hotkeys(&mut self) {
        let talk = self.settings.talk_key.clone();
        let ask = self.settings.ask_key.clone();
        let old = (self.talk_key.take(), self.ask_key.take());
        if let Some(manager) = &self.hotkeys {
            for key in [old.0, old.1].into_iter().flatten() {
                let _ = manager.unregister(key);
            }
        }
        self.talk_key = self.register_key("talk key", &talk);
        if ask == talk {
            self.error = Some(format!(
                "{} is both the talk key and the quick-ask key. Pick another under Settings.",
                key_label(&ask)
            ));
        } else {
            self.ask_key = self.register_key("quick-ask key", &ask);
        }
    }

    fn register_key(&mut self, what: &str, accelerator: &str) -> Option<HotKey> {
        let manager = self.hotkeys.as_ref()?;
        let result = HotKey::from_str(accelerator)
            .map_err(|e| e.to_string())
            .and_then(|key| manager.register(key).map(|()| key).map_err(|e| e.to_string()));
        match result {
            Ok(key) => {
                self.log_line(&format!("{what} {accelerator} registered"));
                Some(key)
            }
            Err(e) => {
                self.error = Some(format!(
                    "The {what} {} is taken by another app ({e}). Pick another under Settings.",
                    key_label(accelerator)
                ));
                None
            }
        }
    }

    fn open_panel(&mut self, page: Page) {
        self.panel_open = true;
        self.panel_focus = true;
        self.page = page;
    }

    fn send(&self, m: ToEngine) {
        let _ = self.to_engine.send(m);
    }

    fn apply(&mut self, s: Settings) {
        let keys_changed = s.talk_key != self.settings.talk_key || s.ask_key != self.settings.ask_key;
        self.settings = s;
        if let Err(e) = self.settings.save() {
            self.error = Some(e);
        }
        if let Some(t) = &self.tray {
            t.set_mode(self.settings.mode());
        }
        if keys_changed {
            self.register_hotkeys();
        }
        self.send(ToEngine::Configure(Box::new(self.settings.clone())));
    }

    fn set_mode(&mut self, mode: Mode) {
        if mode == Mode::Drive && !self.settings.drive_consent {
            self.drive_ask = true;
            self.open_panel(Page::Safety);
            if let Some(t) = &self.tray {
                t.set_mode(self.settings.mode());
            }
            return;
        }
        let mut s = self.settings.clone();
        s.mode = mode.as_str().to_string();
        self.apply(s);
    }

    fn start_request(&mut self, text: String) {
        let text = text.trim().to_string();
        if text.is_empty() || self.running {
            return;
        }
        self.begin(text.clone());
        self.send(ToEngine::Ask(text));
    }

    fn begin(&mut self, request: String) {
        self.identity.report = None;
        self.dismissed = false;
        if let Some(old) = self.current.take() {
            self.history.insert(0, old);
        }
        self.current = Some(TaskView {
            request,
            lines: Vec::new(),
            outcome: None,
            steps: Vec::new(),
            started: Instant::now(),
        });
        self.running = true;
        self.quiet = false;
        if let Some(m) = &mut self.message {
            m.old = Some(Instant::now());
        }
        self.ended_at = None;
        self.status = "Starting".into();
        self.companion.target = None;
    }

    fn note(&mut self, kind: LineKind, text: String) {
        if kind == LineKind::Said {
            self.reply_at = Instant::now();
            self.tell(text.clone(), false);
            // While he writes, each text is the last one and some words more.
            if let Some((LineKind::Said, before)) = self.current.as_mut().and_then(|t| t.lines.last_mut())
                && text.starts_with(before.as_str())
            {
                *before = text;
                return;
            }
        }
        if let Some(t) = &mut self.current {
            t.lines.push((kind, text));
        }
    }

    // ---------------------------------------------------------------- events

    fn cancel_request(&mut self) {
        for pending in [self.confirm.take(), self.consent.take()].into_iter().flatten() {
            let _ = pending.reply.send(false);
        }
        self.recording = None;
        self.send(ToEngine::Stop);
    }

    fn pump(&mut self, _ctx: &egui::Context) {
        while let Ok(m) = self.msgs.try_recv() {
            match m {
                Msg::Show => self.open_panel(if self.wizard.is_some() { Page::Home } else { self.page }),
                Msg::Tray(e) => {
                    let Some(msg) = self.tray.as_ref().and_then(|t| t.translate(e)) else {
                        continue;
                    };
                    match msg {
                        TrayMsg::Open => self.open_panel(Page::Home),
                        TrayMsg::Ask => self.open_panel(Page::Home),
                        TrayMsg::Settings => self.open_panel(Page::Models),
                        TrayMsg::Stop => self.cancel_request(),
                        TrayMsg::Mode(m) => self.set_mode(m),
                        TrayMsg::Quit => self.quit(),
                    }
                }
                Msg::Hotkey(id, HotKeyState::Pressed) if self.talk_key.is_some_and(|k| k.id() == id) => {
                    self.log_line("talk key down");
                    self.talk_start();
                }
                Msg::Hotkey(id, HotKeyState::Pressed) if self.ask_key.is_some_and(|k| k.id() == id) => {
                    self.log_line("quick-ask key");
                    // The key again closes the bar.
                    self.quick = match self.quick.take() {
                        Some(q) => {
                            winutil::set_foreground(q.previous);
                            None
                        }
                        None => Some(QuickAsk {
                            previous: winutil::foreground(),
                            ..QuickAsk::default()
                        }),
                    };
                }
                // The release is read from the key itself in `update`, so a
                // missed release event never leaves the microphone on.
                Msg::Hotkey(..) => {}
            }
        }
        while let Ok(e) = self.from_engine.try_recv() {
            self.write_log(&e);
            self.on_engine(e);
        }
        if matches!(self.brain, BrainState::Ready { .. })
            && !self.running
            && let Some(text) = self.pending_ask.take()
        {
            self.start_request(text);
        }
        if matches!(self.brain, BrainState::Ready { .. })
            && !self.running
            && let Some(path) = self.pending_wav.take()
        {
            match crate::audio::wav_pcm24k(&path) {
                Ok(pcm) => {
                    self.log_line(&format!("talk wav {path}: {:.1} s", pcm.len() as f64 / 48_000.0));
                    self.begin("(spoken)".into());
                    self.send(ToEngine::TalkStart);
                    for chunk in pcm.chunks(4_800) {
                        self.send(ToEngine::TalkAudio(chunk.to_vec()));
                    }
                    self.send(ToEngine::TalkEnd);
                }
                Err(e) => self.error = Some(e),
            }
        }
    }

    /// Continuous listening on: the brain hears every utterance and starts
    /// a task only for speech meant for Freefall (server/listening.py).
    pub(super) fn listen_start(&mut self) {
        if self.listening || self.running {
            return;
        }
        if self.settings.stt.is_empty() {
            self.error = Some("Pick who listens to you first.".into());
            self.open_panel(Page::Voice);
            return;
        }
        let tx = self.to_engine.clone();
        self.send(ToEngine::ListenStart);
        match audio::record(move |pcm| drop(tx.send(ToEngine::TalkAudio(pcm))), self.level.clone()) {
            Ok(r) => {
                self.recording = Some(r);
                self.listening = true;
                self.dismissed = false;
                self.asleep = false;
                self.mic_feedback = "Calibrating · pause for one second".into();
                self.speaking = false;
                self.status = "Listening".into();
            }
            Err(e) => {
                self.send(ToEngine::ListenStop);
                self.error = Some(e);
            }
        }
    }

    pub(super) fn listen_stop(&mut self) {
        if self.listening {
            self.send(ToEngine::ListenStop);
        }
        self.listening = false;
        self.teaching = false;
        self.speaking = false;
        self.recording = None;
    }

    fn talk_start(&mut self) {
        if self.listening && self.asleep {
            return self.start_request("Wake up".into());
        }
        if self.recording.is_some() || self.running || self.listening {
            return;
        }
        if self.settings.stt.is_empty() {
            self.error = Some("Pick who listens to you first.".into());
            self.open_panel(Page::Voice);
            return;
        }
        let tx = self.to_engine.clone();
        // TalkStart goes first, so the engine opens the session before the
        // audio it then forwards.
        self.send(ToEngine::TalkStart);
        match audio::record(move |pcm| drop(tx.send(ToEngine::TalkAudio(pcm))), self.level.clone()) {
            Ok(r) => {
                self.recording = Some(r);
                self.begin("(spoken)".into());
                self.status = "Listening".into();
            }
            Err(e) => {
                self.send(ToEngine::TalkEnd);
                self.error = Some(e);
            }
        }
    }

    fn talk_end(&mut self) {
        if self.recording.take().is_some() {
            self.send(ToEngine::TalkEnd);
        }
    }

    /// One line per engine event in this run's own file (`open_log`): statuses, replies, results and errors. Keys never pass through
    /// the engine's events, so none is written.
    fn log_line(&mut self, line: &str) {
        use std::io::Write;
        if let Some(f) = &mut self.log {
            let _ = writeln!(f, "{:>8.1} {line}", self.started.elapsed().as_secs_f64());
        }
    }

    fn write_log(&mut self, e: &FromEngine) {
        use std::io::Write;
        let Some(f) = &mut self.log else { return };
        let line = match e {
            FromEngine::Brain(b) => format!("brain {b:?}"),
            FromEngine::Status(s) => format!("status {s}"),
            FromEngine::Said(s) => format!("said {s}"),
            FromEngine::Point { x, y, acting } => format!("point {x:.0},{y:.0} acting={acting}"),
            FromEngine::Result { ok, text } => format!("result ok={ok} {text}"),
            FromEngine::Consent { question, .. } => format!("consent asked: {question}"),
            FromEngine::Confirm { summary, .. } => format!("confirm asked: {summary}"),
            FromEngine::Confirmed => "confirm answered in words".to_string(),
            FromEngine::Ended(r) => format!("ended {r:?}"),
            FromEngine::Download(_) => return,
            FromEngine::Downloaded(r) => format!("download {r:?}"),
            FromEngine::Listen {
                on, speaking, error, ..
            } => format!("listen on={on} speaking={speaking} {error:?}"),
            FromEngine::Context(_) => return,
            FromEngine::Heard { text, action } => format!("heard {action}: {text}"),
            FromEngine::TaskEnded(r) => format!("task ended {r:?}"),
            FromEngine::Commands(lines) => format!("commands {lines:?}"),
            FromEngine::Itself(what) => format!("itself {what}"),
            FromEngine::Log(l) if l.is_empty() => return,
            FromEngine::Log(l) => format!("log {l}"),
        };
        let _ = writeln!(f, "{:>8.1} {line}", self.started.elapsed().as_secs_f64());
    }

    fn on_engine(&mut self, e: FromEngine) {
        match e {
            FromEngine::Brain(state) => {
                if let BrainState::Ready { notes, .. } = &state {
                    self.brain_notes = notes.clone();
                }
                self.brain = state;
            }
            FromEngine::Status(s) => {
                if let Some(t) = &mut self.current
                    && t.request == "(spoken)"
                    && let Some(heard) = s.strip_prefix("Heard: ")
                {
                    t.request = heard.to_string();
                }
                if let Some(act) = s.strip_prefix("Working: ").and_then(effects::Act::of_label) {
                    self.cue(act);
                }
                self.status = s;
            }
            FromEngine::Said(s) => self.note(LineKind::Said, s),
            FromEngine::Point { x, y, .. } => {
                self.fly_to(Pos2::new(x as f32, y as f32));
            }
            FromEngine::Result { ok, text } => {
                // The oldest action still running is the one this result is for.
                if let Some(t) = &mut self.current
                    && let Some(step) = t.steps.iter_mut().find(|s| s.took.is_none())
                {
                    step.took = Some(step.began.elapsed().as_secs_f32());
                    step.failed = !ok;
                }
                if ok {
                    let now = self.started.elapsed().as_secs_f64();
                    self.companion.stage.result(now);
                }
                if !ok {
                    self.note(LineKind::Failed, text);
                } else if !text.is_empty() && text.contains("planned") {
                    self.note(LineKind::Ok, summarize_observed(&text));
                }
            }
            FromEngine::Commands(lines) => {
                // Keys, text and apps have no place of their own: the cursor
                // goes to the window they are for.
                let verb = |l: &String| l.split_whitespace().next().unwrap_or("").to_ascii_lowercase();
                if !lines.is_empty()
                    && lines
                        .iter()
                        .all(|l| matches!(verb(l).as_str(), "open" | "press" | "type") && !l.contains('#'))
                {
                    let [x, y, w, h] = winutil::work_area();
                    let [x, y] = winutil::foreground_middle().unwrap_or([x + w / 2.0, y + h / 2.0]);
                    self.fly_to(Pos2::new(x, y));
                }
                for act in lines.iter().filter_map(|l| effects::Act::of(l)) {
                    self.cue(act);
                }
                if let Some(t) = &mut self.current {
                    for (doing, text) in lines.iter().filter_map(|l| step_text(l)) {
                        t.steps.push(Step {
                            text,
                            doing,
                            began: Instant::now(),
                            took: None,
                            failed: false,
                        });
                    }
                }
            }
            FromEngine::Listen {
                on,
                speaking,
                error,
                feedback,
            } => {
                if let Some(message) = feedback {
                    self.mic_feedback = message;
                }
                if on {
                    self.speaking = speaking;
                    if let Some(message) = error {
                        self.record_heard(message, "missed".into());
                    }
                } else {
                    self.listening = false;
                    self.speaking = false;
                    self.recording = None;
                    if let Some(e) = error {
                        self.error = Some(format!("Listening stopped: {e}"));
                    }
                }
            }
            FromEngine::Context(r) => self.identity.report = Some(r),
            FromEngine::Heard { text, action } => {
                match action.as_str() {
                    "ignored" => self.ignored_at = Some(Instant::now()),
                    "task" => {
                        self.begin(text.clone());
                        self.status = "Thinking".into();
                    }
                    _ => {}
                }
                self.record_heard(text, action);
            }
            FromEngine::TaskEnded(r) => {
                self.finish(r);
                self.do_itself();
            }
            FromEngine::Itself(what) if what.starts_with("marks:") => {
                self.marks = marks::Marks::read(&what["marks:".len()..]);
            }
            FromEngine::Itself(what) if what.starts_with("writes:") => self.writes = what == "writes:on",
            FromEngine::Itself(what) if what.starts_with("box:") => self.restyle(&what["box:".len()..]),
            FromEngine::Itself(what) => {
                let said = match what.as_str() {
                    "listen_on" if self.listening => "Listen is already on.",
                    "listen_on" => "Turning Listen on.",
                    "listen_off" if self.listening => "Turning Listen off.",
                    "listen_off" => "Listen is already off.",
                    "quit_app" => "Closing. See you!",
                    "close_companion" => "Okay. Press the cloud here when you need me again.",
                    "teach_on" | "teach_off" => {
                        self.teaching = what == "teach_on";
                        return;
                    }
                    "sleep" if self.listening => "Good night. Say “Apollo” or “wake up” when you need me.",
                    "sleep" => "I only hear you while you hold the talk key. Hold it when you need me.",
                    "wake" if self.listening && self.asleep => "I'm awake.",
                    "wake" => "I'm here.",
                    _ => return,
                };
                self.note(LineKind::Said, said.into());
                if matches!(what.as_str(), "sleep" | "wake") {
                    self.asleep = self.listening && what == "sleep";
                    self.speaking = false;
                    return;
                }
                self.itself = Some(what);
            }
            FromEngine::Consent { question, reply } => {
                self.consent = Some(Pending {
                    text: question,
                    why: String::new(),
                    kind: String::new(),
                    seconds: 0.0,
                    since: Instant::now(),
                    reply,
                });
            }
            FromEngine::Confirm {
                summary,
                why,
                kind,
                seconds,
                reply,
            } => {
                self.confirm_anchor = None;
                if self.companion.target.is_none() {
                    self.companion.target = winutil::cursor_pos().map(|[x, y]| Pos2::new(x, y));
                }
                self.confirm = Some(Pending {
                    // A brain that explains itself already asks in words.
                    text: if why.is_some() { summary } else { question(&summary) },
                    why: why.unwrap_or_default(),
                    kind: kind.unwrap_or_default(),
                    seconds,
                    since: Instant::now(),
                    reply,
                });
            }
            FromEngine::Confirmed => self.confirm = None,
            FromEngine::Ended(r) => {
                self.recording = None;
                if self.listening {
                    // The listening session ended (turned off, Esc twice, or it failed).
                    self.listening = false;
                    self.speaking = false;
                    if let Err(e) = &r {
                        self.error = Some(format!("Listening stopped: {e}"));
                    }
                    if self.running {
                        self.finish(Err("stopped".into()));
                    }
                    self.consent = None;
                    self.confirm = None;
                    return;
                }
                self.finish(r);
                self.consent = None;
                self.confirm = None;
                self.do_itself();
            }
            FromEngine::Download(line) => self.download = Some(line),
            FromEngine::Downloaded(r) => {
                self.download = None;
                match r {
                    // The brain loads the model when it starts.
                    Ok(()) => self.send(ToEngine::Configure(Box::new(self.settings.clone()))),
                    Err(e) => self.error = Some(format!("Speech model download failed: {e}")),
                }
            }
            FromEngine::Log(line) => {
                if line.is_empty() {
                    return;
                }
                if line.starts_with("hosted services") || line.starts_with("Background") {
                    self.note(LineKind::Note, line);
                }
            }
        }
    }

    /// What the user asked of the app itself, once that request has ended.
    fn do_itself(&mut self) {
        match self.itself.take().as_deref() {
            Some("listen_on") => self.listen_start(),
            Some("listen_off") => self.listen_stop(),
            Some("quit_app") => self.quit(),
            Some("close_companion") => {
                self.listen_stop();
                self.dismissed = true;
                self.companion.target = None;
                self.open_panel(Page::Home);
            }
            _ => {}
        }
    }

    /// The whole app: the window, the pointer, the tray icon and the brain.
    fn quit(&mut self) -> ! {
        self.log_line("quit");
        self.tray = None; // or Windows leaves its icon until the mouse passes over it
        std::process::exit(0)
    }

    /// A task ended: its outcome, and the last running step's time.
    fn finish(&mut self, r: Result<String, String>) {
        self.skills.invalidate();
        self.running = false;
        self.ended_at = Some(Instant::now());
        if r.is_err()
            || self
                .current
                .as_ref()
                .is_none_or(|t| !t.lines.iter().any(|(kind, _)| *kind == LineKind::Said))
        {
            self.reply_at = Instant::now();
        }
        self.status = match &r {
            Ok(t) if t.starts_with("stopped") => "Stopped".into(),
            Ok(_) => "Done".into(),
            Err(_) => "Did not finish".into(),
        };
        if let Some(t) = &mut self.current {
            for s in t.steps.iter_mut().filter(|s| s.took.is_none()) {
                s.took = Some(s.began.elapsed().as_secs_f32());
            }
            t.outcome = Some(r.clone());
        }
        let said = self
            .current
            .as_ref()
            .is_some_and(|t| t.lines.iter().any(|(kind, _)| *kind == LineKind::Said));
        match r {
            Err(e) => self.tell(e, true),
            Ok(note) if !said && !self.quiet => self.tell(note, false),
            Ok(note) => {
                // Only for a look that was changed with nothing to see it on.
                if let Some(m) = &mut self.message
                    && m.text == message::SAMPLE
                    && !note.trim().is_empty()
                {
                    m.text = note;
                }
            }
        }
        if let Some(m) = &mut self.message {
            m.ended.get_or_insert_with(Instant::now);
        }
        self.confirm = None;
    }

    fn record_heard(&mut self, text: String, action: String) {
        self.heard.push((text, action));
        if self.heard.len() > 20 {
            self.heard.remove(0);
        }
    }

    /// What the companion shows now, and its label.
    fn pointer_state(&self) -> (pointer::State, String) {
        use pointer::State;
        if let Some(p) = &self.confirm {
            let left = (p.seconds.max(1.0) - p.since.elapsed().as_secs_f64()).max(0.0);
            let fraction = (left / p.seconds.max(1.0)) as f32;
            return (
                State::Needs(fraction),
                format!("{} · {} s", short(&p.text, 36), left.ceil() as u32),
            );
        }
        if self.recording.is_some() && !self.listening {
            return (State::Hearing(audio::level(&self.level)), "Listening".into());
        }
        if self.running {
            let s = self.status.as_str();
            let state = if s.starts_with("Paused") {
                State::Paused
            } else if matches!(s, "Thinking" | "Starting" | "Transcribing")
                || self.current.as_ref().is_some_and(|t| t.steps.is_empty())
            {
                State::Thinking
            } else {
                State::Working
            };
            if let Some(doing) = s.strip_prefix("Working: ") {
                return (State::Working, short(doing, 34));
            }
            let label = match state {
                State::Paused => "Paused".to_string(),
                State::Thinking => "Thinking".to_string(),
                _ => self
                    .current
                    .as_ref()
                    .and_then(|t| t.steps.iter().rev().find(|s| s.took.is_none()).or(t.steps.last()))
                    .map(|s| short(if s.took.is_none() { &s.doing } else { &s.text }, 34))
                    .unwrap_or_else(|| "Working".into()),
            };
            return (state, label);
        }
        if let Some(at) = self.ended_at
            && at.elapsed() < Duration::from_millis(2600)
            && let Some(Some(outcome)) = self.current.as_ref().map(|t| &t.outcome)
        {
            return match outcome {
                Ok(t) if t.starts_with("stopped") => (State::Paused, "Stopped".into()),
                Ok(_) => (State::Done, "Done".into()),
                Err(e) => (State::Error, short(e.lines().next().unwrap_or("Did not finish"), 40)),
            };
        }
        if self.listening && self.asleep {
            return (State::Asleep, "Asleep · say “wake up”".into());
        }
        if self.listening {
            if self
                .ignored_at
                .is_some_and(|t| t.elapsed() < Duration::from_millis(1600))
            {
                return (State::Ignored, "Not for me".into());
            }
            if self.speaking {
                return (State::Hearing(audio::level(&self.level)), "Hearing you".into());
            }
            if self.writes {
                return (State::Working, "Writing · say “stop writing”".into());
            }
            return (State::Listening, "Listening".into());
        }
        (State::Idle, String::new())
    }

    // --------------------------------------------------------------- overlay

    fn overlay(&mut self, ctx: &egui::Context) {
        self.companion_window(ctx);
        if !self.rehearsal.is_empty() && self.reply_at.elapsed() > Duration::from_secs(2) {
            self.reply_at = Instant::now();
            // What stands there now is kept as a picture first, `--shots <folder>`.
            self.shots += 1;
            let words = self.rehearsal.pop_front().unwrap_or_default();
            self.restyle(&words);
        }
        self.message_window(ctx);
    }

    /// Send the cursor to a place on the screen, in physical pixels.
    fn fly_to(&mut self, target: Pos2) {
        self.companion.target = Some(target);
        let ppp = self.ctx.native_pixels_per_point().unwrap_or(1.0);
        let now = self.started.elapsed().as_secs_f64();
        self.companion
            .flight
            .go((target.to_vec2() / ppp).to_pos2(), cloud_center(ppp), now);
        self.ctx.request_repaint();
    }

    /// Show what is being done, once the cursor is there. In a dry run it
    /// only points: nothing is clicked or typed.
    fn cue(&mut self, act: effects::Act) {
        let act = if self.settings.mode().posts_nothing() && !self.companion.tour {
            effects::Act::Point
        } else {
            act
        };
        let now = self.started.elapsed().as_secs_f64();
        self.companion.acted_at = now;
        self.companion.stage.cue(act, now);
        self.ctx.request_repaint();
    }

    /// The cursor and everything round it, in one clear window over the
    /// screen: the thread reaches from the cloud to the cursor. Clicks go
    /// through it, and it never takes the focus.
    fn cursor_window(&mut self, ctx: &egui::Context, state: pointer::State, label: &str, t: f32) {
        let now = self.started.elapsed().as_secs_f64();
        let ppp = ctx.native_pixels_per_point().unwrap_or(1.0);
        let cloud = cloud_center(ppp);
        let animate = motion(ctx);
        let waits = self.running && now - self.companion.acted_at < WAIT_THERE;
        let stay = self.confirm.is_some() || waits || (animate && self.companion.stage.busy(now));
        // It looks about while it thinks.
        let glance = if matches!(state, pointer::State::Thinking) {
            (t * 1.4).sin() * 0.13
        } else {
            0.0
        };
        self.companion.flight.tick(cloud, stay, glance, now);
        let mut pose = self.companion.flight.pose(now, animate);
        let since = self.pointer.1.elapsed().as_secs_f32();
        if let Some(pose) = pose.as_mut().filter(|p| animate && !p.moving) {
            pose.tip.y -= pointer::HOP_HEIGHT * pointer::hop(state, since).0;
        }
        if animate {
            let rock = self.companion.stage.step(effects::Now {
                at: now,
                pose: pose.as_ref(),
                landed: self.companion.flight.landed(now),
                state,
                since,
                cloud,
            });
            self.companion.flight.nudge(rock);
        } else {
            self.companion.stage.clear();
        }
        if self.marks.as_ref().is_some_and(marks::Marks::over) {
            self.marks = None;
        }
        let marks = &self.marks;
        let showing = pose.is_some() || !self.companion.stage.empty() || marks.is_some();
        // Parked and small, not closed, while there is nothing to show: a new
        // window takes too long to appear for the first frames of a flight.
        // One row short of the screen: Windows treats an exact cover as a
        // full-screen app, and holds back its notifications.
        let [w, h] = winutil::primary_size();
        let (at, size) = if showing {
            (Pos2::ZERO, Vec2::new(w, h - 1.0) / ppp)
        } else {
            (Pos2::from(PARKED), FOLDED)
        };
        let builder = egui::ViewportBuilder::default()
            // GlazeWM's rule in the user's config ignores this title: under a
            // name it does not know, it would tile the cursor like an app.
            .with_title("Apollo answer")
            .with_position(at)
            .with_inner_size(size)
            .with_decorations(false)
            .with_transparent(true)
            .with_mouse_passthrough(true)
            .with_window_level(egui::WindowLevel::AlwaysOnTop)
            .with_taskbar(false)
            .with_active(false)
            .with_resizable(false);
        let beside = self.companion.flight.label(now, animate);
        let stage = &self.companion.stage;
        let mut left = false;
        let before = self.pointer_before;
        ctx.show_viewport_immediate(ViewportId::from_hash_of("cursor"), builder, |ctx, _| {
            static READY: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
            if !READY.load(std::sync::atomic::Ordering::Relaxed) && winutil::present_cursor() {
                READY.store(true, std::sync::atomic::Ordering::Relaxed);
            }
            let p = egui::CentralPanel::default()
                .frame(egui::Frame::NONE)
                .show(ctx, |ui| ui.painter().clone())
                .inner;
            if !showing {
                return;
            }
            if let Some(m) = marks {
                let age = if animate { m.since.elapsed().as_secs_f32() } else { 1.0 };
                m.paint(&p, ctx.screen_rect().size() + Vec2::new(0.0, 1.0 / ppp), age);
                if age < 0.2 {
                    ctx.request_repaint();
                }
            }
            stage.under(&p, now, Vec2::ZERO);
            let Some(pose) = &pose else { return };
            let touch = stage.touch(now);
            pointer::fly(&p, pose, Vec2::ZERO, (state, before), since, t, touch);
            stage.over(&p, pose, now, Vec2::ZERO);
            let side = if animate { stage.side() } else { 0.0 };
            left = pointer::tag(&p, pose, Vec2::ZERO, state, label, t, beside, side);
        });
        self.companion.stage.left = left;
        if animate && (showing || self.companion.flight.gulp(now) != 0.0) {
            ctx.request_repaint(); // every frame while something moves
        }
    }

    /// `--flight` (a developer check): one of everything, over and over.
    fn tour(&mut self) -> Option<(pointer::State, String)> {
        use effects::Act;
        use pointer::State;
        const BEAT: f64 = 2.0;
        if !self.companion.tour {
            return None;
        }
        let keys = || Act::Keys(vec!["Ctrl".into(), "L".into()]);
        let stops: [(f32, f32, Option<Act>, State, &str); 14] = [
            (0.30, 0.42, Some(Act::Click), State::Working, "Clicking"),
            (0.62, 0.30, Some(keys()), State::Working, "Pressing Ctrl+L"),
            (
                0.62,
                0.30,
                Some(Act::Type("hello cloud".into())),
                State::Working,
                "Typing hello cloud",
            ),
            (0.62, 0.30, None, State::Thinking, "Thinking"),
            (
                0.44,
                0.62,
                Some(Act::Open("Blender".into())),
                State::Working,
                "Opening Blender",
            ),
            (0.72, 0.55, Some(Act::Scroll(1.0, false)), State::Working, "Scrolling"),
            (0.36, 0.52, Some(Act::Right), State::Working, "Right-clicking"),
            (
                0.36,
                0.70,
                Some(Act::Drag(Vec2::new(140.0, -40.0))),
                State::Working,
                "Dragging",
            ),
            (
                0.50,
                0.50,
                Some(Act::Workspace("4".into())),
                State::Working,
                "Workspace 4",
            ),
            (0.975, 0.03, Some(Act::Close), State::Working, "Closing Notepad"),
            (0.60, 0.45, Some(Act::Double), State::Needs(0.6), "Send it in 3 s"),
            (0.60, 0.45, None, State::Done, "Done"),
            (0.40, 0.40, Some(Act::Point), State::Error, "Can't find Search"),
            (0.40, 0.40, None, State::Idle, ""),
        ];
        let now = self.started.elapsed().as_secs_f64();
        let beat = (now / BEAT) as usize;
        let (fx, fy, act, state, label) = stops[beat % stops.len()].clone();
        if self.companion.tour_beat != beat {
            self.companion.tour_beat = beat;
            let [x, y, w, h] = winutil::work_area();
            if !matches!(state, State::Idle | State::Done) {
                self.fly_to(Pos2::new(x + w * fx, y + h * fy));
            }
            match act {
                Some(act) => self.cue(act),
                None => self.companion.stage.result(now),
            }
        }
        // The cursor goes home on the last stop only.
        self.running = !matches!(state, State::Idle | State::Done);
        Some((state, label.into()))
    }

    fn companion_window(&mut self, ctx: &egui::Context) {
        // Some window managers resize borderless windows after creation.
        if ctx.input(|i| {
            i.viewport()
                .inner_rect
                .is_some_and(|r| r.width() > COMPANION_SIZE[0] + 2.0 || r.height() > COMPANION_SIZE[1] + 2.0)
        }) {
            ctx.send_viewport_cmd(egui::ViewportCommand::Maximized(false));
            ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(COMPANION_SIZE.into()));
        }
        static READY: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
        if !READY.load(std::sync::atomic::Ordering::Relaxed) && winutil::present_companion() {
            READY.store(true, std::sync::atomic::Ordering::Relaxed);
        }
        let (state, label) = self.tour().unwrap_or_else(|| self.pointer_state());
        if std::mem::discriminant(&state) != std::mem::discriminant(&self.pointer.0) {
            self.pointer_before = self.pointer.0;
            self.pointer = (state, Instant::now());
        } else {
            self.pointer.0 = state; // a level or countdown changed
        }
        let ppp = ctx.native_pixels_per_point().unwrap_or(1.0);
        let [x, y, w, _] = winutil::work_area();
        let mid = COMPANION_SIZE[0] * 0.5;
        let origin = Pos2::new((x + w * 0.5) / ppp - mid, y / ppp);
        if self.companion.origin != Some(origin) {
            ctx.send_viewport_cmd(egui::ViewportCommand::OuterPosition(origin));
            self.companion.origin = Some(origin);
        }
        let p = egui::CentralPanel::default()
            .frame(egui::Frame::NONE)
            .show(ctx, |ui| ui.painter().clone())
            .inner;
        let t = ctx.input(|i| i.time) as f32;
        self.cursor_window(ctx, state, &label, t);
        if self.dismissed && !self.running && self.confirm.is_none() {
            ctx.request_repaint_after(Duration::from_millis(250));
            return; // "close yourself": nothing over the screen
        }
        let gulp = if motion(ctx) {
            self.companion.flight.gulp(self.started.elapsed().as_secs_f64())
        } else {
            0.0
        };
        let out = self.companion.flight.out();
        let since = self.pointer.1.elapsed().as_secs_f32();
        // The cursor carries the label while it is out.
        let shown = if out { "" } else { &label };
        pointer::dock(&p, state, shown, since, t, mid, gulp, out);
        // 30 frames a second for the cloud at rest: egui takes one frame of a
        // 60 Hz screen off the time it is given.
        ctx.request_repaint_after(Duration::from_millis(if !motion(ctx) { 250 } else { 50 }));
    }

    // The main window (sidebar, pages) is in window.rs; models in models.rs.

    // ------------------------------------------------------------- quick ask

    /// The quick-ask bar: a box in the upper middle of the primary display.
    /// Enter sends the request, Esc or clicking elsewhere closes it.
    fn quick_window(&mut self, ctx: &egui::Context) {
        let Some(mut q) = self.quick.take() else { return };
        let ppp = ctx.native_pixels_per_point().unwrap_or(1.0);
        let [x, y, w, h] = winutil::work_area();
        let size = Vec2::new(640.0, 64.0);
        let pos = Pos2::new((x + w / 2.0) / ppp - size.x / 2.0, (y + h * 0.28) / ppp);
        let builder = egui::ViewportBuilder::default()
            .with_title("Apollo ask")
            .with_position(pos)
            .with_inner_size(size)
            .with_decorations(false)
            .with_transparent(true)
            .with_window_level(egui::WindowLevel::AlwaysOnTop)
            .with_taskbar(false)
            .with_resizable(false);
        let busy = self.running.then(|| self.status.clone());
        let mode = mode_label(self.settings.mode());
        let mut submit = None;
        let mut close = false;
        // Esc gives the front back; a click elsewhere already moved it.
        let mut give_back = false;
        ctx.show_viewport_immediate(ViewportId::from_hash_of("quick-ask"), builder, |ctx, _| {
            if q.frames < 2 {
                // The hotkey gives this process the right to come to the front.
                ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
            }
            let focused = ctx.input(|i| i.viewport().focused);
            if focused == Some(true) {
                q.was_focused = true;
            } else if q.was_focused && focused == Some(false) {
                close = true; // clicked elsewhere
            }
            if ctx.input(|i| i.key_pressed(egui::Key::Escape) || i.viewport().close_requested()) {
                close = true;
                give_back = true;
            }
            egui::CentralPanel::default().frame(egui::Frame::NONE).show(ctx, |ui| {
                egui::Frame::NONE
                    .fill(CARD)
                    .stroke(Stroke::new(1.0_f32, CARD_EDGE))
                    .corner_radius(CornerRadius::same(26))
                    .inner_margin(Margin::symmetric(20, 14))
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            let (r, _) = ui.allocate_exact_size(Vec2::new(24.0, 30.0), egui::Sense::hover());
                            pointer::mark(ui.painter(), r.left_top() + Vec2::new(2.0, 2.0), 0.52);
                            let hint = match &busy {
                                Some(status) => format!("Busy: {status}…"),
                                None => "Ask me anything".to_string(),
                            };
                            let edit = ui.add(
                                egui::TextEdit::singleline(&mut q.text)
                                    .hint_text(hint)
                                    .font(FontId::proportional(18.0))
                                    .frame(false)
                                    .desired_width(ui.available_width() - 90.0),
                            );
                            if q.frames < 3 {
                                edit.request_focus();
                            }
                            if edit.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                                submit = Some(q.text.trim().to_string());
                            }
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                ui.label(RichText::new(mode).color(MUTED).size(12.0));
                            });
                        });
                    });
            });
        });
        q.frames += 1;
        match submit {
            Some(text) if !text.is_empty() && !self.running => {
                self.log_line(&format!("quick ask: {text}"));
                winutil::set_foreground(q.previous);
                self.start_request(text);
            }
            // Enter on an empty bar, or while a request runs: keep it open.
            Some(_) => self.quick = Some(q),
            None if close => {
                if give_back {
                    winutil::set_foreground(q.previous);
                }
            }
            None => {
                self.quick = Some(q);
                ctx.request_repaint_after(Duration::from_millis(250));
            }
        }
    }

    // --------------------------------------------------------------- confirm

    /// The question, next to where Freefall is about to act: what it wants to
    /// do in one sentence, why it asks, and two big buttons. The line under
    /// them runs out with the time. While listening, a yes or no said aloud
    /// answers it too. Unanswered, it is a no. It never takes the keyboard.
    fn confirm_window(&mut self, ctx: &egui::Context) {
        let Some(p) = &self.confirm else { return };
        let total = p.seconds.max(1.0);
        let left = (total - p.since.elapsed().as_secs_f64()).max(0.0);
        let ppp = ctx.native_pixels_per_point().unwrap_or(1.0);
        // Pin confirmations near the action, independently of the dock.
        let anchor = self
            .companion
            .target
            .or_else(|| winutil::cursor_pos().map(|[x, y]| Pos2::new(x, y)))
            .unwrap_or(Pos2::new(400.0, 300.0));
        // Freeze the prompt before the user moves the mouse toward its buttons.
        let size = Vec2::from(CONFIRM_SIZE);
        let at = *self.confirm_anchor.get_or_insert_with(|| {
            let [x, y, w, h] = winutil::work_area();
            let left = x / ppp + 8.0;
            let top = y / ppp + 8.0;
            let below = anchor.y / ppp + 36.0;
            let y = if below + size.y <= top + h / ppp - 16.0 {
                below
            } else {
                anchor.y / ppp - size.y - 85.0
            };
            Pos2::new(
                (anchor.x / ppp - 24.0).clamp(left, (left + w / ppp - size.x - 16.0).max(left)),
                y.clamp(top, (top + h / ppp - size.y - 16.0).max(top)),
            )
        });
        let builder = egui::ViewportBuilder::default()
            .with_title("Apollo needs your OK")
            .with_position(at)
            .with_inner_size(size)
            .with_max_inner_size(size)
            .with_decorations(false)
            .with_transparent(false)
            .with_window_level(egui::WindowLevel::AlwaysOnTop)
            .with_taskbar(false)
            .with_active(false)
            .with_resizable(false);
        let mut answer = None;
        ctx.show_viewport_immediate(ViewportId::from_hash_of("confirm"), builder, |ctx, _| {
            if ctx.input(|i| i.viewport().close_requested()) {
                answer = Some(false);
            }
            answer = self.confirm_card(ctx, (left / total) as f32).or(answer);
        });
        if left <= 0.0 {
            answer = Some(false);
        }
        if let Some(a) = answer
            && let Some(p) = self.confirm.take()
        {
            let _ = p.reply.send(a);
            ctx.request_repaint();
        } else {
            ctx.request_repaint_after(Duration::from_millis(if motion(ctx) { 40 } else { 250 }));
        }
    }

    fn confirm_card(&self, ctx: &egui::Context, left: f32) -> Option<bool> {
        use kit::{Feel, icons as i};
        let p = self.confirm.as_ref()?;
        let (glyph, color) = match p.kind.as_str() {
            "type" => (i::PENCIL, ACCENT_LIGHT),
            "send" => (i::SEND, ACCENT_LIGHT),
            "delete" => (i::DELETE, DANGER),
            "close" => (i::CROSS, WARN),
            "pay" => (i::CARD, OK),
            "open" => (i::APPS, ACCENT_LIGHT),
            "keys" => (i::KEYBOARD, ACCENT_LIGHT),
            "click" => (i::POINTER, ACCENT_LIGHT),
            _ => (i::HELP, WARN),
        };
        let mut answer = None;
        egui::CentralPanel::default()
            .frame(egui::Frame::NONE.fill(CARD).inner_margin(Margin::symmetric(18, 14)))
            .show(ctx, |ui| {
                let edge = ui.max_rect().expand2(Vec2::new(18.0, 14.0));
                ui.horizontal_top(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(46.0), egui::Sense::hover());
                    let k = kit::arrive(ctx, egui::Id::new(("ask", p.since)), 0.0, 0.4);
                    kit::badge(ui.painter(), r.center(), glyph, 21.0 * kit::spring(k), color);
                    ui.add_space(4.0);
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        ui.spacing_mut().item_spacing.y = 3.0;
                        ui.add(egui::Label::new(kit::title(short(&p.text, 130), 15.5)).wrap());
                        if !p.why.is_empty() {
                            ui.add(egui::Label::new(kit::quiet(short(&p.why, 120))).wrap());
                        }
                    });
                });
                ui.with_layout(egui::Layout::bottom_up(egui::Align::Min), |ui| {
                    ui.add_space(2.0);
                    kit::bar(ui, 40.0, |ui| {
                        if self.listening && !self.asleep {
                            let (r, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                            kit::icon(ui.painter(), r.center(), i::MIC, 13.0, ACCENT_LIGHT);
                            ui.label(kit::quiet("or say yes or no").size(12.5));
                        }
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if kit::sized_button(ui, Some(i::CHECK), "Yes", Feel::Main, 104.0, 38.0).clicked() {
                                answer = Some(true);
                            }
                            if kit::sized_button(ui, None, "No", Feel::Plain, 84.0, 38.0).clicked() {
                                answer = Some(false);
                            }
                        });
                    });
                });
                let p = ui.ctx().layer_painter(ui.layer_id());
                p.rect_stroke(edge, 0.0, Stroke::new(1.0_f32, CARD_EDGE), egui::StrokeKind::Inside);
                let line = |part: f32| {
                    egui::Rect::from_min_size(
                        edge.left_bottom() - Vec2::new(0.0, 4.0),
                        Vec2::new(edge.width() * part, 4.0),
                    )
                };
                p.rect_filled(line(1.0), 0.0, Color32::from_rgb(232, 240, 246));
                p.rect_filled(line(left), 0.0, if left < 0.25 { WARN } else { ACCENT_LIGHT });
            });
        answer
    }

    fn consent_window(&mut self, ctx: &egui::Context) {
        // The consent is answered in the panel; make sure it is open.
        if self.consent.is_some() && (!self.panel_open || self.page != Page::Home) {
            self.open_panel(Page::Home);
        }
        let _ = ctx;
    }
}

impl eframe::App for App {
    fn clear_color(&self, _visuals: &egui::Visuals) -> [f32; 4] {
        [0.0, 0.0, 0.0, 0.0]
    }

    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        winutil::next_refresh();
        if let Some((count, slowest, when, last, printed)) = &mut self.companion.frames {
            let now = self.started.elapsed().as_secs_f64();
            *count += 1;
            if now - *last > *slowest {
                (*slowest, *when) = (now - *last, now);
            }
            *last = now;
            if now - *printed >= 2.0 {
                eprintln!(
                    "frames {count} in {:.1} s, slowest {:.1} ms at {when:.2}",
                    now - *printed,
                    *slowest * 1000.0
                );
                (*count, *slowest, *printed) = (0, 0.0, now);
            }
        }
        // Recheck while open so changing Windows accessibility settings takes
        // effect without a restart. All viewports share the context style.
        let animate = winutil::animations_enabled();
        if animate != motion(ctx) {
            let duration = if animate {
                egui::Style::default().animation_time
            } else {
                0.0
            };
            ctx.all_styles_mut(|style| style.animation_time = duration);
        }
        self.browser.poll(ctx);
        self.setup_poll();
        self.update_poll();
        self.pump(ctx);
        winutil::ACTIVE.store(
            self.running
                || self.listening
                || self.recording.is_some()
                || self.confirm.is_some()
                || self.consent.is_some(),
            std::sync::atomic::Ordering::Relaxed,
        );
        // Only push to talk ends when the talk key is released.
        if !self.listening && self.recording.is_some() {
            let held = winutil::main_vk(&self.settings.talk_key).is_none_or(winutil::key_down);
            if held {
                ctx.request_repaint_after(Duration::from_millis(30));
            } else {
                self.log_line("talk key up");
                self.talk_end();
            }
        }
        // A new error (the talk key is taken, no microphone, ...): log it
        // and open the panel, where the banner says what to do.
        if self.error.is_some() && self.error != self.error_shown {
            self.error_shown = self.error.clone();
            let e = self.error.clone().unwrap_or_default();
            self.log_line(&format!("error {e}"));
            if !self.panel_open {
                self.open_panel(Page::Home);
            }
        }
        self.consent_window(ctx);
        self.overlay(ctx);
        self.main_window(ctx);
        self.confirm_window(ctx);
        self.quick_window(ctx);
        if self.gallery {
            pointer::gallery(ctx);
        }
        // Keep every window of ours out of our own picture: new ones (the
        // panel, a confirmation) as they open, the rest every few seconds.
        let windows = usize::from(self.quick.is_some())
            + usize::from(self.panel_open)
            + usize::from(self.confirm.is_some())
            + usize::from(self.message_shows())
            + usize::from(self.recording.is_some() || self.ended_at.is_none_or(|t| t.elapsed() < CARD_LINGER));
        if windows != self.windows_seen || self.last_exclude.is_none_or(|t| t.elapsed() > Duration::from_secs(3)) {
            winutil::exclude_own_windows_from_capture();
            self.windows_seen = windows;
            self.last_exclude = Some(Instant::now());
        }
        ctx.request_repaint_after(Duration::from_secs(3));
    }
}

fn arg(flag: &str) -> Option<String> {
    let args: Vec<String> = std::env::args().collect();
    args.iter()
        .position(|a| a == flag)
        .and_then(|i| args.get(i + 1).cloned())
        .filter(|t| !t.trim().is_empty())
}

/// The version of the installer this app came in (build-msi.ps1).
fn release() -> &'static str {
    option_env!("FREEFALL_VERSION").unwrap_or(env!("CARGO_PKG_VERSION"))
}

/// `%APPDATA%\Apollo\history`: what happened in each run, one file a run.
/// `active` holds the runs whose bugs are still to be fixed, `fixed` the
/// others. Nothing here is ever deleted or moved by the app.
fn history_dir() -> Option<std::path::PathBuf> {
    Some(Settings::path()?.with_file_name("history"))
}

fn open_log() -> Option<std::fs::File> {
    use std::io::Write;
    let dir = history_dir()?;
    std::fs::create_dir_all(dir.join("fixed")).ok()?;
    let active = dir.join("active");
    std::fs::create_dir_all(&active).ok()?;
    // Up to 0.3.14 there was one file, written over at each start.
    let old = dir.with_file_name("app.log");
    if old.exists() {
        let _ = std::fs::rename(old, free_name(&active, "before 0.3.15"));
    }
    let now = winutil::local_time();
    let mut file = std::fs::File::create_new(free_name(&active, &now)).ok()?;
    let _ = writeln!(file, "Apollo {} started {now}", release());
    for line in MOVED.get().into_iter().flatten() {
        let _ = writeln!(file, "{line}");
    }
    Some(file)
}

/// A name no file has yet: two runs may start in one second.
fn free_name(dir: &std::path::Path, stem: &str) -> std::path::PathBuf {
    (1..)
        .map(|n| match n {
            1 => dir.join(format!("{stem}.log")),
            _ => dir.join(format!("{stem} ({n}).log")),
        })
        .find(|p| !p.exists())
        .unwrap_or_else(|| dir.join(format!("{stem}.log")))
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_confirmation_is_asked_in_plain_words() {
        let q = super::question;
        assert_eq!(
            q("press return (into text field \"Message\")"),
            "Press Enter in “Message”? It may send it."
        );
        assert_eq!(q("press return"), "Press Enter here? It may send something.");
        assert_eq!(q("click (button \"Delete account\")"), "Click “Delete account”?");
        assert_eq!(q("éteindre."), "éteindre?"); // no cut inside a letter
    }

    #[test]
    fn windows_fonts_give_every_family_a_font() {
        let fonts = super::system_fonts(&Default::default());
        for family in [
            eframe::egui::FontFamily::Proportional,
            eframe::egui::FontFamily::Monospace,
        ] {
            let names = fonts.families.get(&family).cloned().unwrap_or_default();
            assert!(!names.is_empty(), "{family:?} has no font");
            assert!(names.iter().all(|n| fonts.font_data.contains_key(n)));
        }
    }

    #[test]
    fn a_history_file_is_never_written_over() {
        let dir = std::env::temp_dir().join(format!("freefall-history-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        for name in ["now.log", "now (2).log", "now (3).log"] {
            let path = super::free_name(&dir, "now");
            assert_eq!(path.file_name().unwrap(), name);
            std::fs::write(path, "x").unwrap();
        }
        std::fs::remove_dir_all(dir).unwrap();
        let now = crate::winutil::local_time();
        assert!(now.len() == 19 && !now.contains([':', '/', '\\']), "{now}");
    }

    #[test]
    fn dry_run_results_read_as_would() {
        let line = super::summarize_observed(r#"{"via":"dry-run","planned":["move 1 2","down left"]}"#);
        assert_eq!(line, "would move 1 2, down left");
    }
}
