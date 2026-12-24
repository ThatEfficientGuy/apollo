//! "What should I install?": the brains and the ears, ticked in one list, then
//! fetched one after the other while the user goes on. The first run opens it;
//! Settings opens it again to add something.
//!
//! Every download is checked: speech models by their pinned SHA-256 (the
//! brain's own installer), brains by Ollama, Ollama's setup by the fingerprint
//! its GitHub release gives.

use std::path::PathBuf;
use std::sync::{Arc, Mutex};

use super::kit::{Feel, icons as i};
use super::*;
use crate::connect::{self, Server};
use crate::update;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Part {
    Ears,
    Brain,
}

/// Something that can be ticked.
pub(super) struct Offer {
    pub part: Part,
    /// The Ollama model, or the brain's speech spec.
    pub spec: &'static str,
    pub name: &'static str,
    pub about: &'static str,
    pub bytes: u64,
}

const GB: u64 = 1_000_000_000;
const MB: u64 = 1_000_000;

/// The first of each kind is the one Apollo recommends.
pub(super) const OFFERS: [Offer; 6] = [
    Offer {
        part: Part::Brain,
        spec: connect::RECOMMENDED_LOCAL,
        name: "Qwen 3.5 9B",
        about: "The best of all I was tested with. Needs a graphics card with 10 GB.",
        bytes: 6_600 * MB,
    },
    Offer {
        part: Part::Brain,
        spec: "qwen3.5:4b",
        name: "Qwen 3.5 4B",
        about: "Lighter and quicker, for smaller graphics cards. Makes more mistakes.",
        bytes: 3_400 * MB,
    },
    Offer {
        part: Part::Brain,
        spec: "qwen3.5:27b",
        name: "Qwen 3.5 27B",
        about: "For a card with 24 GB. I was not tested with it yet.",
        bytes: 17 * GB,
    },
    Offer {
        part: Part::Ears,
        spec: "parakeet:v3",
        name: "Parakeet",
        about: "The fastest, and it understands 25 European languages.",
        bytes: 660 * MB,
    },
    Offer {
        part: Part::Ears,
        spec: "whisper:small",
        name: "Whisper Small",
        about: "Small. With Parakeet it checks the names of your apps.",
        bytes: 250 * MB,
    },
    Offer {
        part: Part::Ears,
        spec: "whisper:turbo",
        name: "Whisper Turbo",
        about: "The most exact, a little slower. Knows about 100 languages.",
        bytes: 1_090 * MB,
    },
];
/// Ollama's own setup.
const OLLAMA_BYTES: u64 = 2_110 * MB;

#[derive(Debug, Clone, PartialEq)]
pub(super) enum Stage {
    Waiting,
    /// What it is doing, and how far (0 to 1) when it says so.
    Now(String, Option<f32>),
    Done,
    Failed(String),
}

#[derive(Default)]
struct Job {
    /// What is on this PC already: specs, and "ollama".
    here: Vec<String>,
    looked: bool,
    items: Vec<(String, Stage)>,
    /// Finished and not put to use yet.
    fresh: Vec<String>,
}

pub(super) struct Setup {
    ticked: [bool; OFFERS.len()],
    touched: bool,
    looking: bool,
    /// The first tick of each kind when Install was pressed: what to use.
    chosen: Vec<&'static str>,
    job: Arc<Mutex<Job>>,
}

impl Default for Setup {
    fn default() -> Self {
        Setup {
            ticked: OFFERS.map(|o| [connect::RECOMMENDED_LOCAL, "parakeet:v3"].contains(&o.spec)),
            touched: false,
            looking: false,
            chosen: Vec::new(),
            job: Default::default(),
        }
    }
}

/// What is ticked before the user touches it: the recommended ones. On a card
/// too small for the big brain, the lighter one.
fn first_ticks(graphics: Option<u64>) -> [bool; OFFERS.len()] {
    let brain = connect::recommended_for(graphics).0;
    OFFERS.map(|o| o.spec == brain || o.spec == "parakeet:v3")
}

