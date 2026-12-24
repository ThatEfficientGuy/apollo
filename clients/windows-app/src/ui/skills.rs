//! Skills: what the model should know about this PC and its apps (the brain's
//! app notes, through `freefall notes --json`), and the memory of recent
//! requests (memory.rs). Notes under "Everywhere" reach the model in every
//! request; an app's notes when that app is shared, or when a request names
//! it ("in Blender, add a sphere").
use super::kit::{Feel, icons as i};
use super::*;
use crate::connect;
use crate::memory::Memory;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};

pub(super) const EVERYWHERE: &str = "Everywhere";
/// As the brain's app_notes.py: a note's length, and notes per app.
const MAX_NOTE_CHARS: usize = 200;
const MAX_NOTES: usize = 5;

#[derive(Default)]
struct Shared {
    notes: Vec<(String, Vec<String>)>,
    /// What it was taught, what it learned, what was said.
    known: connect::Known,
    loaded: bool,
    busy: bool,
    error: Option<String>,
}

#[derive(Default)]
pub(super) struct SkillsState {
    shared: Arc<Mutex<Shared>>,
    asked: bool,
    everywhere_draft: String,
    app_draft: String,
    note_draft: String,
    memory: Option<Memory>,
    lessons: Arc<Mutex<LessonList>>,
    refresh_lessons: bool,
    editing: Option<(i64, String)>,
    clear_lessons: bool,
}

/// Notes offered for what is on this PC. Each is the user's to add or not.
struct Suggestion {
    app: &'static str,
    why: &'static str,
    notes: &'static [&'static str],
}

const GLAZEWM_NOTES: &[&str] = &[
    "Windows are tiled by GlazeWM. Alt+Shift+N moves the focused window to workspace N. Alt+N only switches to workspace N.",
    "To move a window to a workspace, click inside that window first so it has focus, then press Alt+Shift+N once.",
];
const BLENDER_NOTES: &[&str] = &[
    "Add an object: hover over the 3D view, press Shift+A, then click Mesh, then UV Sphere (or Cube, Cylinder...).",
    "Delete the selected object: hover over the 3D view and press X, then click Delete. Select an object by clicking it first.",
    "Undo with Ctrl+Z. Menus are inside Blender's window: never use open for them.",
];

/// The programs and sites the brain has notes about (src/freefall/knowhow):
/// the headings of the very files it reads.
fn known_programs() -> Vec<&'static str> {
    const FILES: [&str; 2] = [
        include_str!("../../../../src/freefall/knowhow/programs.md"),
        include_str!("../../../../src/freefall/knowhow/web.md"),
    ];
    FILES
        .iter()
        .flat_map(|f| f.lines())
        .filter_map(|l| l.strip_prefix("# "))
        .map(str::trim)
        .collect()
}

fn suggestions() -> Vec<Suggestion> {
    let mut out = Vec::new();
    if glazewm_moves_with_alt_shift() {
        out.push(Suggestion {
            app: EVERYWHERE,
            why: "GlazeWM manages your windows",
            notes: GLAZEWM_NOTES,
        });
    }
    if start_menu_has("blender") {
        out.push(Suggestion {
            app: "Blender",
            why: "Blender is installed",
            notes: BLENDER_NOTES,
        });
    }
    out
}

/// GlazeWM's config binds Alt+Shift+<n> to `move --workspace` (its default).
fn glazewm_moves_with_alt_shift() -> bool {
    let Some(home) = std::env::var_os("USERPROFILE").map(PathBuf::from) else {
        return false;
    };
    std::fs::read_to_string(home.join(".glzr").join("glazewm").join("config.yaml"))
        .is_ok_and(|c| c.contains("move --workspace") && c.contains("alt+shift+1"))
}

/// A Start menu entry (shortcut or launcher link) named after `name`.
fn start_menu_has(name: &str) -> bool {
    let roots = [
        std::env::var_os("ProgramData").map(|p| PathBuf::from(p).join(r"Microsoft\Windows\Start Menu\Programs")),
        std::env::var_os("APPDATA").map(|p| PathBuf::from(p).join(r"Microsoft\Windows\Start Menu\Programs")),
    ];
    let mut dirs: Vec<PathBuf> = roots.into_iter().flatten().collect();
    let mut seen = 0;
    while let Some(dir) = dirs.pop() {
        let Ok(entries) = std::fs::read_dir(dir) else { continue };
        for e in entries.flatten() {
            seen += 1;
            if seen > 5000 {
                return false;
            }
            let path = e.path();
            if e.file_type().is_ok_and(|t| t.is_dir()) {
                dirs.push(path);
            } else if path
                .file_stem()
                .and_then(|s| s.to_str())
                .is_some_and(|s| s.to_lowercase().starts_with(name))
            {
                return true;
            }
        }
    }
    false
}

