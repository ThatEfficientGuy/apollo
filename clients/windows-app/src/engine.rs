//! The engine thread: owns the brain process and runs one session per
//! request (typed or spoken), with the shared client core and the real
//! Windows backends. The UI talks to it through two channels and is woken
//! with `wake` whenever something arrives for it.
//!
//! Everything that protects the user stays in the core: dry-run by default,
//! the mode gate, Private mode, secure fields never read, Esc twice, takeover.
//! The engine only adds what a UI needs: consent and confirmations asked in
//! a window, and the planned points the companion flies to.

use std::path::{Path, PathBuf};
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, TryRecvError};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use freefall_client_core::consent::{self, Gate};
use freefall_client_core::plan::PlannedEvent;
use freefall_client_core::privacy::CaptureScope;
use freefall_client_core::protocol::{BrainEvent, LabelUpdated, Mode};
use freefall_client_core::transport::{Transport, WsTransport};
use freefall_client_core::{Client, ClientConfig, disclosure};
use freefall_windows::brain::{self, StartedBrain};

use crate::credentials;
use crate::memory::Memory;
use crate::settings::{PROVIDERS, Settings};

pub const BRAIN_URL: &str = "ws://127.0.0.1:8765/v1/session";
/// The longest one request may run.
const TASK_BUDGET: Duration = Duration::from_secs(180);
/// PCM16 mono at 24 kHz, as the microphone streams it.
const ONE_SECOND: usize = 48_000;
/// More than this waiting at once means the loop was held up.
const STALLED_AUDIO: usize = 4 * ONE_SECOND;
/// How long a confirmation waits for the user before it is denied.
const CONFIRM_FALLBACK: Duration = Duration::from_secs(30);
/// Brain errors after which no task will start for this request (the
/// codes in server/session.py: `audio` is "No speech heard" and every other
/// push-to-talk failure).
const ENDS_REQUEST: [&str; 5] = ["missing_key", "dry_run_only", "audio", "audio_empty", "audio_busy"];
/// How long screenshots may keep failing before a request gives up.
const CAPTURE_GIVE_UP: Duration = Duration::from_secs(15);
/// A spoken request whose transcription started no task by then is over.
const NO_TASK_AFTER_SPEECH: Duration = Duration::from_secs(45);

pub enum ToEngine {
    /// (Re)start the brain with these settings.
    Configure(Box<Settings>),
    Ask(String),
    TalkStart,
    /// PCM16 little endian, 24 kHz mono.
    TalkAudio(Vec<u8>),
    TalkEnd,
    /// Stop the running request (the UI's Stop; Esc twice works too).
    Stop,
    /// Download an on-device speech model (`freefall speech-model install`).
    DownloadSpeech(String),
    /// Continuous listening on or off. While on, the UI streams the
    /// microphone as TalkAudio, and Ask goes into the same session.
    ListenStart,
    ListenStop,
}

#[derive(Debug)]
pub enum FromEngine {
    Context(freefall_client_core::protocol::PlannerContext),
    Brain(BrainState),
    /// A short status for the companion and the panel ("Thinking", "Clicking").
    Status(String),
    Said(String),
    /// Where the agent acts (or would act, in dry run), global screen pixels.
    Point {
        x: f64,
        y: f64,
        acting: bool,
    },
    Result {
        ok: bool,
        text: String,
    },
    Consent {
        question: String,
        reply: Sender<bool>,
    },
    Confirm {
        summary: String,
        /// Why it asks, and what kind of thing it is, from a brain that says so.
        why: Option<String>,
        kind: Option<String>,
        seconds: f64,
        reply: Sender<bool>,
    },
    /// The open confirmation was answered in words: its window goes.
    Confirmed,
    /// The request ended: Ok(note) when it finished or the user stopped it.
    Ended(Result<String, String>),
    Log(String),
    /// Speech model download progress, then its end.
    Download(String),
    Downloaded(Result<(), String>),
    /// Continuous listening: on or off, whether speech is heard right now,
    /// or why it stopped.
    Listen {
        feedback: Option<String>,
        on: bool,
        speaking: bool,
        error: Option<String>,
    },
    /// An utterance heard while listening, and what was done with it:
    /// task, note, stop, busy or ignored (not meant for Freefall).
    Heard {
        text: String,
        action: String,
    },
    /// A task started while listening ended; listening goes on.
    TaskEnded(Result<String, String>),
    /// The user asked for something about the app: listen_on, listen_off or
    /// quit_app, close_companion, teach_on, teach_off. Done once the request has ended.
    Itself(String),
    /// The command lines of one planner turn, as the brain sent them (the
    /// panel shows them as steps; their results arrive as Result, in order).
    Commands(Vec<String>),
}

#[derive(Debug, Clone, PartialEq)]
pub enum BrainState {
    Starting,
    Ready { notes: Vec<String>, verified: bool },
    Failed(String),
}

/// The brain's label for a request about the app itself.
const ITSELF: &str = "Apollo"; // the label of what is about the app

/// The brain and the shared client, which the Mac and Linux apps use too, still
/// write the old name in some messages. Folders and files really have it.
fn by_name(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut rest = text;
    while let Some(at) = rest.find("Freefall") {
        let (before, after) = (&rest[..at], &rest[at + "Freefall".len()..]);
        out.push_str(before);
        let in_a_path = before.ends_with(['\\', '/']) || after.starts_with(['\\', '/', '-', '_']);
        out.push_str(if in_a_path { "Freefall" } else { "Apollo" });
        rest = after;
    }
    out + rest
}