/// The steps for what is ticked, in the order they are fetched: the ears
/// first (small, and useful at once), then what the brain needs, then brains.
fn steps(ticked: &[bool], here: &[String]) -> Vec<String> {
    let wanted = |part: Part| {
        OFFERS
            .iter()
            .zip(ticked)
            .filter(move |(o, t)| o.part == part && **t && !here.iter().any(|h| h == o.spec))
            .map(|(o, _)| o.spec.to_string())
    };
    let mut all: Vec<String> = wanted(Part::Ears).collect();
    let brains: Vec<String> = wanted(Part::Brain).collect();
    if !brains.is_empty() && !here.iter().any(|h| h == "ollama") {
        all.push("ollama".into());
    }
    all.extend(brains);
    all
}

fn bytes_of(step: &str) -> u64 {
    OFFERS.iter().find(|o| o.spec == step).map_or(OLLAMA_BYTES, |o| o.bytes)
}

fn name_of(step: &str) -> &'static str {
    OFFERS.iter().find(|o| o.spec == step).map_or("Ollama", |o| o.name)
}

/// "Downloading 43% of 6.6 GB" and "progress 0.43" are both 0.43.
fn share(line: &str) -> Option<f32> {
    if let Some(n) = line.strip_prefix("progress ") {
        return n.trim().parse().ok();
    }
    let (before, _) = line.split_once('%')?;
    let n = before.rsplit(|c: char| !c.is_ascii_digit()).next()?;
    n.parse::<f32>().ok().map(|n| n / 100.0)
}

fn lock(job: &Mutex<Job>) -> std::sync::MutexGuard<'_, Job> {
    job.lock().unwrap_or_else(|e| e.into_inner())
}

/// The speech models on this PC, by the brain's own word.
fn ears_here(python: Option<PathBuf>) -> Vec<String> {
    let text = python.and_then(|p| connect::speech_status(&p).ok()).unwrap_or_default();
    text.lines()
        .filter_map(|l| l.strip_suffix(" ready"))
        .map(str::to_string)
        .collect()
}

fn fetch(step: &str, mut say: impl FnMut(String)) -> Result<(), String> {
    match OFFERS.iter().find(|o| o.spec == step).map(|o| o.part) {
        Some(Part::Ears) => {
            let python = engine::brain_python().ok_or("Apollo's brain isn't installed")?;
            engine::run_download(&python, step, say)
        }
        Some(Part::Brain) => {
            awake(&mut say)?;
            connect::pull_ollama(connect::OLLAMA_URL, step, say)
        }
        None => {
            install_ollama(&mut say)?;
            awake(&mut say)
        }
    }
}

/// Ollama answers, started if it has to be.
fn awake(say: &mut impl FnMut(String)) -> Result<(), String> {
    for n in 0..60 {
        match connect::ollama(connect::OLLAMA_URL) {
            Server::Running(_) => return Ok(()),
            Server::Stopped if n == 0 => {
                say("Starting Ollama".into());
                connect::start_ollama()?;
            }
            Server::NotInstalled if n > 5 => return Err("Ollama is not installed".into()),
            _ => {}
        }
        std::thread::sleep(Duration::from_secs(1));
    }
    Err("Ollama does not answer".into())
}

fn install_ollama(say: &mut impl FnMut(String)) -> Result<(), String> {
    let release = update::latest("ollama/ollama", |n| n == "OllamaSetup.exe")?.ok_or("Ollama's setup was not found")?;
    let dir = std::env::temp_dir().join("Apollo-setup");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let exe = dir.join("OllamaSetup.exe");
    let mut shown = u64::MAX;
    update::fetch(&release.file, &exe, |got, all| {
        let percent = got * 100 / all.max(1);
        if percent != shown {
            shown = percent;
            say(connect::pull_line("", Some(got), Some(all)));
        }
    })?;
    say("Installing Ollama".into());
    // Its own setup, for this user only: it asks nothing and needs no rights.
    let status = std::process::Command::new(&exe)
        .args(["/SILENT", "/NORESTART"])
        .status();
    let _ = std::fs::remove_file(&exe);
    match status {
        Ok(s) if s.success() => Ok(()),
        Ok(s) => Err(format!("Ollama's setup ended with {}", s.code().unwrap_or(-1))),
        Err(e) => Err(format!("Ollama's setup did not start: {e}")),
    }
}