impl App {
    /// Run `freefall notes --json` with an optional change, off the UI thread.
    fn notes_job(&mut self, change: Vec<String>) {
        let Some(python) = engine::brain_python() else {
            self.skills_lock().error = Some("Cannot find Apollo's Python runtime.".into());
            return;
        };
        let (shared, ctx) = (self.skills.shared.clone(), self.ctx.clone());
        shared.lock().unwrap_or_else(|e| e.into_inner()).busy = true;
        std::thread::spawn(move || {
            let args: Vec<&str> = change.iter().map(String::as_str).collect();
            let result = connect::notes(&python, &args);
            // After a refused change the list is read again, as it is now.
            let listed = match &result {
                Ok(n) => Ok(n.clone()),
                Err(_) => connect::notes(&python, &[]),
            };
            let mut s = shared.lock().unwrap_or_else(|e| e.into_inner());
            s.busy = false;
            s.loaded = true;
            s.error = result.err();
            if let Ok(n) = listed {
                s.notes = n;
            }
            drop(s);
            ctx.request_repaint();
        });
    }

    /// Read what it knows by heart, after forgetting one request or every
    /// conversation.
    fn taught_job(&mut self, forget: Option<String>, conversations: bool) {
        let Some(python) = engine::brain_python() else { return };
        let (shared, ctx) = (self.skills.shared.clone(), self.ctx.clone());
        std::thread::spawn(move || {
            let result = connect::taught(&python, forget.as_deref(), conversations);
            let mut s = shared.lock().unwrap_or_else(|e| e.into_inner());
            match result {
                Ok(known) => s.known = known,
                Err(e) => s.error = Some(e),
            }
            drop(s);
            ctx.request_repaint();
        });
    }