fn renamed(e: FromEngine) -> FromEngine {
    let end = |r: Result<String, String>| r.map(|t| by_name(&t)).map_err(|t| by_name(&t));
    match e {
        FromEngine::Status(t) => FromEngine::Status(by_name(&t)),
        FromEngine::Said(t) => FromEngine::Said(by_name(&t)),
        FromEngine::Result { ok, text } => FromEngine::Result {
            ok,
            text: by_name(&text),
        },
        FromEngine::Ended(r) => FromEngine::Ended(end(r)),
        FromEngine::TaskEnded(r) => FromEngine::TaskEnded(end(r)),
        FromEngine::Downloaded(r) => FromEngine::Downloaded(r.map_err(|t| by_name(&t))),
        other => other,
    }
}
/// How often the brain hears which text field has the keyboard.
const FOCUS_EVERY: Duration = Duration::from_millis(200);
/// The same while listening with nothing to do.
const FRONT_EVERY: Duration = Duration::from_millis(700);
/// The longest a request waits for the kind of app in front to be known.
const FRONT_WITHIN: Duration = Duration::from_millis(250);

/// What started a request.
enum Input {
    Text(String),
    Voice,
    /// Continuous listening: the session stays open until it is turned off.
    Listen,
}

pub struct Engine {
    rx: Receiver<ToEngine>,
    tx: Sender<FromEngine>,
    wake: Waker,
    settings: Settings,
    brain: Option<StartedBrain>,
    /// What the running brain was started with (a hash of its environment:
    /// planner, server address, speech, keys), kept in memory only.
    brain_for: Option<u64>,
    url: String,
    owner_token: Option<String>,
    /// How many of the brain's output lines went to the log already.
    brain_lines: usize,
    /// A recording is open: its TalkEnd has not arrived yet.
    talk_open: bool,
    /// The confirmation on the screen, for a yes or no said aloud.
    asking: Asking,
    /// Listen goes on in a new session: another model, voice or mode.
    again: bool,
    /// Notes what the user clicks, while they teach something.
    #[cfg(windows)]
    teacher: Option<freefall_windows::win::teach::Watcher>,
}

/// Faults while listening: a few are got over, one after the other is not.
#[derive(Default)]
struct Faults(Vec<Instant>);

impl Faults {
    fn go_on(&mut self, now: Instant) -> bool {
        self.0.retain(|t| now.duration_since(*t) < Duration::from_secs(60));
        self.0.push(now);
        self.0.len() < 4
    }
}

/// Its id and where its answer goes.
type Asking = Arc<Mutex<Option<(String, Sender<bool>)>>>;

/// Wakes the UI thread (egui's `request_repaint`).
pub type Waker = Arc<dyn Fn() + Send + Sync>;

pub fn spawn(rx: Receiver<ToEngine>, tx: Sender<FromEngine>, wake: Waker) {
    std::thread::Builder::new()
        .name("freefall-engine".into())
        .spawn(move || {
            let mut e = Engine {
                rx,
                tx,
                wake,
                settings: Settings::default(),
                brain: None,
                brain_for: None,
                url: BRAIN_URL.into(),
                owner_token: None,
                brain_lines: 0,
                talk_open: false,
                asking: Asking::default(),
                again: false,
                #[cfg(windows)]
                teacher: None,
            };
            e.run();
        })
        .expect("engine thread");
}

impl Engine {
    fn emit(&self, e: FromEngine) {
        let _ = self.tx.send(renamed(e));
        (self.wake)();
    }

    fn run(&mut self) {
        #[cfg(windows)]
        if let Err(e) = freefall_windows::win::init() {
            self.emit(FromEngine::Brain(BrainState::Failed(e)));
            return;
        }
        while let Ok(msg) = self.rx.recv() {
            match msg {
                ToEngine::Configure(s) => {
                    self.settings = *s;
                    self.ensure_brain();
                }
                ToEngine::Ask(text) => self.request(Input::Text(text)),
                ToEngine::TalkStart => {
                    self.talk_open = true;
                    self.request(Input::Voice);
                }
                ToEngine::DownloadSpeech(spec) => self.download(spec),
                ToEngine::ListenStart => self.request(Input::Listen),
                // Audio or a stop with no request running: nothing to do.
                ToEngine::TalkAudio(_) | ToEngine::TalkEnd | ToEngine::Stop | ToEngine::ListenStop => {}
            }
        }
        // The UI is gone: dropping the brain stops it.
    }

    /// Start the brain when it is not running (or died) or anything it reads
    /// at start changed: the planner, a server address, speech, or a key (the
    /// brain reads keys only when it starts, so a new key needs a restart).
    fn ensure_brain(&mut self) -> bool {
        let env = self.brain_env();
        let key = env_fingerprint(&env);
        let alive = self.brain.as_mut().is_some_and(|b| b.exited().is_none());
        if alive && self.brain_for.as_ref() == Some(&key) {
            return true;
        }
        self.brain = None; // stops the old one
        self.owner_token = None;
        self.emit(FromEngine::Brain(BrainState::Starting));
        let Some(python) = brain_python() else {
            self.emit(FromEngine::Brain(BrainState::Failed(
                "Apollo's brain is not installed next to the app. Reinstall Apollo, or set \
                 FREEFALL_BRAIN_PYTHON to a Python with freefall installed."
                    .into(),
            )));
            return false;
        };
        match brain::start_with(&python, BRAIN_URL, brain::START_WAIT, &env, true) {
            Ok(ensured) => {
                let verified = ensured.owner_token.is_some();
                let notes = ensured.started.as_ref().map(|b| b.notes()).unwrap_or_default();
                self.url = ensured.url;
                self.owner_token = ensured.owner_token;
                self.brain = ensured.started;
                self.brain_lines = 0;
                self.brain_for = Some(key);
                self.emit(FromEngine::Brain(BrainState::Ready { notes, verified }));
                true
            }
            Err(e) => {
                self.brain_for = None;
                self.emit(FromEngine::Brain(BrainState::Failed(e)));
                false
            }
        }
    }

    fn brain_env(&self) -> Vec<(String, String)> {
        brain_env(&self.settings)
    }