/// A line with a box to tick.
fn tick_row(ui: &mut egui::Ui, on: bool, name: &str, about: &str, tag: Option<(&str, Color32)>, right: &str) -> bool {
    let back = ui.painter().add(egui::Shape::Noop);
    let id = ui.id().with(("tick", name));
    let r = egui::Frame::NONE
        .inner_margin(Margin::symmetric(12, 6))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.spacing_mut().interact_size.y = 16.0;
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::splat(20.0), egui::Sense::hover());
                let k = kit::glide(ui.ctx(), id, if on { 1.0 } else { 0.0 }, 0.2);
                let p = ui.painter();
                let round = CornerRadius::same(6);
                p.rect_filled(r, round, kit::blend(Color32::WHITE, ACCENT_LIGHT, k));
                let edge = kit::blend(Color32::from_rgb(178, 196, 210), ACCENT_LIGHT, k);
                p.rect_stroke(r, round, Stroke::new(1.6_f32, edge), egui::StrokeKind::Inside);
                if k > 0.0 {
                    kit::icon(p, r.center(), i::CHECK, 12.0, Color32::WHITE.gamma_multiply(k));
                }
                ui.add_space(4.0);
                let side = 74.0;
                ui.vertical(|ui| {
                    ui.set_width((ui.available_width() - side).max(120.0));
                    ui.spacing_mut().item_spacing.y = 2.0;
                    ui.horizontal(|ui| {
                        ui.label(kit::title(name, 14.0));
                        if let Some((word, color)) = tag {
                            let text = RichText::new(word).color(color).size(11.5).strong();
                            egui::Frame::NONE
                                .fill(color.gamma_multiply(0.13))
                                .corner_radius(9)
                                .inner_margin(Margin::symmetric(8, 1))
                                .show(ui, |ui| ui.label(text));
                        }
                    });
                    ui.add(egui::Label::new(RichText::new(about).color(MUTED).size(12.5)).wrap());
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new(right).color(MUTED).size(12.5));
                });
            });
        })
        .response
        .interact(egui::Sense::click())
        .on_hover_cursor(egui::CursorIcon::PointingHand);
    r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::Checkbox, true, on, name));
    let warm = kit::glide(ui.ctx(), r.id.with("warm"), if r.hovered() { 1.0 } else { 0.0 }, 0.16);
    let fill = if on { SKY } else { SKY.gamma_multiply(0.6 * warm) };
    ui.painter().set(
        back,
        egui::epaint::RectShape::filled(r.rect, CornerRadius::same(12), fill),
    );
    r.clicked()
}

fn progress_bar(ui: &mut egui::Ui, id: egui::Id, share: Option<f32>) {
    let (r, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 6.0), egui::Sense::hover());
    let round = CornerRadius::same(3);
    ui.painter().rect_filled(r, round, Color32::from_rgb(224, 235, 243));
    let k = kit::glide(ui.ctx(), id, share.unwrap_or(0.0).clamp(0.0, 1.0), 0.3);
    let full = egui::Rect::from_min_size(r.min, Vec2::new(r.width() * k, r.height()));
    ui.painter().rect_filled(full, round, ACCENT_LIGHT);
}

impl Setup {
    #[cfg(test)]
    pub fn for_pictures(items: Vec<(&str, Stage)>, here: &[&str]) -> Self {
        let s = Setup {
            looking: true,
            ..Setup::default()
        };
        {
            let mut j = lock(&s.job);
            j.looked = true;
            j.here = here.iter().map(|h| h.to_string()).collect();
            j.items = items.into_iter().map(|(n, s)| (n.to_string(), s)).collect();
        }
        s
    }

    /// Something is still being fetched.
    pub fn busy(&self) -> bool {
        lock(&self.job)
            .items
            .iter()
            .any(|(_, s)| matches!(s, Stage::Waiting | Stage::Now(..)))
    }

    /// How many bytes Install would fetch now.
    pub fn to_fetch(&self) -> u64 {
        let j = lock(&self.job);
        steps(&self.ticked, &j.here).iter().map(|s| bytes_of(s)).sum()
    }
}