    fn skills_lock(&self) -> std::sync::MutexGuard<'_, Shared> {
        self.skills.shared.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub(super) fn page_memory(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Memory", "");
        if !self.skills.asked {
            self.skills.asked = true;
            self.notes_job(Vec::new());
            self.taught_job(None, false);
            self.skills.refresh_lessons = true;
        }
        let (notes, loaded, busy, error) = {
            let s = self.skills_lock();
            (s.notes.clone(), s.loaded, s.busy, s.error.clone())
        };
        if let Some(e) = &error {
            card(ui, WARN, |ui| {
                ui.add(egui::Label::new(RichText::new(e)).wrap());
            });
        }
        let idle = !self.running && !self.listening && self.recording.is_none();
        let mut s = self.settings.clone();
        kit::sheet(ui, |ui| {
            kit::switch_row(
                ui,
                i::HEART,
                "Remember me",
                "What you like, and what you asked.",
                &mut s.memory,
            );
            ui.add_enabled_ui(s.memory && idle, |ui| {
                let line = if idle {
                    "I keep ways that worked, and suggest tips."
                } else {
                    "Turn listening off to change this."
                };
                kit::switch_row(ui, i::IDEA, "Learn from what works", line, &mut s.learning);
            });
        });
        if s != self.settings {
            self.apply(s);
        }

        // ------------------------------------------ what it knows of the user
        let memory = self.skills.recent().clone();
        let everywhere = notes
            .iter()
            .find(|(a, _)| a.eq_ignore_ascii_case(EVERYWHERE))
            .map(|(_, l)| l.clone())
            .unwrap_or_default();
        let can_edit = !self.running && self.recording.is_none();
        let mut forget = None;
        kit::sheet(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label(kit::title("What I know about you", 15.0));
                if busy {
                    busy_indicator(ui);
                }
            });
            ui.label(kit::quiet("Add a line, or say “remember that…”.").size(12.5));
            self.note_lines(ui, EVERYWHERE, &everywhere, busy);
            for (n, p) in memory.preferences.iter().enumerate() {
                if fact(ui, ("likes", n), &p.text, can_edit) {
                    forget = Some(n);
                }
            }
            if everywhere.len() < MAX_NOTES {
                kit::bar(ui, 40.0, |ui| {
                    let wide = ui.available_width() - 96.0;
                    ui.add(
                        kit::field(&mut self.skills.everywhere_draft, "My files are in D:\\Work.")
                            .char_limit(MAX_NOTE_CHARS)
                            .desired_width(wide),
                    );
                    let text = self.skills.everywhere_draft.trim().to_string();
                    ui.add_enabled_ui(!busy && !text.is_empty(), |ui| {
                        if kit::button(ui, None, "Add", Feel::Main).clicked() {
                            self.skills.everywhere_draft.clear();
                            self.notes_job(vec!["add".into(), EVERYWHERE.into(), text.clone()]);
                        }
                    });
                });
            }
        });
        if let Some(n) = forget {
            let mut m = Memory::load();
            if m != memory {
                self.skills.memory = Some(m);
                self.skills_lock().error = Some("This list just changed. Look again, then forget it.".into());
                return;
            }
            m.forget_preference(n);
            match m.save() {
                Ok(()) => self.skills.memory = Some(m),
                Err(e) => self.skills_lock().error = Some(format!("I could not forget it. {e}")),
            }
        }

        // ------------------------------------------------ what it knows already
        let programs = known_programs();
        kit::sheet(ui, |ui| {
            ui.label(kit::title("What I know already", 15.0));
            ui.add(
                egui::Label::new(
                    kit::quiet(format!(
                        "I read what is on your screen, so I can work any program. I also know the menus and shortcuts of these {}: {}.",
                        programs.len(),
                        programs.join(", ")
                    ))
                    .size(12.5),
                )
                .wrap(),
            );
        });

        // ------------------------------------------------- what it was taught
        let known = self.skills_lock().known.clone();
        let mut unlearn = None;
        kit::sheet(ui, |ui| {
            ui.label(kit::title("What you taught me", 15.0));
            ui.label(
                kit::quiet("Say “I'm going to teach you how to…”, or “when I say good night, close Discord”.")
                    .size(12.5),
            );
            for (n, (name, steps)) in known.taught.iter().enumerate() {
                let line = format!("{name}  ·  {}", steps.join(", "));
                if fact(ui, ("taught", n), &super::short(&line, 160), can_edit) {
                    unlearn = Some(name.clone());
                }
            }
        });
        if !known.learned.is_empty() {
            kit::sheet(ui, |ui| {
                ui.label(kit::title("What I learned by myself", 15.0));
                ui.label(
                    kit::quiet("Ways that worked. If one is wrong, say so right after, or forget it here.").size(12.5),
                );
                for (n, (name, steps)) in known.learned.iter().enumerate() {
                    let line = format!("{name}  ·  {}", steps.join(", "));
                    if fact(ui, ("learned", n), &super::short(&line, 160), can_edit) {
                        unlearn = Some(name.clone());
                    }
                }
            });
        }
        if unlearn.is_some() {
            self.taught_job(unlearn, false);
        }

        // ------------------------------------------------- what was said
        let mut forget_talks = false;
        kit::sheet(ui, |ui| {
            ui.label(kit::title("Our conversations", 15.0));
            let about = if known.conversations == 0 {
                "What we say is kept on this PC only, so that I can pick up where we left off.".to_string()
            } else {
                format!(
                    "{} things said are kept on this PC only, for up to four months. Not passwords, and not what I see on your screen.",
                    known.conversations
                )
            };
            ui.add(egui::Label::new(kit::quiet(about).size(12.5)).wrap());
            if known.conversations > 0 {
                ui.add_space(4.0);
                forget_talks = kit::button(ui, None, "Forget them", Feel::Plain).clicked();
            }
        });
        if forget_talks {
            self.taught_job(None, true);
        }

        // ------------------------------------------------------------ tips
        self.learning_ui(ui);

        // ---------------------------------------------------- suggestions
        if loaded {
            let offers: Vec<Suggestion> = suggestions()
                .into_iter()
                .filter(|s| {
                    let have = notes
                        .iter()
                        .find(|(a, _)| a.eq_ignore_ascii_case(s.app))
                        .map(|(_, l)| l.clone())
                        .unwrap_or_default();
                    s.notes.iter().any(|n| !have.iter().any(|h| h == n))
                })
                .collect();
            if !offers.is_empty() {
                kit::sheet(ui, |ui| {
                    ui.label(kit::title("Tips I can use here", 15.0));
                    for s in offers {
                        let line = format!("{} tips, ready to add.", s.notes.len());
                        let mut add = false;
                        kit::row(ui, i::IDEA, WARN, s.why, &line, |ui| {
                            ui.add_enabled_ui(!busy, |ui| {
                                add = kit::button(ui, None, "Add", Feel::Plain)
                                    .on_hover_text(s.notes.join("\n"))
                                    .clicked();
                            });
                        });
                        if add {
                            self.add_suggestion(&s, &notes);
                        }
                    }
                });
            }
        }

        // -------------------------------------------------------- one app
        kit::more(ui, "Notes about one app", |ui| {
            kit::sheet(ui, |ui| {
                ui.label(kit::quiet("I use them when you name that app.").size(12.5));
                for (app, lines) in notes.iter().filter(|(a, _)| !a.eq_ignore_ascii_case(EVERYWHERE)) {
                    ui.label(kit::title(app, 14.0));
                    self.note_lines(ui, app, lines, busy);
                }
                kit::bar(ui, 40.0, |ui| {
                    let wide = ui.available_width() - 250.0;
                    ui.add(
                        kit::field(&mut self.skills.app_draft, "Blender")
                            .char_limit(64)
                            .desired_width(130.0),
                    );
                    ui.add(
                        kit::field(&mut self.skills.note_draft, "Save with Ctrl+S.")
                            .char_limit(MAX_NOTE_CHARS)
                            .desired_width(wide),
                    );
                    let (app, text) = (
                        self.skills.app_draft.trim().to_string(),
                        self.skills.note_draft.trim().to_string(),
                    );
                    let ok = !busy && !app.is_empty() && !text.is_empty() && !app.eq_ignore_ascii_case(EVERYWHERE);
                    ui.add_enabled_ui(ok, |ui| {
                        if kit::button(ui, None, "Add", Feel::Main).clicked() {
                            self.skills.note_draft.clear();
                            self.notes_job(vec!["add".into(), app.clone(), text.clone()]);
                        }
                    });
                });
            });
        });
        if !memory.is_empty() {
            let id = egui::Id::new("forget-all");
            let sure = ui.data(|d| d.get_temp::<bool>(id)).unwrap_or(false);
            let mut clear = false;
            ui.add_enabled_ui(can_edit, |ui| {
                ui.horizontal(|ui| {
                    let words = if sure {
                        "Yes, forget everything"
                    } else {
                        "Forget everything…"
                    };
                    if kit::button(ui, Some(i::DELETE), words, Feel::Danger).clicked() {
                        clear = sure;
                        ui.data_mut(|d| d.insert_temp(id, !sure));
                    }
                    if sure && kit::button(ui, None, "Keep it", Feel::Plain).clicked() {
                        ui.data_mut(|d| d.insert_temp(id, false));
                    }
                });
            });
            if clear {
                self.taught_job(None, true); // what was said goes with it
                match Memory::clear() {
                    Ok(()) => self.skills.memory = Some(Memory::default()),
                    Err(e) => self.skills_lock().error = Some(format!("I could not clear it: {e}")),
                }
            }
        }
    }

    /// One app's notes, each with a cross that deletes that note only.
    fn note_lines(&mut self, ui: &mut egui::Ui, app: &str, lines: &[String], busy: bool) {
        let mut remove = None;
        for (n, line) in lines.iter().enumerate() {
            if fact(ui, (app, n), line, !busy) {
                remove = Some(n + 1);
            }
        }
        if let Some(n) = remove {
            self.notes_job(vec!["delete".into(), app.into(), n.to_string()]);
        }
    }

    /// Add a suggestion's missing notes, one brain call per note, in order.
    fn add_suggestion(&mut self, s: &Suggestion, notes: &[(String, Vec<String>)]) {
        let have: Vec<String> = notes
            .iter()
            .find(|(a, _)| a.eq_ignore_ascii_case(s.app))
            .map(|(_, l)| l.clone())
            .unwrap_or_default();
        let missing: Vec<String> = s
            .notes
            .iter()
            .filter(|n| !have.iter().any(|h| h == *n))
            .map(|n| n.to_string())
            .collect();
        let Some(python) = engine::brain_python() else {
            self.skills_lock().error = Some("Cannot find Apollo's Python runtime.".into());
            return;
        };
        let (shared, ctx, app) = (self.skills.shared.clone(), self.ctx.clone(), s.app.to_string());
        shared.lock().unwrap_or_else(|e| e.into_inner()).busy = true;
        std::thread::spawn(move || {
            let mut error = None;
            for n in &missing {
                if let Err(e) = connect::notes(&python, &["add", &app, n]) {
                    error = Some(e);
                    break;
                }
            }
            let listed = connect::notes(&python, &[]);
            let mut s = shared.lock().unwrap_or_else(|e| e.into_inner());
            s.busy = false;
            s.loaded = true;
            s.error = error;
            if let Ok(n) = listed {
                s.notes = n;
            }
            drop(s);
            ctx.request_repaint();
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_programs_it_knows_are_read_from_the_brains_own_files() {
        let known = super::known_programs();
        assert!(known.len() > 30, "{known:?}");
        for name in ["Steam", "Discord", "YouTube", "File Explorer"] {
            assert!(known.contains(&name), "{name}");
        }
    }

    #[test]
    fn suggested_notes_fit_the_brains_limits() {
        for notes in [GLAZEWM_NOTES, BLENDER_NOTES] {
            assert!(notes.len() <= MAX_NOTES);
            for n in notes {
                assert!(n.chars().count() <= MAX_NOTE_CHARS, "{n}");
            }
        }
    }
}

#[derive(Clone, serde::Deserialize)]
struct Lesson {
    id: i64,
    app: String,
    topic: String,
    body: String,
    state: String,
    successes: u32,
    uses: u32,
}
#[derive(Default, serde::Deserialize)]
#[serde(default)]
struct LessonList {
    rows: Vec<Lesson>,
    error: Option<String>,
    #[serde(skip)]
    busy: bool,
}

impl SkillsState {
    /// What Memory keeps, read once and again after each request.
    pub(super) fn recent(&mut self) -> &Memory {
        self.memory.get_or_insert_with(Memory::load)
    }

    #[cfg(test)]
    pub(super) fn for_pictures(memory: Memory) -> Self {
        SkillsState {
            memory: Some(memory),
            asked: true,
            shared: Arc::new(Mutex::new(Shared {
                loaded: true,
                notes: vec![("Everywhere".into(), vec!["My browser is Brave.".into()])],
                known: connect::Known {
                    taught: vec![("good night".into(), vec!["Close Discord".into(), "Close Brave".into()])],
                    learned: vec![(
                        "Turn on the night light".into(),
                        vec!["Open Settings".into(), "Click “Night light”".into()],
                    )],
                    conversations: 214,
                },
                ..Default::default()
            })),
            ..Default::default()
        }
    }

    pub(super) fn invalidate(&mut self) {
        self.asked = false; // something may have been taught
        self.memory = None;
        self.refresh_lessons = true;
    }
}

impl App {
    fn lessons_job(&mut self, change: serde_json::Value) {
        let Some(python) = engine::brain_python() else {
            self.skills_lock().error = Some("Cannot find Apollo's Python runtime.".into());
            return;
        };
        let shared = self.skills.lessons.clone();
        let ctx = self.ctx.clone();
        {
            let mut list = shared.lock().unwrap_or_else(|e| e.into_inner());
            if list.busy {
                return;
            }
            list.busy = true;
        }
        std::thread::spawn(move || {
            let result = connect::lessons(&python, &change).and_then(|s| {
                serde_json::from_str::<LessonList>(&s).map_err(|_| "Could not read the learning store.".to_string())
            });
            let mut list = shared.lock().unwrap_or_else(|e| e.into_inner());
            match result {
                Ok(next) if next.error.is_none() => *list = next,
                Ok(next) => list.error = next.error,
                Err(err) => list.error = Some(err),
            }
            list.busy = false;
            drop(list);
            ctx.request_repaint();
        });
    }

    /// Tips drawn from what worked: each waits for the user's yes.
    fn learning_ui(&mut self, ui: &mut egui::Ui) {
        use serde_json::json;
        if !self.settings.memory {
            return;
        }
        let (rows, busy, error) = {
            let data = self.skills.lessons.lock().unwrap_or_else(|e| e.into_inner());
            (data.rows.clone(), data.busy, data.error.clone())
        };
        if self.skills.refresh_lessons && !busy {
            self.skills.refresh_lessons = false;
            self.lessons_job(json!({}));
        }
        if rows.is_empty() && error.is_none() {
            return;
        }
        let mut change = None;
        kit::sheet(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label(kit::title("What I learned", 15.0));
                if busy {
                    busy_indicator(ui);
                }
            });
            if let Some(err) = &error {
                ui.colored_label(WARN, err);
            }
            for row in &rows {
                ui.push_id(row.id, |ui| {
                    if let Some((_, draft)) = self.skills.editing.as_mut().filter(|(id, _)| *id == row.id) {
                        ui.add(
                            egui::TextEdit::multiline(draft)
                                .margin(Margin::symmetric(12, 8))
                                .desired_rows(2)
                                .desired_width(f32::INFINITY)
                                .char_limit(320),
                        );
                        let mut close = false;
                        ui.horizontal(|ui| {
                            ui.add_enabled_ui(!draft.trim().is_empty(), |ui| {
                                if kit::button(ui, Some(i::CHECK), "Save", Feel::Main).clicked() {
                                    change = Some(json!({"op":"approve","id":row.id,"body":draft.trim()}));
                                    close = true;
                                }
                            });
                            close |= kit::button(ui, None, "Cancel", Feel::Plain).clicked();
                        });
                        if close {
                            self.skills.editing = None;
                        }
                        return;
                    }
                    let active = row.state == "active";
                    let (glyph, color) = match row.state.as_str() {
                        "active" => (i::CHECK, OK),
                        "paused" => (i::TIMER, kit::FAINT),
                        _ => (i::IDEA, WARN),
                    };
                    let used = match row.uses {
                        0 => String::new(),
                        n => format!(" · used {n} times, {} worked", row.successes),
                    };
                    let line = format!("{} · {}{used}", row.app, row.topic);
                    kit::row(ui, glyph, color, &row.body, &line, |ui| {
                        let mut small = |glyph, tip: &str| {
                            kit::sized_button(ui, Some(glyph), "", Feel::Plain, 0.0, 30.0)
                                .on_hover_text(tip)
                                .clicked()
                        };
                        if small(i::DELETE, "Forget it") {
                            change = Some(json!({"op":"forget","id":row.id}));
                        }
                        if small(i::PENCIL, "Change it") {
                            self.skills.editing = Some((row.id, row.body.clone()));
                        }
                        if active && small(i::WARNING, "It did not work") {
                            change = Some(json!({"op":"failed","id":row.id}));
                        }
                        let (words, op, feel) = if active {
                            ("Pause", "pause", Feel::Plain)
                        } else {
                            ("Use it", "approve", Feel::Main)
                        };
                        if kit::sized_button(ui, None, words, feel, 0.0, 30.0).clicked() {
                            change = Some(json!({"op":op,"id":row.id}));
                        }
                    });
                });
            }
            if rows.len() > 1 {
                ui.horizontal(|ui| {
                    if self.skills.clear_lessons {
                        if kit::sized_button(ui, Some(i::DELETE), "Yes, forget them all", Feel::Danger, 0.0, 30.0)
                            .clicked()
                        {
                            change = Some(json!({"op":"clear"}));
                            self.skills.clear_lessons = false;
                            self.skills.editing = None;
                        }
                        if kit::sized_button(ui, None, "Keep them", Feel::Plain, 0.0, 30.0).clicked() {
                            self.skills.clear_lessons = false;
                        }
                    } else if kit::sized_button(ui, None, "Forget them all…", Feel::Plain, 0.0, 30.0).clicked() {
                        self.skills.clear_lessons = true;
                    }
                });
            }
        });
        if let Some(edit) = change {
            self.lessons_job(edit);
        }
    }
}

/// One thing it knows, with a cross that forgets it. True when pressed.
fn fact(ui: &mut egui::Ui, id: impl std::hash::Hash, text: &str, enabled: bool) -> bool {
    let wide = ui.available_width();
    let words = ui
        .painter()
        .layout(text.to_string(), FontId::proportional(13.5), INK, wide - 66.0);
    let high = (words.size().y + 16.0).max(36.0);
    let (rect, _) = ui.allocate_exact_size(Vec2::new(wide, high), egui::Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(12), SURFACE);
    let at = Pos2::new(rect.left() + 14.0, rect.center().y - words.size().y / 2.0);
    ui.painter().galley(at, words, INK);
    let place = egui::Rect::from_center_size(rect.right_center() - Vec2::new(22.0, 0.0), Vec2::splat(28.0));
    let builder = egui::UiBuilder::new().max_rect(place).id_salt(id);
    ui.scope_builder(builder, |ui| {
        ui.add_enabled_ui(enabled, |ui| {
            kit::sized_button(ui, Some(i::CROSS), "", Feel::Plain, 0.0, 28.0)
                .on_hover_text("Forget this")
                .clicked()
        })
        .inner
    })
    .inner
}