    /// Run the brain's own installer for a speech model (it checks every
    /// file's SHA-256), on its own thread; then restart the brain so it
    /// loads the model.
    fn download(&mut self, spec: String) {
        let Some(python) = brain_python() else {
            self.emit(FromEngine::Downloaded(Err("the brain is not installed".into())));
            return;
        };
        let (tx, wake) = (self.tx.clone(), self.wake_fn());
        std::thread::spawn(move || {
            let result = run_download(&python, &spec, |line| {
                let _ = tx.send(FromEngine::Download(line));
                wake();
            });
            let _ = tx.send(FromEngine::Downloaded(result));
            wake();
        });
        // The brain preloads the model when it starts: the UI sends
        // Configure again after the download ends.
    }

    /// A request, or listening. A fault inside it ends that one only: the
    /// next is taken as usual, and listening goes on in a new session.
    fn request(&mut self, input: Input) {
        let mut faults = Faults::default();
        while std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| self.serve(&input))).is_err() {
            self.recovered();
            if !matches!(input, Input::Listen) || !faults.go_on(Instant::now()) {
                self.talk_open = false;
                return self.emit(FromEngine::Ended(Err(
                    "Something went wrong inside Apollo. It is written down in panic.log. Please try again.".into(),
                )));
            }
            self.emit(FromEngine::Said(
                "Sorry, I lost my thread for a second. Say that again?".into(),
            ));
        }
    }

    /// Nothing of the request that failed stays open.
    fn recovered(&mut self) {
        self.asking = Asking::default();
        self.again = false;
        #[cfg(windows)]
        {
            self.teacher = None;
        }
        self.emit(FromEngine::TaskEnded(Err("something went wrong inside Apollo".into())));
    }

    fn serve(&mut self, input: &Input) {
        if !self.ensure_brain() {
            self.emit(FromEngine::Ended(Err("the brain is not running".into())));
            self.drain_voice(input);
            return;
        }
        let mut result = self.session(input);
        // Another model, voice or mode was chosen while listening: go on
        // listening with it. It kept the old one, so the demo model went on
        // answering after a real one was connected (user report).
        while std::mem::take(&mut self.again) && matches!(input, Input::Listen) {
            if !self.ensure_brain() {
                result = Err("the brain is not running".into());
                break;
            }
            result = self.session(input);
        }
        let result = match (result, self.brain.as_mut().and_then(|b| b.exited())) {
            (Err(e), Some(why)) => Err(format!("{e}\n{why}")),
            (r, _) => r,
        };
        #[cfg(windows)]
        {
            self.teacher = None; // nothing is watched outside a lesson
        }
        self.drain_voice(input);
        self.forward_brain_output();
        self.emit(FromEngine::Ended(result));
    }

    /// Skip what is left of a recording whose request ended before the talk
    /// keys were released. Nothing to skip once its TalkEnd was read: waiting
    /// for another held every spoken request open for a minute.
    fn drain_voice(&mut self, input: &Input) {
        if !matches!(input, Input::Voice) || !self.talk_open {
            return;
        }
        let until = Instant::now() + Duration::from_secs(60);
        while Instant::now() < until {
            match self.rx.recv_timeout(Duration::from_millis(200)) {
                Ok(ToEngine::TalkEnd) | Err(RecvTimeoutError::Disconnected) => {
                    self.talk_open = false;
                    return;
                }
                Ok(ToEngine::Configure(s)) => self.settings = *s,
                Ok(_) => {}
                Err(RecvTimeoutError::Timeout) => {}
            }
        }
    }

    #[cfg(not(windows))]
    fn session(&mut self, _: &Input) -> Result<String, String> {
        Err("the Apollo app runs on Windows only".into())
    }

    #[cfg(windows)]
    fn session(&mut self, input: &Input) -> Result<String, String> {
        use freefall_windows::win;

        let s = self.settings.clone();
        // Listen acts in the chosen mode too. It was a dry run here until
        // 0.3.14: it said "done" and nothing had happened.
        let mode = s.mode();
        if mode == Mode::Background && s.private_app().is_none() {
            return Err("Background mode acts inside one app. Name it under Modes and safety > One app only (for example brave), or use Drive mode.".into());
        }
        if mode == Mode::Drive && !s.drive_consent {
            return Err("Drive mode needs your OK first: choose Drive under Modes and safety.".into());
        }
        let target = s.private_app().as_deref().map(win::find_target).transpose()?;
        if s.require_brave_pair
            && mode == Mode::Background
            && s.private_app().is_some_and(|app| app.eq_ignore_ascii_case("brave"))
            && !target.is_some_and(|binding| win::bridge::exchange("ping", binding).unwrap_or(false))
        {
            return Err("Reconnect the isolated Brave window under Modes and safety.".into());
        }
        let backends = win::backends(target, mode == Mode::Background)?;
        let mut cfg = ClientConfig::new(freefall_windows::CLIENT_NAME);
        cfg.mode = mode;
        cfg.drive_consent = mode == Mode::Drive && s.drive_consent;
        cfg.owner_token = self.owner_token.clone();
        if let (Some(name), Some(binding)) = (s.private_app(), target) {
            let display = match backends.capture.displays().as_slice() {
                [] => return Err("no display".into()),
                [only] => only.id,
                displays => {
                    freefall_client_core::privacy::private_display(binding, displays, &backends.capture.windows())
                        .ok_or_else(|| format!("no visible window of {name} on any display"))?
                }
            };
            cfg.scope = CaptureScope::Private { display, binding, name };
        }
        let monitor = win::monitor::Monitor::start()?;
        let t = WsTransport::connect(&self.url, Duration::from_secs(5))?;
        let mut c = Client::new(cfg, t, backends);
        c.set_user_monitor(Box::new(move || monitor.drain()));
        let (tx, wake) = (self.tx.clone(), self.wake_fn());
        let asking = self.asking.clone();
        c.set_confirm_handler(Box::new(move |r| {
            let before = crate::winutil::foreground();
            let (reply, answer) = std::sync::mpsc::channel();
            *asking.lock().unwrap() = Some((r.confirm_id.clone(), reply.clone()));
            let _ = tx.send(FromEngine::Confirm {
                summary: by_name(&r.summary),
                why: r.why.as_deref().map(by_name),
                kind: r.kind.clone(),
                seconds: r.countdown_s,
                reply,
            });
            wake();
            let wait = Duration::from_secs_f64(r.countdown_s.max(1.0)).max(CONFIRM_FALLBACK);
            let (until, id, asking) = (Instant::now() + wait, r.cmd_id.clone(), asking.clone());
            Box::new(move || {
                let yes = match answer.try_recv() {
                    Ok(yes) => yes,
                    Err(TryRecvError::Empty) if Instant::now() < until => return None,
                    Err(_) => false,
                };
                *asking.lock().unwrap() = None;
                Some(yes && crate::winutil::confirmation_closed(before, id.as_deref()))
            })
        }));
        let created = c.start(Duration::from_secs(5))?;
        self.emit(FromEngine::Log(disclosure::line(&created, &disclosure::env_base_url)));

        // Consent before the first frame, asked in a window and remembered
        // per recipient set (the same file the terminal client keeps).
        let mut recipients = disclosure::recipients(&created, &disclosure::env_base_url);
        recipients.extend(disclosure::brain_recipient(&self.url));
        let (tx, wake) = (self.tx.clone(), self.wake_fn());
        let mut gate = Gate::new(
            consent::default_path(),
            false,
            Box::new(move |question| {
                let (reply, answer) = std::sync::mpsc::channel();
                let _ = tx.send(FromEngine::Consent {
                    question: question
                        .trim_end_matches(": ")
                        .replace(" Press Enter to accept, or type n and Enter to stop", ""),
                    reply,
                });
                wake();
                let yes = answer.recv_timeout(Duration::from_secs(600)).unwrap_or(false);
                Some(if yes { "y" } else { "n" }.to_string())
            }),
        );
        let tx = self.tx.clone();
        gate.check(&recipients, &mut |line| {
            let _ = tx.send(FromEngine::Log(line));
        })?;

        // A screenshot that fails now (a window Windows will not capture) is
        // retried while the request runs; it never ends the request by itself.
        if let Err(e) = c.capture_once() {
            self.emit(FromEngine::Log(format!("capture: {e} (retrying)")));
        }
        // Memory: context before the request, so its first turn has it.
        if created.provider.as_deref() == Some(self.settings.provider_spec().as_str()) {
            let profile = crate::identity::Profile::load(&self.settings)
                .map_err(|e| format!("Cannot read identity.json: {e}"))?;
            let context = if self.settings.memory && profile.recall {
                Memory::load().context()
            } else {
                String::new()
            };
            c.send_profile(&context, self.settings.memory, profile.payload(&self.settings))?;
        }
        match input {
            Input::Text(text) => {
                self.emit(FromEngine::Status("Thinking".into()));
                c.report_front(FRONT_WITHIN)?;
                c.send_text(text)?;
            }
            Input::Voice => {
                self.emit(FromEngine::Status("Listening".into()));
                self.stream_voice(&mut c)?;
                self.emit(FromEngine::Status("Transcribing".into()));
            }
            Input::Listen => {}
        }
        let outcome = if matches!(input, Input::Listen) {
            self.listen(&mut c)
        } else {
            self.follow(&mut c, matches!(input, Input::Voice))
        };
        let released = c.release_input();
        if !released.is_empty() {
            self.emit(FromEngine::Log(format!("released: {}", released.join(", "))));
        }
        for hint in c.refusal_hints() {
            self.emit(FromEngine::Log(hint));
        }
        for line in c.log.drain(..) {
            self.emit(FromEngine::Log(line));
        }
        outcome
    }

    fn wake_fn(&self) -> Waker {
        self.wake.clone()
    }

    /// Forward the recording until the talk keys are released, answering
    /// the brain meanwhile.
    fn stream_voice<T: Transport>(&mut self, c: &mut Client<T>) -> Result<(), String> {
        let start = Instant::now();
        let mut pcm = Vec::new();
        loop {
            // Take everything queued (the microphone sends about a hundred
            // chunks a second), then send it as one piece: one message per
            // pass fell seconds behind the recording.
            let mut ended = false;
            let first = self.rx.recv_timeout(Duration::from_millis(30));
            let mut next = match first {
                Ok(m) => Some(m),
                Err(RecvTimeoutError::Timeout) => None,
                Err(RecvTimeoutError::Disconnected) => return Err("the app closed".into()),
            };
            while let Some(m) = next.take() {
                match m {
                    ToEngine::TalkAudio(chunk) => pcm.extend_from_slice(&chunk),
                    ToEngine::TalkEnd => {
                        ended = true;
                        self.talk_open = false;
                    }
                    ToEngine::Stop => return Err("stopped".into()),
                    ToEngine::Configure(s) => self.settings = *s,
                    ToEngine::Ask(_)
                    | ToEngine::TalkStart
                    | ToEngine::DownloadSpeech(_)
                    | ToEngine::ListenStart
                    | ToEngine::ListenStop => {}
                }
                if !ended {
                    next = self.rx.try_recv().ok();
                }
            }
            if !pcm.is_empty() {
                c.send_audio(&pcm)?;
                pcm.clear();
            }
            if ended || start.elapsed() > Duration::from_secs(120) {
                c.report_front(FRONT_WITHIN)?;
                return c.end_audio();
            }
            c.poll_user()?;
            if c.stopped() {
                return Err("stopped: Esc pressed twice".into());
            }
            c.pump(Duration::from_millis(1))?;
        }
    }

    /// Answer the brain until the task ends, the user stops it or time is up.
    /// Change the memory file when memory is on (memory.rs). A failed write
    /// is logged, never a failed request.
    fn remember(&self, change: impl FnOnce(&mut Memory)) {
        if !self.settings.memory {
            return;
        }
        let mut m = Memory::load();
        change(&mut m);
        if let Err(e) = m.save() {
            self.emit(FromEngine::Log(format!("memory not saved: {e}")));
        }
    }

    fn follow<T: Transport>(&mut self, c: &mut Client<T>, spoken: bool) -> Result<String, String> {
        let start = Instant::now();
        let mut last_frame = Instant::now();
        let mut last_focus = Instant::now();
        let mut results_seen = 0;
        let mut task_seen = false;
        let mut task_error = None;
        // When screenshots last worked: a request ends only after the app
        // could not be seen for CAPTURE_GIVE_UP in a row.
        let mut last_seen = Instant::now();
        loop {
            if start.elapsed() > TASK_BUDGET {
                return Err("timed out before the task ended".into());
            }
            if spoken && !task_seen && start.elapsed() > NO_TASK_AFTER_SPEECH {
                return Err("Didn't catch that. Hold the talk key while you speak.".into());
            }
            loop {
                match self.rx.try_recv() {
                    Ok(ToEngine::Stop) => return Ok("stopped".into()),
                    Ok(ToEngine::Configure(s)) => self.settings = *s,
                    Ok(_) => {}
                    Err(_) => break,
                }
            }
            c.poll_user()?;
            if c.stopped() {
                return Ok("stopped: Esc pressed twice".into());
            }
            let t = Instant::now();
            let event = c.pump(Duration::from_millis(50))?;
            if t.elapsed() > Duration::from_millis(1000) {
                self.emit(FromEngine::Log(format!(
                    "slow: reading the brain took {:.1} s",
                    t.elapsed().as_secs_f64()
                )));
            }
            self.forward_planned(c);
            while results_seen < c.results.len() {
                let r = &c.results[results_seen];
                results_seen += 1;
                self.emit(FromEngine::Result {
                    ok: r.ok,
                    text: match &r.error {
                        Some(e) => e.clone(),
                        None => r.observed.as_ref().map(|o| o.to_string()).unwrap_or_default(),
                    },
                });
            }
            if c.stopped() {
                return Ok("stopped: Esc pressed twice".into());
            }
            match event {
                Some(BrainEvent::SafetyStarted(p)) => {
                    #[cfg(windows)]
                    crate::winutil::remember_surface(&p.cmd_id, c.preview_point(), c.cfg.mode == Mode::Drive);
                    if let Some((x, y)) = c.preview_point() {
                        self.emit(FromEngine::Point {
                            x,
                            y,
                            acting: !c.cfg.mode.posts_nothing(),
                        });
                    }
                }
                Some(BrainEvent::PlannerContext(r)) => self.emit(FromEngine::Context(r)),
                Some(BrainEvent::Say(s)) => self.emit(FromEngine::Said(s.text)),
                Some(BrainEvent::ConfirmHeard(h)) => self.confirm_heard(&h),
                Some(BrainEvent::Label(l)) => self.label(l, !c.cfg.mode.posts_nothing()),
                Some(BrainEvent::TaskUpdated(t)) => {
                    if !task_seen {
                        self.remember(|m| m.record(&t.title));
                    }
                    task_seen = true;
                    self.emit(FromEngine::Log(format!("event task.updated state={}", t.state)));
                    match t.state.as_str() {
                        "done" => {
                            self.remember(|m| m.finish(true));
                            return Ok(t.title);
                        }
                        "stopped" => {
                            self.remember(|m| m.finish(false));
                            return Err(task_error.unwrap_or_else(|| format!("task stopped: {}", t.title)));
                        }
                        _ => self.emit(FromEngine::Status(t.title)),
                    }
                }
                Some(BrainEvent::Error(e)) => {
                    if !task_seen && ENDS_REQUEST.contains(&e.code.as_str()) {
                        return Err(e.message);
                    }
                    task_error = Some(e.message.clone());
                    self.emit(FromEngine::Log(format!("brain: {}", e.message)));
                }
                Some(BrainEvent::Other(kind)) => self.emit(FromEngine::Log(format!("event {kind}"))),
                Some(BrainEvent::Commands(c)) => {
                    let lines: Vec<String> = c.cmds.iter().map(|w| w.line.clone()).collect();
                    self.emit(FromEngine::Log(format!("event commands {lines:?}")));
                    self.emit(FromEngine::Commands(lines));
                }
                _ => {}
            }
            if c.confirming() {
                // The screen and the focus stay as they were asked about.
                (last_seen, last_frame) = (Instant::now(), Instant::now());
                continue;
            }
            if last_focus.elapsed() >= FOCUS_EVERY {
                c.report_focus()?;
                last_focus = Instant::now();
            }
            if last_frame.elapsed() >= Duration::from_secs(1) {
                let t = Instant::now();
                match c.capture_once() {
                    Ok(_) => last_seen = Instant::now(),
                    Err(e) if last_seen.elapsed() > CAPTURE_GIVE_UP => {
                        return Err(format!(
                            "Apollo couldn't see the app for {} s ({e}). Is its window open and not minimized?",
                            CAPTURE_GIVE_UP.as_secs()
                        ));
                    }
                    Err(e) => self.emit(FromEngine::Log(format!("capture: {e} (retrying)"))),
                }
                if t.elapsed() > Duration::from_millis(1000) {
                    self.emit(FromEngine::Log(format!(
                        "slow: a screen capture took {:.1} s",
                        t.elapsed().as_secs_f64()
                    )));
                }
                last_frame = Instant::now();
                self.forward_brain_output();
            }
        }
    }

    /// Continuous listening: stream the microphone, show what was heard, and
    /// answer the brain for every task it starts, until listening is turned
    /// off (the toggle, Stop, or Esc twice) or the brain stops it.
    fn listen<T: Transport>(&mut self, c: &mut Client<T>) -> Result<String, String> {
        c.set_listening(true)?;
        let mut last_frame = Instant::now();
        let mut last_focus = Instant::now();
        let mut results_seen = c.results.len();
        let mut task_open = false;
        let mut task_error = None;
        let mut pcm = Vec::new();
        loop {
            loop {
                match self.rx.try_recv() {
                    Ok(ToEngine::TalkAudio(chunk)) => pcm.extend_from_slice(&chunk),
                    Ok(ToEngine::ListenStop) | Ok(ToEngine::Stop) => {
                        let _ = c.set_listening(false);
                        return Ok("listening off".into());
                    }
                    #[cfg(test)]
                    Ok(ToEngine::Ask(text)) if text == tests::A_FAULT => panic!("{text}"),
                    Ok(ToEngine::Ask(text)) => {
                        c.report_front(FRONT_WITHIN)?;
                        c.send_text(&text)?;
                    }
                    Ok(ToEngine::Configure(s)) => {
                        // This session acts in the mode, and with the model,
                        // it was opened with.
                        let mode = s.mode() != c.cfg.mode;
                        self.settings = *s;
                        let model = self.brain_for != Some(env_fingerprint(&self.brain_env()));
                        if mode || model {
                            let _ = c.set_listening(false);
                            self.again = true;
                            return Ok("listening again".into());
                        }
                    }
                    Ok(_) => {}
                    Err(TryRecvError::Empty) => break,
                    Err(TryRecvError::Disconnected) => return Err("the app closed".into()),
                }
            }
            if pcm.len() > STALLED_AUDIO {
                // A confirmation was open: nothing was sent meanwhile, and what
                // was said to it is not a request. A pause ends the sentence
                // before it, so two halves are never joined into one.
                pcm = vec![0; ONE_SECOND];
            }
            if !pcm.is_empty() {
                c.send_audio(&pcm)?;
                pcm.clear();
            }
            c.poll_user()?;
            if c.stopped() {
                return Ok("stopped: Esc pressed twice".into());
            }
            #[cfg(windows)]
            for step in self.teacher.as_ref().map(|t| t.drain()).unwrap_or_default() {
                c.send_teach(&step)?;
            }
            let event = c.pump(Duration::from_millis(30))?;
            self.forward_planned(c);
            while results_seen < c.results.len() {
                let r = &c.results[results_seen];
                results_seen += 1;
                self.emit(FromEngine::Result {
                    ok: r.ok,
                    text: match &r.error {
                        Some(e) => e.clone(),
                        None => r.observed.as_ref().map(|o| o.to_string()).unwrap_or_default(),
                    },
                });
            }
            match event {
                Some(BrainEvent::SafetyStarted(p)) => {
                    #[cfg(windows)]
                    crate::winutil::remember_surface(&p.cmd_id, c.preview_point(), c.cfg.mode == Mode::Drive);
                    if let Some((x, y)) = c.preview_point() {
                        self.emit(FromEngine::Point {
                            x,
                            y,
                            acting: !c.cfg.mode.posts_nothing(),
                        });
                    }
                }
                Some(BrainEvent::PlannerContext(r)) => self.emit(FromEngine::Context(r)),
                Some(BrainEvent::ListenState(st)) => {
                    self.emit(FromEngine::Listen {
                        on: st.on,
                        speaking: st.speaking,
                        feedback: st.feedback.clone(),
                        error: st.error.clone(),
                    });
                    if !st.on {
                        return st.error.map_or_else(|| Ok("listening off".into()), Err);
                    }
                }
                Some(BrainEvent::ListenHeard(h)) => self.emit(FromEngine::Heard {
                    text: h.text,
                    action: h.action,
                }),
                Some(BrainEvent::Say(s)) => self.emit(FromEngine::Said(s.text)),
                Some(BrainEvent::ConfirmHeard(h)) => self.confirm_heard(&h),
                Some(BrainEvent::Label(l)) => self.label(l, !c.cfg.mode.posts_nothing()),
                Some(BrainEvent::TaskUpdated(t)) => {
                    self.emit(FromEngine::Log(format!("event task.updated state={}", t.state)));
                    match t.state.as_str() {
                        "done" | "stopped" => {
                            let done = t.state == "done";
                            self.remember(|m| m.finish(done));
                            task_open = false;
                            if done {
                                task_error = None;
                            }
                            self.emit(FromEngine::TaskEnded(if done {
                                Ok(t.title)
                            } else {
                                Err(task_error
                                    .take()
                                    .unwrap_or_else(|| format!("task stopped: {}", t.title)))
                            }));
                        }
                        _ => {
                            if !task_open {
                                self.remember(|m| m.record(&t.title));
                                task_open = true;
                            }
                            self.emit(FromEngine::Status(t.title));
                        }
                    }
                }
                Some(BrainEvent::Error(e)) => {
                    if task_open {
                        task_error = Some(e.message.clone());
                    }
                    self.emit(FromEngine::Log(format!("brain: {}", e.message)));
                }
                Some(BrainEvent::Other(kind)) => self.emit(FromEngine::Log(format!("event {kind}"))),
                Some(BrainEvent::Commands(c)) => {
                    let lines: Vec<String> = c.cmds.iter().map(|w| w.line.clone()).collect();
                    self.emit(FromEngine::Log(format!("event commands {lines:?}")));
                    self.emit(FromEngine::Commands(lines));
                }
                _ => {}
            }
            if c.confirming() {
                continue; // the screen and the focus stay as they were asked about
            }
            // Between requests too, so the next one finds what is in front.
            if last_focus.elapsed() >= if task_open { FOCUS_EVERY } else { FRONT_EVERY } {
                c.report_focus()?;
                last_focus = Instant::now();
            }
            // A fresh screen for the next task: every second while one runs,
            // every three seconds otherwise. A failed capture never ends listening.
            let every = Duration::from_secs(if task_open { 1 } else { 3 });
            if last_frame.elapsed() >= every {
                if let Err(e) = c.capture_once() {
                    self.emit(FromEngine::Log(format!("capture: {e} (retrying)")));
                }
                last_frame = Instant::now();
                self.forward_brain_output();
            }
        }
    }

    /// "Yes" said to the open confirmation: the same as pressing its button.
    /// One for another question changes nothing.
    fn confirm_heard(&mut self, h: &freefall_client_core::protocol::ConfirmHeard) {
        let mut asking = self.asking.lock().unwrap();
        if asking.as_ref().is_some_and(|(id, _)| *id == h.confirm_id)
            && let Some((_, reply)) = asking.take()
        {
            // The window goes first: its answer waits until it is gone.
            self.emit(FromEngine::Confirmed);
            let _ = reply.send(h.approved);
        }
    }

    /// What the brain is doing, and the cursor's place when it acts itself
    /// (closing a window, switching workspace): no command carries a point.
    fn label(&mut self, l: LabelUpdated, acting: bool) {
        let Some(detail) = l.detail.filter(|d| !d.is_empty()) else {
            return self.emit(FromEngine::Status(l.label));
        };
        if l.label == ITSELF {
            match detail.as_str() {
                #[cfg(windows)]
                "teach_on" => match freefall_windows::win::teach::Watcher::start() {
                    Ok(t) => self.teacher = Some(t),
                    Err(e) => self.emit(FromEngine::Log(e)),
                },
                #[cfg(windows)]
                "teach_off" => {
                    // Its last word (a text still being typed) is read first.
                    std::thread::sleep(Duration::from_millis(120));
                    self.teacher = None;
                }
                // A look at the screen the user asked for.
                "seen" => return crate::winutil::show_main_in_capture(Duration::from_secs(3)),
                _ => {}
            }
            if let Some(fact) = detail.strip_prefix("remember:") {
                return self.remember(|m| m.prefer(fact));
            }
            if let Some(fact) = detail.strip_prefix("forget:") {
                return self.remember(|m| m.forget(fact));
            }
            return self.emit(FromEngine::Itself(detail));
        }
        self.emit(FromEngine::Status(format!("{}: {detail}", l.label)));
        let [x, y, w, h] = crate::winutil::work_area();
        let middle = (f64::from(x + w / 2.0), f64::from(y + h / 2.0));
        let (x, y) = l.point.map_or(middle, |p| (p.x, p.y));
        self.emit(FromEngine::Point { x, y, acting });
    }

    /// The brain's new output lines, for the log (it prints no keys).
    fn forward_brain_output(&mut self) {
        let lines = self.brain.as_ref().map(|b| b.output()).unwrap_or_default();
        // The kept output is capped: after a trim, start over at its end.
        let from = if self.brain_lines > lines.len() {
            lines.len()
        } else {
            self.brain_lines
        };
        for line in &lines[from..] {
            self.emit(FromEngine::Log(format!("brain: {line}")));
        }
        self.brain_lines = lines.len();
    }

    fn forward_planned<T: Transport>(&mut self, c: &mut Client<T>) {
        let acting = !c.cfg.mode.posts_nothing();
        for events in std::mem::take(&mut c.planned) {
            for e in events {
                if let PlannedEvent::MouseMove { x, y } = e {
                    self.emit(FromEngine::Point { x, y, acting });
                }
            }
        }
    }
}