impl App {
    /// Look once at what is here already.
    fn setup_look(&mut self) {
        if std::mem::replace(&mut self.setup.looking, true) {
            return;
        }
        let (job, ctx) = (self.setup.job.clone(), self.ctx.clone());
        std::thread::spawn(move || {
            let mut here = ears_here(engine::brain_python());
            match connect::ollama(connect::OLLAMA_URL) {
                Server::NotInstalled => {}
                Server::Running(models) => {
                    here.push("ollama".into());
                    here.extend(models.into_iter().map(|m| m.name));
                }
                _ => here.push("ollama".into()),
            }
            let mut j = lock(&job);
            j.here = here;
            j.looked = true;
            drop(j);
            ctx.request_repaint();
        });
    }

    /// The list, for the first run and for Settings.
    pub(super) fn setup_body(&mut self, ui: &mut egui::Ui) {
        self.setup_look();
        let graphics = freefall_windows::win::graphics::memory();
        let (here, looked) = {
            let j = lock(&self.setup.job);
            (j.here.clone(), j.looked)
        };
        let busy = self.setup.busy();
        if looked && !self.setup.touched && !busy {
            // What is here already counts as chosen; a brain that is here needs
            // no second one.
            let mut first = first_ticks(graphics);
            for part in [Part::Brain, Part::Ears] {
                let mine = |o: &Offer| o.part == part && here.iter().any(|h| h == o.spec);
                if OFFERS.iter().any(mine) {
                    for (t, o) in first.iter_mut().zip(&OFFERS).filter(|(_, o)| o.part == part) {
                        *t = mine(o);
                    }
                }
            }
            self.setup.ticked = first;
        }
        for (part, head, line) in [
            (
                Part::Brain,
                "Brain",
                "It understands you and sees your screen. It runs on this PC, for free.",
            ),
            (
                Part::Ears,
                "Ears",
                "They turn your voice into words. Your voice never leaves this PC.",
            ),
        ] {
            kit::sheet(ui, |ui| {
                ui.spacing_mut().item_spacing.y = 3.0;
                ui.label(kit::title(head, 15.5));
                ui.label(kit::quiet(line).size(12.5));
                ui.add_space(2.0);
                for (n, o) in OFFERS.iter().enumerate().filter(|(_, o)| o.part == part) {
                    let is_here = here.iter().any(|h| h == o.spec);
                    let small = graphics.is_some_and(|g| g < 10 * GB);
                    let best = OFFERS.iter().find(|x| x.part == part).is_some_and(|x| x.spec == o.spec);
                    let tag = if is_here {
                        Some(("Already here", OK))
                    } else if best {
                        Some(("Recommended", ACCENT))
                    } else if part == Part::Brain && small && o.spec == "qwen3.5:4b" {
                        Some(("Fits your graphics card", OK))
                    } else {
                        None
                    };
                    let size = connect::size(o.bytes);
                    if tick_row(
                        ui,
                        self.setup.ticked[n],
                        o.name,
                        o.about,
                        tag,
                        if is_here { "" } else { &size },
                    ) && !busy
                        && !is_here
                    {
                        self.setup.ticked[n] ^= true;
                        self.setup.touched = true;
                    }
                }
            });
        }
        let todo = steps(&self.setup.ticked, &here);
        let need: u64 = todo.iter().map(|s| bytes_of(s)).sum();
        let free = winutil::free_space();
        kit::sheet(ui, |ui| {
            let short = free.is_some_and(|f| f < need + 2 * GB);
            let head = match (looked, need) {
                (false, _) => "Looking at what is here already…".to_string(),
                (_, 0) => "Nothing to download".to_string(),
                _ => format!("{} to download, once", connect::size(need)),
            };
            let mut line = String::new();
            if todo.iter().any(|t| t == "ollama") {
                line.push_str("With Ollama, the free program that runs the brain. ");
            }
            if let Some(f) = free {
                line.push_str(&format!("Your disk has {} free.", connect::size(f)));
            }
            if short {
                line.push_str(" That is not enough.");
            }
            kit::row(
                ui,
                i::DOWN,
                if short { DANGER } else { ACCENT_LIGHT },
                &head,
                &line,
                |_| {},
            );
        });
    }