pub fn run_download(python: &Path, spec: &str, mut progress: impl FnMut(String)) -> Result<(), String> {
    use std::io::Read;
    use std::process::{Command, Stdio};
    let mut cmd = Command::new(python);
    cmd.args(["-I", "-B", "-m", "freefall.cli", "speech-model", "install", spec])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let mut child = cmd.spawn().map_err(|e| format!("cannot start the download: {e}"))?;
    let mut err = child.stderr.take();
    let errors = std::thread::spawn(move || {
        let mut s = String::new();
        if let Some(e) = err.as_mut() {
            let _ = e.read_to_string(&mut s);
        }
        s
    });
    // Progress lines end in \r or \n: report each one. The installer ends
    // with "ready"; a failed download printed "Error ..." and still exited 0.
    let mut last = String::new();
    if let Some(mut out) = child.stdout.take() {
        let mut buf = [0u8; 4096];
        let mut line = Vec::new();
        while let Ok(n) = out.read(&mut buf) {
            if n == 0 {
                break;
            }
            for &b in &buf[..n] {
                if b == b'\r' || b == b'\n' {
                    if !line.is_empty() {
                        last = String::from_utf8_lossy(&line).trim().to_string();
                        progress(last.clone());
                        line.clear();
                    }
                } else {
                    line.push(b);
                }
            }
        }
    }
    let status = child.wait().map_err(|e| e.to_string())?;
    let errors = errors.join().unwrap_or_default();
    if status.success() && last == "ready" {
        Ok(())
    } else {
        let why = errors.lines().chain([last.as_str()]).rfind(|l| !l.trim().is_empty());
        Err(why.unwrap_or("the download failed").trim().to_string())
    }
}

/// A hash of the brain's environment, to tell whether a restart is needed.
/// Never stored or shown.
pub fn env_fingerprint(env: &[(String, String)]) -> u64 {
    use std::hash::{Hash, Hasher};
    let mut h = std::collections::hash_map::DefaultHasher::new();
    env.hash(&mut h);
    h.finish()
}

/// The brain's environment: the planner and speech picks, a local server's
/// address, and every model key saved in Credential Manager. The same for the
/// brain the app starts and for `freefall ping` (Test connection).
pub fn brain_env(s: &Settings) -> Vec<(String, String)> {
    let mut env = vec![("FREEFALL_PROVIDER".to_string(), s.provider_spec())];
    // For `--control` (media, volume, windows): the brain runs this same app.
    if let Ok(app) = std::env::current_exe() {
        env.push(("FREEFALL_APP_EXE".into(), app.to_string_lossy().into_owned()));
    }
    if let Some(url) = s.base_url() {
        env.push((crate::settings::base_url_env(&s.provider), url));
    }
    env.push(("FREEFALL_APP_LEARNING".into(), (s.memory && s.learning).to_string()));
    if s.provider == "ollama" {
        env.push(("FREEFALL_APP_THINKING".into(), s.ollama_thinking.to_string()));
    }
    if s.provider == "fake" {
        // The scripted demo needs no network: the local safety checker.
        env.push(("FREEFALL_DECIDER".into(), "local".into()));
    }
    if !s.stt.is_empty() {
        env.push(("FREEFALL_STT".into(), s.stt.clone()));
    }
    // Applies only to models on this PC that point on a 0-1000 grid (the brain checks).
    env.push(("FREEFALL_LOCAL_IMAGE_EDGE".into(), s.local_image_edge.to_string()));
    for p in PROVIDERS {
        if let Some(var) = p.key_env
            && let Some(key) = credentials::load(var)
        {
            env.push((var.to_string(), key));
        }
    }
    env
}