    /// Install what is ticked. False: there is nothing to fetch.
    pub(super) fn setup_start(&mut self) -> bool {
        if self.setup.busy() {
            return true;
        }
        self.setup.chosen = [Part::Ears, Part::Brain]
            .into_iter()
            .filter_map(|p| {
                let mut mine = OFFERS.iter().zip(self.setup.ticked).filter(|(o, t)| o.part == p && *t);
                mine.next().map(|(o, _)| o.spec)
            })
            .collect();
        let todo = {
            let mut j = lock(&self.setup.job);
            let todo = steps(&self.setup.ticked, &j.here);
            // Chosen and here already: in use at once, unless the user has
            // chosen something else before.
            let free = |c: &str| {
                if OFFERS.iter().any(|o| o.spec == c && o.part == Part::Brain) {
                    self.settings.provider == "fake"
                } else {
                    self.settings.stt.is_empty()
                }
            };
            let ready = self
                .setup
                .chosen
                .iter()
                .filter(|c| free(c) && j.here.iter().any(|h| h == *c));
            let ready: Vec<String> = ready.map(|c| c.to_string()).collect();
            j.fresh.extend(ready);
            j.items = todo.iter().map(|t| (t.clone(), Stage::Waiting)).collect();
            todo
        };
        if todo.is_empty() {
            return false;
        }
        let (job, ctx) = (self.setup.job.clone(), self.ctx.clone());
        std::thread::spawn(move || {
            let mut no_ollama = None;
            for (n, step) in todo.iter().enumerate() {
                let set = |s: Stage| {
                    lock(&job).items[n].1 = s;
                    ctx.request_repaint();
                };
                let brain = OFFERS.iter().any(|o| o.spec == *step && o.part == Part::Brain);
                if let (true, Some(e)) = (brain, &no_ollama) {
                    set(Stage::Failed(format!("It needs Ollama: {e}")));
                    continue;
                }
                set(Stage::Now("Starting".into(), None));
                let r = fetch(step, |line| {
                    let how_far = share(&line);
                    let line = if line.starts_with("progress ") {
                        "Downloading".into()
                    } else {
                        line
                    };
                    set(Stage::Now(line, how_far));
                });
                match r {
                    Ok(()) => {
                        let mut j = lock(&job);
                        j.items[n].1 = Stage::Done;
                        j.here.push(step.clone());
                        j.fresh.push(step.clone());
                        drop(j);
                        ctx.request_repaint();
                    }
                    Err(e) => {
                        if step == "ollama" {
                            no_ollama = Some(e.clone());
                        }
                        set(Stage::Failed(e));
                    }
                }
            }
        });
        true
    }

    /// Every frame: what has arrived is put to use, the user's first choice
    /// before any other.
    pub(super) fn setup_poll(&mut self) {
        let fresh = std::mem::take(&mut lock(&self.setup.job).fresh);
        if fresh.is_empty() {
            return;
        }
        let mut s = self.settings.clone();
        for spec in &fresh {
            let Some(o) = OFFERS.iter().find(|o| o.spec == spec) else {
                continue;
            };
            let first = self.setup.chosen.contains(&o.spec);
            match o.part {
                Part::Ears if first || s.stt.is_empty() => s.stt = o.spec.into(),
                Part::Brain if first || s.provider == "fake" => {
                    s.provider = "ollama".into();
                    s.model = o.spec.into();
                    s.base_url = String::new();
                }
                _ => {}
            }
        }
        self.log_line(&format!("setup: here now {}", fresh.join(", ")));
        // Another speech model helps the one in use: the brain loads it when
        // it starts, so it is started again either way.
        self.apply(s);
        self.scan_again();
    }