/// The brain's Python: the installed one next to the app
/// (`<install>\brain\python\python.exe`), `FREEFALL_BRAIN_PYTHON`, or, in a
/// source checkout, the repository's `.venv` (`make venv`).
pub fn brain_python() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    if let Some(p) = brain::bundled_python(&exe) {
        return Some(p);
    }
    if let Some(p) = std::env::var_os("FREEFALL_BRAIN_PYTHON").map(PathBuf::from)
        && p.is_file()
    {
        return Some(p);
    }
    checkout_venv(&exe)
}

/// The checkout's `.venv` above the app (`clients\target\release\`). No
/// compile-time path is used: it would ship the build machine's folders in
/// the MSI, which build-msi.ps1 refuses. A build elsewhere
/// (CARGO_TARGET_DIR) names the brain with FREEFALL_BRAIN_PYTHON.
fn checkout_venv(exe: &Path) -> Option<PathBuf> {
    exe.ancestors().find_map(|dir| {
        let python = dir.join(".venv").join("Scripts").join("python.exe");
        (python.is_file() && dir.join("pyproject.toml").is_file()).then_some(python)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    pub(super) const A_FAULT: &str = "a fault made for the test";

    /// The real brain, model and screen, as while listening; it only looks.
    /// With APPDATA and FREEFALL_DATA_DIR set apart, and FREEFALL_BRAIN_PYTHON
    /// the installed brain's: an old copy makes the old data folder again.
    #[test]
    #[ignore = "the real brain, model and screen"]
    fn live_a_look_at_the_screen_and_a_fault() {
        crate::winutil::tests::old_style_windows();
        let (to, rx) = std::sync::mpsc::channel();
        let (tx, from) = std::sync::mpsc::channel();
        spawn(rx, tx, Arc::new(|| {}));
        to.send(ToEngine::Configure(Box::new(Settings {
            provider: "ollama".into(),
            model: "qwen3.5:9b".into(),
            mode: "drive".into(),
            drive_consent: true,
            stt: "parakeet:v3".into(),
            memory: false,
            ..Settings::default()
        })))
        .unwrap();
        let start = Instant::now();
        // What it says until `over`, everything printed on the way.
        let until = |over: &dyn Fn(&FromEngine) -> bool| {
            let mut said = Vec::new();
            loop {
                let e = from
                    .recv_timeout(Duration::from_secs(60))
                    .expect("the engine went quiet");
                eprintln!("{:6.1} {e:?}", start.elapsed().as_secs_f64());
                let end = over(&e);
                match e {
                    FromEngine::Said(s) => said.push(s),
                    FromEngine::Consent { reply, .. } => _ = reply.send(true),
                    FromEngine::Ended(r) => panic!("listening ended: {r:?}"),
                    _ => {}
                }
                if end {
                    return said;
                }
            }
        };
        let listening = |e: &FromEngine| matches!(e, FromEngine::Listen { on: true, .. });
        let done = |e: &FromEngine| matches!(e, FromEngine::TaskEnded(_));
        to.send(ToEngine::ListenStart).unwrap();
        until(&listening);
        for question in ["Okay, do you see the screen right now?", "Which window is in front?"] {
            to.send(ToEngine::Ask(question.into())).unwrap();
            assert!(!until(&done).is_empty(), "no answer to {question:?}");
        }
        to.send(ToEngine::Ask(A_FAULT.into())).unwrap();
        assert!(until(&listening).iter().any(|s| s.contains("lost my thread")));
        to.send(ToEngine::Ask("What do you see on my screen?".into())).unwrap();
        assert!(!until(&done).is_empty(), "no answer after a fault");
    }

    #[test]
    fn listening_gets_over_a_fault_but_not_over_one_after_the_other() {
        let (mut faults, start) = (Faults::default(), Instant::now());
        let at = |s| start + Duration::from_secs(s);
        assert!(faults.go_on(at(0)) && faults.go_on(at(1)) && faults.go_on(at(2)));
        assert!(!faults.go_on(at(3)));
        assert!(faults.go_on(at(90)), "long after, it is a new one");
    }

    #[test]
    fn the_old_name_is_shown_only_where_it_is_a_folder() {
        for (said, shown) in [
            (
                "Freefall needs your OK, so Freefall waits.",
                "Apollo needs your OK, so Apollo waits.",
            ),
            (
                r"It is in C:\Users\me\Documents\Freefall\Notes.txt",
                r"It is in C:\Users\me\Documents\Freefall\Notes.txt",
            ),
            ("Nothing to change", "Nothing to change"),
        ] {
            assert_eq!(by_name(said), shown);
        }
    }
}