    /// What is being fetched, on whatever page the user is.
    pub(super) fn setup_strip(&mut self, ui: &mut egui::Ui) {
        let items = lock(&self.setup.job).items.clone();
        if items.is_empty() || items.iter().all(|(_, s)| *s == Stage::Done) {
            return;
        }
        let mut again = false;
        kit::sheet(ui, |ui| {
            for (step, stage) in &items {
                let (glyph, color, line, share) = match stage {
                    Stage::Waiting => (i::CLOCK, kit::FAINT, "Next".to_string(), None),
                    Stage::Now(line, share) => (i::DOWN, ACCENT_LIGHT, line.clone(), Some(*share)),
                    Stage::Done => (i::CHECK, OK, "Ready".to_string(), None),
                    Stage::Failed(e) => (i::WARNING, DANGER, e.clone(), None),
                };
                kit::row(ui, glyph, color, name_of(step), &line, |ui| {
                    if matches!(stage, Stage::Failed(_)) {
                        again |= kit::sized_button(ui, None, "Try again", Feel::Plain, 0.0, 30.0).clicked();
                    } else if let Some(None) = share {
                        busy_indicator(ui);
                    }
                });
                if let Some(Some(k)) = share {
                    progress_bar(ui, egui::Id::new(("setup-bar", step)), Some(k));
                    ui.add_space(4.0);
                }
            }
        });
        if again && !self.setup.busy() {
            self.setup_start();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ticks(specs: &[&str]) -> Vec<bool> {
        OFFERS.iter().map(|o| specs.contains(&o.spec)).collect()
    }

    #[test]
    fn the_recommended_ones_are_ticked_first() {
        let chosen = |g| -> Vec<&str> {
            let on = first_ticks(g);
            OFFERS.iter().zip(on).filter(|(_, t)| *t).map(|(o, _)| o.spec).collect()
        };
        assert_eq!(chosen(Some(11 * GB)), ["qwen3.5:9b", "parakeet:v3"]);
        assert_eq!(
            chosen(Some(6 * GB)),
            ["qwen3.5:4b", "parakeet:v3"],
            "too small for the big one"
        );
        for part in [Part::Brain, Part::Ears] {
            let best = OFFERS.iter().find(|o| o.part == part).unwrap().spec;
            assert!(["qwen3.5:9b", "parakeet:v3"].contains(&best));
        }
    }

    #[test]
    fn ears_come_first_and_ollama_before_the_brains() {
        let all: Vec<&str> = OFFERS.iter().map(|o| o.spec).collect();
        let order = steps(&ticks(&all), &[]);
        assert_eq!(order[..4], ["parakeet:v3", "whisper:small", "whisper:turbo", "ollama"]);
        assert_eq!(order.len(), 7);
        let here = ["ollama".to_string(), "qwen3.5:9b".into()];
        assert_eq!(steps(&ticks(&["qwen3.5:9b", "parakeet:v3"]), &here), ["parakeet:v3"]);
        assert!(
            steps(&ticks(&["parakeet:v3"]), &[]) == ["parakeet:v3"],
            "no brain, no Ollama"
        );
        assert!(steps(&ticks(&[]), &[]).is_empty());
    }

    fn app_with(provider: &str, stt: &str, here: &[&str]) -> App {
        let settings = Settings {
            provider: provider.into(),
            stt: stt.into(),
            ..Settings::default()
        };
        let mut app = App::with(
            egui::Context::default(),
            settings,
            channel().0,
            channel().1,
            channel().1,
            false,
        );
        app.setup = Setup::for_pictures(Vec::new(), here);
        app
    }

    #[test]
    fn what_is_here_already_is_used_only_when_nothing_was_chosen() {
        let here = ["ollama", "qwen3.5:9b", "parakeet:v3"];
        let mut new = app_with("fake", "", &here);
        assert!(!new.setup_start(), "nothing to fetch");
        assert_eq!(lock(&new.setup.job).fresh, ["parakeet:v3", "qwen3.5:9b"]);
        let mut old = app_with("openai", "whisper:turbo", &here);
        assert!(!old.setup_start());
        assert!(lock(&old.setup.job).fresh.is_empty(), "their own choice stays");
    }

    #[test]
    fn progress_is_read_from_both_kinds_of_lines() {
        assert_eq!(share("progress 0.42"), Some(0.42));
        assert_eq!(share("Downloading 43% of 6.6 GB"), Some(0.43));
        assert_eq!(share("pulling manifest"), None);
    }

    #[test]
    fn every_offered_speech_model_is_one_the_app_can_use() {
        for o in OFFERS.iter().filter(|o| o.part == Part::Ears) {
            assert!(crate::settings::SPEECH.iter().any(|(_, s)| *s == o.spec), "{}", o.spec);
        }
        assert_eq!(name_of("ollama"), "Ollama");
    }
}
