//! The main window. Four places: Home (the cloud, and what it is doing),
//! Activity (what it did and heard), Ideas (things to ask) and Settings, whose
//! pages open from cards. Its parts are in kit.rs; the Models page is in
//! models.rs, Memory in skills.rs, the first run in wizard.rs.

use freefall_client_core::protocol::Mode;

use super::kit::{Feel, Tile, icons as i};
use super::*;
use crate::settings::{ASK_KEYS, Kind, SPEECH, TALK_KEYS, mode_help, speech_is_local};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Page {
    Home,
    History,
    Skills,
    Settings,
    Models,
    Voice,
    Safety,
    Memory,
    Identity,
    Shortcuts,
    Privacy,
    About,
}

impl Page {
    /// From `--open <page>`; `models:local`, `models:api` or `models:plan`
    /// also picks the Models tab.
    pub fn from_arg(name: &str) -> Option<Page> {
        let page = name.split(':').next().unwrap_or_default().trim();
        Page::ALL
            .into_iter()
            .find(|p| format!("{p:?}").eq_ignore_ascii_case(page))
    }

    pub const ALL: [Page; 12] = [
        Page::Home,
        Page::History,
        Page::Skills,
        Page::Settings,
        Page::Voice,
        Page::Models,
        Page::Safety,
        Page::Memory,
        Page::Identity,
        Page::Shortcuts,
        Page::Privacy,
        Page::About,
    ];

    /// The places in the sidebar.
    const PLACES: [Page; 4] = [Page::Home, Page::History, Page::Skills, Page::Settings];

    /// The place a page belongs to.
    fn place(self) -> Page {
        if Page::PLACES.contains(&self) {
            self
        } else {
            Page::Settings
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Page::Home => "Home",
            Page::History => "Activity",
            Page::Skills => "Ideas",
            Page::Settings => "Settings",
            Page::Models => "Brain",
            Page::Voice => "Voice",
            Page::Safety => "Permissions",
            Page::Memory => "Memory",
            Page::Identity => "Personality",
            Page::Shortcuts => "Shortcuts",
            Page::Privacy => "Privacy",
            Page::About => "About",
        }
    }

    fn glyph(self) -> char {
        match self {
            Page::Home => i::HOME,
            Page::History => i::CLOCK,
            Page::Skills => i::IDEA,
            Page::Settings => i::GEAR,
            Page::Models => i::CHIP,
            Page::Voice => i::MIC,
            Page::Safety => i::SHIELD,
            Page::Memory => i::HEART,
            Page::Identity => i::PERSON,
            Page::Shortcuts => i::KEYBOARD,
            Page::Privacy => i::LOCK,
            Page::About => i::INFO,
        }
    }
}

pub(super) const WINDOW_SIZE: [f32; 2] = [900.0, 660.0];
const SIDEBAR: f32 = 176.0;

/// Things to ask, on Home and under Ideas. Each works as written.
pub(super) const IDEAS: [(&str, char, [&str; 4]); 9] = [
    (
        "Open and close",
        i::APPS,
        [
            "Open YouTube",
            "Open my downloads",
            "Close Notepad",
            "Close everything except Discord",
        ],
    ),
    (
        "Write",
        i::PENCIL,
        [
            "Write a short story in Notepad",
            "Translate this in French",
            "Fix the spelling",
            "Make this text shorter",
        ],
    ),
    (
        "Find and learn",
        i::GLOBE,
        [
            "What is the capital of Japan?",
            "Search for a pasta recipe",
            "How many miles is 10 km?",
            "Search YouTube for piano music",
        ],
    ),
    (
        "Sound and music",
        i::MUSIC,
        [
            "Turn the volume down",
            "Pause the music",
            "What song is playing?",
            "Mute",
        ],
    ),
    (
        "Time",
        i::TIMER,
        [
            "Set a timer for 10 minutes",
            "Remind me to drink water in 1 hour",
            "What time is it?",
            "What day is it tomorrow?",
        ],
    ),
    (
        "Remember",
        i::HEART,
        [
            "Take a note: call the dentist",
            "Add milk to my shopping list",
            "What's on my shopping list?",
            "Remind me tomorrow at 9 to call mom",
        ],
    ),
    (
        "This computer",
        i::WINDOW,
        [
            "Take a screenshot",
            "Why is my computer slow?",
            "Open the display settings",
            "Lock the computer",
        ],
    ),
    (
        "Teach me",
        i::IDEA,
        [
            "I'm going to teach you how to mute Discord",
            "When I say good night, close Discord and Brave",
            "Every day at 9 open Spotify",
            "Remember these windows as work",
        ],
    ),
    (
        "Between us",
        i::CHAT,
        [
            "Do you see my screen?",
            "What did I just ask you?",
            "Remember that I use Brave",
            "What did I teach you?",
        ],
    ),
];

pub(super) fn mode_glyph(mode: Mode) -> char {
    match mode {
        Mode::DryRun => i::EYE,
        Mode::Guide => i::HELP,
        Mode::Background => i::WINDOW,
        Mode::Drive => i::POINTER,
    }
}

fn mode_color(mode: Mode) -> Color32 {
    match mode {
        Mode::Drive => OK,
        Mode::Background => ACCENT,
        _ => kit::FAINT,
    }
}

impl App {
    pub(super) fn main_window(&mut self, ctx: &egui::Context) {
        if !self.panel_open {
            return;
        }
        let builder = egui::ViewportBuilder::default()
            .with_title("Apollo")
            .with_inner_size(WINDOW_SIZE)
            .with_min_inner_size([720.0, 500.0])
            .with_icon(Arc::new(egui::IconData {
                rgba: crate::tray::icon_rgba(64),
                width: 64,
                height: 64,
            }));
        let focus = std::mem::take(&mut self.panel_focus);
        ctx.show_viewport_immediate(ViewportId::from_hash_of("panel"), builder, |ctx, _| {
            if focus {
                // Launched again or opened from the tray: back from the
                // taskbar if it was minimized, then in front.
                ctx.send_viewport_cmd(egui::ViewportCommand::Minimized(false));
                ctx.send_viewport_cmd(egui::ViewportCommand::Focus);
            }
            if ctx.input(|i| i.viewport().close_requested()) {
                // X closes Freefall, pointer and all (minimizing keeps it).
                self.quit();
            }
            self.panel(ctx);
        });
    }

    /// What the window shows.
    pub(super) fn panel(&mut self, ctx: &egui::Context) {
        if self.wizard.is_some() {
            self.wizard_ui(ctx);
            return;
        }
        egui::SidePanel::left("nav")
            .exact_width(SIDEBAR)
            .resizable(false)
            .show_separator_line(false)
            .frame(
                egui::Frame::NONE
                    .fill(kit::GROUND)
                    .inner_margin(Margin::symmetric(12, 16)),
            )
            .show(ctx, |ui| self.sidebar(ui));
        // A page of Settings comes in from the right and leaves to the right;
        // a place rises. As in Windows' own Settings.
        let (page, was) = (self.page, self.page_shown.0);
        if page != was {
            let deeper = i32::from(page.place() != page) - i32::from(was.place() != was);
            self.page_shown = (page, ctx.input(|i| i.time), deeper);
        }
        let (_, at, deeper) = self.page_shown;
        let k = if motion(ctx) {
            kit::ease((ctx.input(|i| i.time) - at) as f32 / 0.30)
        } else {
            1.0
        };
        if k < 1.0 {
            ctx.request_repaint();
        }
        let away = 1.0 - k;
        let shift = if deeper == 0 {
            Vec2::new(0.0, 22.0 * away)
        } else {
            Vec2::new(42.0 * away * deeper as f32, 0.0)
        };
        egui::CentralPanel::default()
            .frame(egui::Frame::NONE.fill(kit::GROUND).inner_margin(Margin {
                left: 14,
                right: 8,
                top: 16,
                bottom: 0,
            }))
            .show(ctx, |ui| {
                let rect = ui.max_rect().translate(shift);
                ui.scope_builder(egui::UiBuilder::new().max_rect(rect), |ui| {
                    ui.set_opacity(k);
                    if page == Page::Home {
                        self.page_home(ui);
                        return;
                    }
                    // The window can be any width (a tiling window manager
                    // decides it): the content fits it, up to a readable 680.
                    egui::ScrollArea::vertical()
                        .id_salt(format!("{page:?}"))
                        .auto_shrink(false)
                        .show(ui, |ui| {
                            let width = (ui.available_width() - 22.0).min(680.0);
                            let side = ((ui.available_width() - width) / 2.0).max(0.0);
                            ui.horizontal_top(|ui| {
                                ui.spacing_mut().item_spacing.x = 0.0;
                                ui.add_space(side);
                                ui.vertical(|ui| {
                                    ui.set_width(width);
                                    ui.spacing_mut().item_spacing.x = 8.0;
                                    self.page_body(ui, page);
                                    ui.add_space(24.0);
                                });
                            });
                        });
                });
            });
    }

    fn page_body(&mut self, ui: &mut egui::Ui, page: Page) {
        match page {
            Page::Home => {}
            Page::History => self.page_history(ui),
            Page::Skills => self.page_ideas(ui),
            Page::Settings => self.page_settings(ui),
            Page::Models => self.page_models(ui),
            Page::Voice => self.page_voice(ui),
            Page::Safety => self.page_safety(ui),
            Page::Memory => self.page_memory(ui),
            Page::Identity => {
                self.page_title(ui, "Personality", "");
                self.identity.show(ui, &self.settings);
            }
            Page::Shortcuts => self.page_shortcuts(ui),
            Page::Privacy => self.page_privacy(ui),
            Page::About => self.page_about(ui),
        }
    }

    fn sidebar(&mut self, ui: &mut egui::Ui) {
        ui.horizontal(|ui| {
            ui.add_space(6.0);
            let (r, _) = ui.allocate_exact_size(Vec2::new(24.0, 30.0), egui::Sense::hover());
            pointer::mark(ui.painter(), r.left_top() + Vec2::new(3.0, 3.0), 0.52);
            ui.label(kit::title("Apollo", 18.0));
        });
        ui.add_space(18.0);
        const HIGH: f32 = 42.0;
        let top = ui.cursor().top();
        let here = Page::PLACES.iter().position(|p| *p == self.page.place()).unwrap_or(0);
        let w = SIDEBAR - 24.0;
        // The mark of where you are slides from one place to the next.
        let y = kit::glide(ui.ctx(), egui::Id::new("nav-at"), here as f32 * HIGH, 0.28) + top;
        let on = egui::Rect::from_min_size(Pos2::new(ui.cursor().left(), y), Vec2::new(w, HIGH - 4.0));
        let round = CornerRadius::same(12);
        ui.painter().add(kit::soft_shadow(0.1).as_shape(on, round));
        ui.painter().rect_filled(on, round, CARD);
        let bar = egui::Rect::from_center_size(on.left_center() + Vec2::new(4.0, 0.0), Vec2::new(3.0, 16.0));
        ui.painter().rect_filled(bar, CornerRadius::same(2), ACCENT_LIGHT);
        ui.spacing_mut().item_spacing.y = 4.0;
        for page in Page::PLACES {
            let (rect, r) = ui.allocate_exact_size(Vec2::new(w, HIGH - 4.0), egui::Sense::click());
            let mine = page == self.page.place();
            r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::Button, true, mine, page.label()));
            let warm = kit::glide(ui.ctx(), r.id.with("warm"), if r.hovered() { 1.0 } else { 0.0 }, 0.18);
            let k = kit::glide(ui.ctx(), r.id.with("on"), if mine { 1.0 } else { 0.0 }, 0.24);
            let p = ui.painter();
            if !mine {
                p.rect_filled(rect, round, Color32::from_rgb(230, 241, 249).gamma_multiply(warm));
            }
            let ink = kit::blend(MUTED, INK, k.max(warm));
            kit::icon(
                p,
                rect.left_center() + Vec2::new(24.0, 0.0),
                page.glyph(),
                16.0,
                kit::blend(ink, ACCENT_LIGHT, k),
            );
            p.text(
                rect.left_center() + Vec2::new(44.0, 0.0),
                Align2::LEFT_CENTER,
                page.label(),
                if mine {
                    kit::bold(14.0)
                } else {
                    FontId::proportional(14.0)
                },
                ink,
            );
            if page == Page::Settings && matches!(self.brain, BrainState::Failed(_)) {
                p.circle_filled(rect.right_center() - Vec2::new(16.0, 0.0), 4.0, DANGER);
            }
            if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() {
                self.page = page;
            }
        }
        ui.with_layout(egui::Layout::bottom_up(egui::Align::Min), |ui| {
            kit::bar(ui, 36.0, |ui| {
                ui.add_space(4.0);
                if kit::sized_button(ui, Some(i::POWER), "", Feel::Plain, 0.0, 34.0)
                    .on_hover_text("Quit Apollo (Ctrl+Alt+F12)")
                    .clicked()
                {
                    self.quit();
                }
                let (text, color) = self.brain_chip();
                let (d, _) = ui.allocate_exact_size(Vec2::splat(9.0), egui::Sense::hover());
                ui.painter().circle_filled(d.center(), 4.0, color);
                ui.label(RichText::new(text).color(MUTED).size(12.5));
            });
        });
    }

    /// "Ollama · qwen3-vl:8b", the model in use.
    pub(super) fn model_line(&self) -> String {
        let p = self.settings.provider();
        let model = self.settings.provider_spec();
        let model = model.split_once(':').map(|(_, m)| m).unwrap_or_default();
        match p.kind {
            Kind::Demo => "Demo model".into(),
            Kind::Plan => "ChatGPT plan (Codex)".into(),
            _ => format!("{} · {model}", p.label),
        }
    }

    pub(super) fn brain_chip(&self) -> (&'static str, Color32) {
        match &self.brain {
            BrainState::Starting => ("Waking up", WARN),
            BrainState::Ready { .. } => ("Ready", OK),
            BrainState::Failed(_) => ("Stopped", DANGER),
        }
    }

    /// A page's name, with the way back to Settings for the pages inside it.
    pub(super) fn page_title(&mut self, ui: &mut egui::Ui, name: &str, line: &str) {
        kit::bar(ui, 38.0, |ui| {
            if self.page.place() != self.page && self.wizard.is_none() {
                if kit::sized_button(ui, Some(i::BACK), "", Feel::Plain, 0.0, 34.0)
                    .on_hover_text("Back to Settings")
                    .clicked()
                {
                    self.page = Page::Settings;
                }
                ui.add_space(4.0);
            }
            ui.label(kit::title(name, 24.0));
        });
        if !line.is_empty() {
            ui.label(kit::quiet(line).size(13.5));
        }
        ui.add_space(12.0);
    }

    // ------------------------------------------------------------------ Home

    fn page_home(&mut self, ui: &mut egui::Ui) {
        let full = ui.available_rect_before_wrap();
        self.mode_pill(ui, full);
        let busy = self.current.is_some() || self.consent.is_some();
        let small = kit::glide(
            ui.ctx(),
            egui::Id::new("home-small"),
            if busy { 1.0 } else { 0.0 },
            0.45,
        );
        let width = (full.width() - 22.0).min(600.0);
        let side = (full.width() - width) / 2.0;
        egui::ScrollArea::vertical()
            .id_salt("home")
            .auto_shrink(false)
            .show(ui, |ui| {
                ui.horizontal_top(|ui| {
                    ui.spacing_mut().item_spacing.x = 0.0;
                    ui.add_space(side.max(0.0));
                    ui.vertical(|ui| {
                        ui.set_width(width);
                        ui.spacing_mut().item_spacing.x = 8.0;
                        // Alone, the cloud sits in the middle; with a task it goes
                        // up and makes room.
                        let room = ((full.height() - 470.0) / 2.0).clamp(4.0, 120.0);
                        ui.add_space(room * (1.0 - small) + 2.0);
                        self.cloud(ui, 150.0 - 62.0 * small);
                        ui.add_space(14.0 - 4.0 * small);
                        self.banner(ui);
                        self.consent_card(ui);
                        self.ask_bar(ui);
                        ui.add_space(10.0);
                        self.missed_strip(ui);
                        match self.current.clone() {
                            Some(t) => self.now_card(ui, &t),
                            None => self.suggestions(ui),
                        }
                        ui.add_space(16.0);
                    });
                });
            });
    }

    /// The cloud, what it is doing in two or three words, and one line.
    fn cloud(&mut self, ui: &mut egui::Ui, size: f32) {
        let (state, _) = self.pointer_state();
        let since = self.pointer.1.elapsed().as_secs_f32();
        let (head, line) = self.home_words(state);
        ui.vertical_centered(|ui| {
            ui.spacing_mut().item_spacing.y = 2.0;
            let t = ui.input(|i| i.time) as f32;
            let ready = matches!(self.brain, BrainState::Ready { .. });
            let r = kit::hero(ui, size, state, since, t).on_hover_text(if self.listening {
                "Stop listening"
            } else {
                "Listen to me"
            });
            if r.clicked() {
                if self.listening {
                    self.listen_stop();
                } else if ready {
                    self.listen_start();
                }
            }
            // New words come in; they do not blink.
            let id = egui::Id::new(("home-words", &head));
            ui.scope(|ui| {
                ui.set_opacity(kit::ease(kit::arrive(ui.ctx(), id, 0.0, 0.3)));
                ui.label(kit::title(head, 18.0 + size * 0.05));
                ui.add(egui::Label::new(kit::quiet(line).size(14.0)).truncate());
            });
            if motion(ui.ctx()) {
                let calm = matches!(state, pointer::State::Idle | pointer::State::Asleep);
                ui.ctx()
                    .request_repaint_after(Duration::from_millis(if calm { 50 } else { 33 }));
            }
        });
    }

    fn home_words(&self, state: pointer::State) -> (String, String) {
        use pointer::State;
        let request = || {
            self.current
                .as_ref()
                .filter(|t| t.request != "(spoken)")
                .map(|t| format!("“{}”", short(&t.request, 70)))
                .unwrap_or_default()
        };
        let doing = || self.pointer_state().1;
        let (head, line) = match state {
            State::Hearing(_) => ("I hear you", String::new()),
            State::Listening if self.mic_feedback.starts_with("Calibrating") => {
                ("One second of quiet", "So I know how your room sounds.".into())
            }
            State::Listening if self.teaching => (
                "I'm watching",
                "Explain it or show me. I say back what I understand. Say “I'm finished” at the end.".into(),
            ),
            State::Listening => ("I'm listening", "Just talk. I act when you speak to me.".into()),
            State::Ignored => ("Not for me", "I let that one pass.".into()),
            State::Asleep => ("Sleeping", "Say “wake up”.".into()),
            State::Thinking => ("Let me see…", request()),
            State::Working => ("On it", doing()),
            State::Needs(_) => ("Is this OK?", "Answer in the small window, or say yes or no.".into()),
            State::Paused if self.running => ("Paused", "You moved the mouse, so I wait.".into()),
            State::Paused => ("Stopped", request()),
            State::Done => ("Done!", request()),
            State::Error => ("That didn't work", request()),
            State::Idle => match &self.brain {
                BrainState::Starting => ("Waking up…", "This takes a few seconds.".into()),
                BrainState::Failed(_) => ("I can't start", "Press the button below.".into()),
                BrainState::Ready { .. } if self.current.is_some() => ("What's next?", self.how_to_talk()),
                BrainState::Ready { .. } => ("What can I do for you?", self.how_to_talk()),
            },
        };
        (head.to_string(), line)
    }

    fn how_to_talk(&self) -> String {
        if self.settings.stt.is_empty() {
            "Type below, or press the cloud to set up your voice.".into()
        } else {
            "Press the cloud and talk, or type below.".into()
        }
    }

    /// The box to type in, with a round button that sends or stops.
    fn ask_bar(&mut self, ui: &mut egui::Ui) {
        let high = 52.0;
        let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), high), egui::Sense::hover());
        let field = egui::Rect::from_min_max(
            rect.left_top() + Vec2::new(24.0, 8.0),
            rect.right_bottom() - Vec2::new(60.0, 8.0),
        );
        let hint = if self.running {
            "Add something…"
        } else {
            "Ask me anything"
        };
        let back = ui.painter().add(egui::Shape::Noop);
        let edge = ui.painter().add(egui::Shape::Noop);
        let edit = ui.put(
            field,
            egui::TextEdit::singleline(&mut self.ask_text)
                .hint_text(RichText::new(hint).color(kit::FAINT))
                .font(FontId::proportional(16.0))
                .vertical_align(egui::Align::Center)
                .frame(false),
        );
        let k = kit::glide(
            ui.ctx(),
            edit.id.with("glow"),
            if edit.has_focus() { 1.0 } else { 0.0 },
            0.2,
        );
        let round = CornerRadius::same(26);
        ui.painter()
            .set(back, kit::soft_shadow(0.3 + 0.7 * k).as_shape(rect, round));
        ui.painter().set(
            edge,
            egui::epaint::RectShape::new(
                rect,
                round,
                CARD,
                Stroke::new(1.0 + 0.8 * k, kit::blend(CARD_EDGE, ACCENT_LIGHT, k)),
                egui::StrokeKind::Inside,
            ),
        );
        let full = !self.ask_text.trim().is_empty();
        let stop = self.running && !full;
        let c = rect.right_center() - Vec2::new(28.0, 0.0);
        let r = ui.interact(
            egui::Rect::from_center_size(c, Vec2::splat(38.0)),
            edit.id.with("go"),
            egui::Sense::click(),
        );
        r.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, if stop { "Stop" } else { "Send" }));
        let live = kit::glide(ui.ctx(), r.id.with("live"), if full || stop { 1.0 } else { 0.0 }, 0.2);
        let warm = kit::glide(ui.ctx(), r.id.with("warm"), if r.hovered() { 1.0 } else { 0.0 }, 0.16);
        let fill = kit::blend(
            Color32::from_rgb(222, 234, 243),
            if stop { DANGER } else { ACCENT_LIGHT },
            live,
        );
        ui.painter().circle_filled(c, 18.0 + 1.2 * warm * live, fill);
        kit::icon(
            ui.painter(),
            c,
            if stop { i::STOP } else { i::UP },
            15.0,
            Color32::WHITE,
        );
        let pressed = r
            .on_hover_cursor(egui::CursorIcon::PointingHand)
            .on_hover_text(if stop { "Stop (Esc twice)" } else { "Send (Enter)" })
            .clicked();
        if stop && pressed {
            self.cancel_request();
        } else if full && (pressed || edit.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter))) {
            let text = std::mem::take(&mut self.ask_text);
            self.ask(text);
            edit.request_focus();
        }
    }

    /// A request typed or pressed here. While it listens, in that session.
    pub(super) fn ask(&mut self, text: String) {
        let text = text.trim().to_string();
        if self.listening {
            self.begin(text.clone());
            self.send(ToEngine::Ask(text));
        } else {
            self.start_request(text);
        }
    }

    /// Four things to try, other ones each day.
    fn suggestions(&mut self, ui: &mut egui::Ui) {
        let day = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_secs() / 86_400) as usize;
        let mut say = None;
        kit::rise(ui, egui::Id::new("home-ideas"), 0.12, |ui| {
            let picks: Vec<(char, &str)> = (0..4)
                .map(|n| {
                    let (_, glyph, lines) = IDEAS[(day + n * 5) % IDEAS.len()];
                    (glyph, lines[(day / 3 + n) % 3])
                })
                .collect();
            centered_wrap(ui, "home-ideas", |ui| {
                for (glyph, text) in &picks {
                    if kit::chip(ui, *glyph, text).clicked() {
                        say = Some(text.to_string());
                    }
                }
            });
        });
        if let Some(text) = say {
            self.ask(text);
        }
    }

    /// How much it may do, in the corner: press to change it.
    fn mode_pill(&mut self, ui: &mut egui::Ui, full: egui::Rect) {
        let mode = self.settings.mode();
        let words = ui
            .painter()
            .layout_no_wrap(mode_label(mode).into(), kit::bold(12.5), INK);
        let size = Vec2::new(words.size().x + 58.0, 32.0);
        let rect = egui::Rect::from_min_size(Pos2::new(full.right() - size.x - 10.0, full.top()), size);
        // Above the page's scroll area, which would take the click.
        egui::Area::new(egui::Id::new("mode-pill"))
            .order(egui::Order::Middle)
            .fixed_pos(rect.min)
            .show(ui.ctx(), |ui| {
                let (rect, r) = ui.allocate_exact_size(size, egui::Sense::click());
                r.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, mode_label(mode)));
                let warm = kit::glide(ui.ctx(), r.id.with("warm"), if r.hovered() { 1.0 } else { 0.0 }, 0.18);
                let p = ui.painter();
                let round = CornerRadius::same(16);
                p.add(kit::soft_shadow(warm * 0.5).as_shape(rect, round));
                p.rect_filled(rect, round, kit::blend(CARD, SKY, warm));
                kit::icon(
                    p,
                    rect.left_center() + Vec2::new(18.0, 0.0),
                    mode_glyph(mode),
                    13.0,
                    mode_color(mode),
                );
                p.galley(
                    Pos2::new(rect.left() + 32.0, rect.center().y - words.size().y / 2.0),
                    words,
                    INK,
                );
                kit::icon(p, rect.right_center() - Vec2::new(15.0, 0.0), i::DOWN, 8.5, kit::FAINT);
                let r = r.on_hover_cursor(egui::CursorIcon::PointingHand);
                let mut pick = None;
                egui::Popup::menu(&r)
                    .align(egui::RectAlign::BOTTOM_END)
                    .gap(6.0)
                    .frame(
                        egui::Frame::NONE
                            .fill(CARD)
                            .stroke(Stroke::new(1.0_f32, CARD_EDGE))
                            .shadow(kit::soft_shadow(1.0))
                            .corner_radius(CornerRadius::same(16))
                            .inner_margin(Margin::same(8)),
                    )
                    .show(|ui| {
                        ui.set_width(300.0);
                        for m in crate::settings::MODES {
                            if mode_row(ui, m, m == mode) {
                                pick = Some(m);
                            }
                        }
                    });
                if let Some(m) = pick.filter(|m| *m != mode) {
                    self.set_mode(m);
                }
            });
    }

    /// Something it heard and let pass: one press makes it a request.
    fn missed_strip(&mut self, ui: &mut egui::Ui) {
        if !self.listening || self.running {
            return;
        }
        let Some((text, _)) = self.heard.last().filter(|(_, action)| action == "ignored").cloned() else {
            return;
        };
        let mut mine = false;
        let id = egui::Id::new(("missed", &text));
        kit::rise(ui, id, 0.0, |ui| {
            kit::sheet(ui, |ui| {
                let line = format!("“{}”", short(&text, 60));
                kit::row(ui, i::MIC, kit::FAINT, &line, "I thought this was not for me.", |ui| {
                    mine = kit::button(ui, None, "Yes, it was", Feel::Main).clicked();
                });
            });
        });
        if mine {
            self.record_heard(text.clone(), "task".into());
            self.ask(text);
        }
    }

    /// The task: what it does now, what it said, and how it ended.
    fn now_card(&mut self, ui: &mut egui::Ui, t: &TaskView) {
        let card_id = egui::Id::new(("task", t.started));
        let mut again = false;
        kit::rise(ui, card_id, 0.05, |ui| {
            kit::sheet(ui, |ui| {
                ui.horizontal(|ui| {
                    let request = if t.request == "(spoken)" {
                        "Listening to you…"
                    } else {
                        &t.request
                    };
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        let secs = match (&t.outcome, self.ended_at) {
                            (Some(_), Some(end)) => end.duration_since(t.started).as_secs_f32(),
                            _ => t.started.elapsed().as_secs_f32(),
                        };
                        ui.label(RichText::new(spent(secs)).color(kit::FAINT).size(12.5));
                        ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                            ui.add(egui::Label::new(kit::title(request, 15.0)).truncate());
                        });
                    });
                });
                // The answer first: it is what was asked for.
                let said: Vec<&String> = t
                    .lines
                    .iter()
                    .filter(|(kind, text)| *kind == LineKind::Said && !text.trim().is_empty())
                    .map(|(_, text)| text)
                    .collect();
                if let Some(answer) = said.last() {
                    let k = kit::ease(kit::arrive(ui.ctx(), card_id.with(("said", said.len())), 0.0, 0.3));
                    ui.add_space(4.0);
                    ui.scope(|ui| {
                        ui.set_opacity(k);
                        egui::Frame::NONE
                            .fill(SKY)
                            .corner_radius(CornerRadius::same(12))
                            .inner_margin(Margin::symmetric(14, 10))
                            .show(ui, |ui| {
                                ui.set_width(ui.available_width());
                                ui.label(RichText::new(answer.as_str()).color(INK).size(14.5));
                            });
                    });
                }
                if let Some(Err(e)) = &t.outcome {
                    ui.add_space(4.0);
                    ui.label(
                        RichText::new(plain_error(e))
                            .color(Color32::from_rgb(178, 55, 51))
                            .size(13.5),
                    );
                }
                let id = card_id.with("all");
                let all = ui.data(|d| d.get_temp::<bool>(id)).unwrap_or(false);
                const FEW: usize = 3;
                let skip = if all { 0 } else { t.steps.len().saturating_sub(FEW) };
                if !t.steps.is_empty() {
                    ui.add_space(4.0);
                }
                for (n, step) in t.steps.iter().enumerate().skip(skip) {
                    let id = card_id.with(("step", n));
                    kit::rise(ui, id, 0.0, |ui| step_row(ui, id, step));
                }
                if self.running && self.confirm.is_none() && t.steps.iter().all(|s| s.took.is_some()) {
                    let thinking = Step {
                        text: String::new(),
                        doing: if t.steps.is_empty() {
                            "Thinking"
                        } else {
                            "Checking the result"
                        }
                        .into(),
                        began: t.started,
                        took: None,
                        failed: false,
                    };
                    step_row(ui, card_id.with("thinking"), &thinking);
                }
                if t.steps.len() > FEW || t.outcome.is_some() {
                    ui.horizontal(|ui| {
                        if t.outcome.is_some() {
                            again = kit::sized_button(ui, Some(i::REFRESH), "Again", Feel::Plain, 0.0, 30.0).clicked();
                        }
                        if t.steps.len() > FEW {
                            let words = if all {
                                "Show less".to_string()
                            } else {
                                format!("All {} steps", t.steps.len())
                            };
                            if kit::sized_button(ui, None, &words, Feel::Plain, 0.0, 30.0).clicked() {
                                ui.data_mut(|d| d.insert_temp(id, !all));
                            }
                        }
                    });
                }
            });
        });
        if self.running {
            ui.ctx().request_repaint_after(Duration::from_millis(100));
        }
        if again && !self.running {
            self.ask(t.request.clone());
        }
    }

    pub(super) fn banner(&mut self, ui: &mut egui::Ui) {
        if let Some(e) = self.error.clone() {
            let id = egui::Id::new(("error", &e));
            let mut shut = false;
            kit::rise(ui, id, 0.0, |ui| {
                card(ui, DANGER, |ui| {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(30.0), egui::Sense::hover());
                        kit::badge(ui.painter(), r.center(), i::WARNING, 14.0, DANGER);
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            shut = kit::sized_button(ui, None, "OK", Feel::Plain, 0.0, 30.0).clicked();
                            ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                                ui.add(egui::Label::new(RichText::new(plain_error(&e)).color(INK)).wrap());
                            });
                        });
                    });
                });
            });
            if shut {
                self.error = None;
            }
        }
        if let Some((fine, words)) = self.updated.clone() {
            let (mut shut, color) = (false, if fine { OK } else { DANGER });
            card(ui, color, |ui| {
                let head = if fine { "Updated" } else { "Not updated" };
                kit::row(
                    ui,
                    if fine { i::CHECK } else { i::WARNING },
                    color,
                    head,
                    &words,
                    |ui| {
                        shut = kit::sized_button(ui, None, "OK", Feel::Plain, 0.0, 30.0).clicked();
                    },
                );
            });
            if shut {
                self.updated = None;
            }
        }
        if self.wizard.is_none() {
            self.setup_strip(ui);
        }
        if let BrainState::Failed(e) = &self.brain {
            let e = e.clone();
            card(ui, DANGER, |ui| {
                kit::bar(ui, 38.0, |ui| {
                    ui.label(kit::title("My brain stopped", 15.0));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if kit::button(ui, Some(i::REFRESH), "Start again", Feel::Main).clicked() {
                            self.send(ToEngine::Configure(Box::new(self.settings.clone())));
                        }
                    });
                });
                kit::more(ui, "What happened", |ui| {
                    ui.label(kit::quiet(e.lines().take(6).collect::<Vec<_>>().join("\n")).size(12.0));
                });
            });
        }
    }

    fn consent_card(&mut self, ui: &mut egui::Ui) {
        let Some(p) = &self.consent else { return };
        let mut answer = None;
        let text = p.text.clone();
        kit::rise(ui, egui::Id::new("consent"), 0.0, |ui| {
            card(ui, ACCENT_LIGHT, |ui| {
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(40.0), egui::Sense::hover());
                    kit::badge(ui.painter(), r.center(), i::EYE, 18.0, ACCENT_LIGHT);
                    ui.label(kit::title("May I look at your screen?", 17.0));
                });
                ui.label(&text);
                ui.label(kit::quiet("A yellow border shows what I see. Press Esc twice to stop me.").size(12.5));
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if kit::button(ui, Some(i::CHECK), "Yes, look", Feel::Main).clicked() {
                        answer = Some(true);
                    }
                    if kit::button(ui, None, "No", Feel::Plain).clicked() {
                        answer = Some(false);
                    }
                });
            });
        });
        if let Some(a) = answer
            && let Some(p) = self.consent.take()
        {
            let _ = p.reply.send(a);
        }
    }

    // -------------------------------------------------------------- Activity

    fn page_history(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Activity", "");
        let mut all: Vec<TaskView> = self.current.iter().cloned().collect();
        all.extend(self.history.iter().cloned());
        let tab_id = egui::Id::new("activity-tab");
        let tab = ui.data(|d| d.get_temp::<usize>(tab_id)).unwrap_or(0);
        ui.horizontal(|ui| {
            if let Some(n) = kit::segments(ui, "activity", &["What I did", "What I heard"], tab) {
                ui.data_mut(|d| d.insert_temp(tab_id, n));
            }
            let done = all.iter().filter(|t| matches!(t.outcome, Some(Ok(_)))).count();
            if done > 0 {
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(kit::quiet(format!("{done} done")));
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                    ui.painter().circle_filled(r.center(), 8.0, OK);
                    kit::icon(ui.painter(), r.center(), i::CHECK, 9.0, Color32::WHITE);
                });
            }
        });
        ui.add_space(12.0);
        if tab == 1 {
            return self.heard_page(ui);
        }
        let earlier = self.earlier();
        if all.is_empty() && earlier.is_empty() {
            return empty(ui, i::CLOCK, "Nothing yet", "What you ask shows up here.");
        }
        let mut again = None;
        for (n, t) in all.iter().enumerate() {
            let id = egui::Id::new(("did", t.started));
            kit::rise(ui, id, 0.03 * n.min(8) as f32, |ui| {
                if self.did_card(ui, id, t) {
                    again = Some(t.request.clone());
                }
            });
        }
        if !earlier.is_empty() {
            section(ui, "Before");
            kit::sheet(ui, |ui| {
                for (n, (text, good)) in earlier.iter().enumerate() {
                    ui.push_id(n, |ui| {
                        kit::bar(ui, 32.0, |ui| {
                            let (r, _) = ui.allocate_exact_size(Vec2::splat(18.0), egui::Sense::hover());
                            let color = if *good { OK } else { kit::FAINT };
                            let glyph = if *good { i::CHECK } else { i::CROSS };
                            kit::icon(ui.painter(), r.center(), glyph, 10.0, color);
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                if !self.running
                                    && kit::sized_button(ui, Some(i::REFRESH), "", Feel::Plain, 0.0, 28.0)
                                        .on_hover_text("Ask again")
                                        .clicked()
                                {
                                    again = Some(text.clone());
                                }
                                ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                                    ui.add(egui::Label::new(RichText::new(text).size(13.5)).truncate());
                                });
                            });
                        });
                    });
                }
            });
        }
        if let Some(text) = again
            && !self.running
        {
            self.page = Page::Home;
            self.ask(text);
        }
    }

    /// Requests from earlier runs, as Memory keeps them.
    fn earlier(&mut self) -> Vec<(String, bool)> {
        if !self.settings.memory {
            return Vec::new();
        }
        let memory = self.skills.recent();
        let now: Vec<&String> = self.current.iter().chain(&self.history).map(|t| &t.request).collect();
        memory
            .tasks
            .iter()
            .filter(|t| !now.contains(&&t.text))
            .take(12)
            .map(|t| {
                let good = t
                    .outcome
                    .as_deref()
                    .is_some_and(|o| o.eq_ignore_ascii_case("done") || o.starts_with("ok"));
                (t.text.clone(), good)
            })
            .collect()
    }

    /// One request of this run; pressed, it opens on its steps.
    fn did_card(&self, ui: &mut egui::Ui, id: egui::Id, t: &TaskView) -> bool {
        let open_id = id.with("open");
        let open = ui.data(|d| d.get_temp::<bool>(open_id)).unwrap_or(false);
        let mut again = false;
        kit::sheet(ui, |ui| {
            let (glyph, color) = match &t.outcome {
                None => (i::TIMER, ACCENT_LIGHT),
                Some(Ok(n)) if n.starts_with("stopped") => (i::STOP, WARN),
                Some(Ok(_)) => (i::CHECK, OK),
                Some(Err(_)) => (i::CROSS, DANGER),
            };
            let answer = t
                .lines
                .iter()
                .rev()
                .find(|(kind, text)| *kind == LineKind::Said && !text.trim().is_empty())
                .map(|(_, text)| text.clone());
            let line = match (&t.outcome, &answer) {
                (Some(Err(e)), _) => plain_error(e),
                (_, Some(text)) => short(&text.replace('\n', " "), 110),
                _ => String::new(),
            };
            kit::row(ui, glyph, color, &short(&t.request, 110), &line, |ui| {
                if !t.steps.is_empty() || answer.as_ref().is_some_and(|a| a.chars().count() > 100) {
                    let words = if open { "Less" } else { "More" };
                    if kit::sized_button(ui, None, words, Feel::Plain, 0.0, 30.0).clicked() {
                        ui.data_mut(|d| d.insert_temp(open_id, !open));
                    }
                }
                if t.outcome.is_some() && !self.running {
                    again = kit::sized_button(ui, Some(i::REFRESH), "", Feel::Plain, 0.0, 30.0)
                        .on_hover_text("Ask again")
                        .clicked();
                }
            });
            if open {
                kit::rise(ui, id.with("steps"), 0.0, |ui| {
                    ui.add_space(6.0);
                    if let Some(a) = &answer {
                        ui.label(RichText::new(a).size(13.5));
                    }
                    for (n, step) in t.steps.iter().enumerate() {
                        step_row(ui, id.with(("step", n)), step);
                    }
                });
            }
        });
        again
    }

    /// What it heard while listening, newest first.
    fn heard_page(&mut self, ui: &mut egui::Ui) {
        if self.heard.is_empty() {
            return empty(ui, i::MIC, "Nothing heard yet", "Press the cloud on Home and talk.");
        }
        let mut mine = None;
        kit::sheet(ui, |ui| {
            for (n, (text, action)) in self.heard.iter().enumerate().rev() {
                let (glyph, color, tag) = match action.as_str() {
                    "task" => (i::CHECK, OK, "I did this"),
                    "note" => (i::CHAT, ACCENT_LIGHT, "Noted"),
                    "next" => (i::TIMER, ACCENT_LIGHT, "Did it next"),
                    "stop" => (i::STOP, DANGER, "I stopped"),
                    "busy" => (i::TIMER, WARN, "I was busy"),
                    "missed" => (i::WARNING, WARN, "I did not catch it"),
                    _ => (i::MIC, kit::FAINT, "Not for me"),
                };
                ui.push_id(n, |ui| {
                    kit::row(ui, glyph, color, &short(text, 120), tag, |ui| {
                        if matches!(action.as_str(), "ignored" | "busy") && !self.running {
                            let b = kit::sized_button(ui, None, "It was for you", Feel::Plain, 0.0, 30.0);
                            if b.clicked() {
                                mine = Some(text.clone());
                            }
                        }
                    });
                });
            }
        });
        if let Some(text) = mine {
            self.page = Page::Home;
            self.ask(text);
        }
    }

    // ----------------------------------------------------------------- Ideas

    fn page_ideas(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Ideas", "Press one, or say it.");
        let mut say = None;
        for (n, (name, glyph, lines)) in IDEAS.iter().enumerate() {
            kit::rise(ui, egui::Id::new(("idea", n)), 0.045 * n as f32, |ui| {
                kit::sheet(ui, |ui| {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(32.0), egui::Sense::hover());
                        kit::badge(ui.painter(), r.center(), *glyph, 15.0, ACCENT_LIGHT);
                        ui.label(kit::title(*name, 15.0));
                    });
                    ui.add_space(2.0);
                    ui.horizontal_wrapped(|ui| {
                        ui.spacing_mut().item_spacing = Vec2::new(8.0, 8.0);
                        for line in lines {
                            if kit::chip(ui, i::CHAT, line).clicked() {
                                say = Some(line.to_string());
                            }
                        }
                    });
                });
            });
        }
        if let Some(text) = say
            && !self.running
        {
            self.page = Page::Home;
            self.ask(text);
        }
    }

    // -------------------------------------------------------------- Settings

    fn page_settings(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Settings", "");
        self.banner(ui);
        let s = &self.settings;
        let speech = SPEECH
            .iter()
            .find(|(_, spec)| *spec == s.stt)
            .map_or("On", |(label, _)| *label);
        let brain = match s.provider().kind {
            Kind::Local => "On this PC".to_string(),
            Kind::Demo => "Demo only".to_string(),
            _ => s.provider().label.to_string(),
        };
        let private = self.goes_out().iter().all(|(local, _)| *local);
        let rows: [(Page, String, Color32); 8] = [
            (Page::Voice, speech.to_string(), ACCENT_LIGHT),
            (Page::Models, brain, Color32::from_rgb(124, 108, 214)),
            (Page::Safety, mode_label(s.mode()).to_string(), OK),
            (
                Page::Memory,
                if s.memory { "Remembers what you like" } else { "Off" }.into(),
                Color32::from_rgb(222, 98, 132),
            ),
            (Page::Shortcuts, format!("{} to ask", key_label(&s.ask_key)), WARN),
            (
                Page::Privacy,
                if private {
                    "Everything stays here"
                } else {
                    "Some things go online"
                }
                .into(),
                Color32::from_rgb(38, 160, 164),
            ),
            (
                Page::Identity,
                "How I speak to you".into(),
                Color32::from_rgb(208, 122, 62),
            ),
            (Page::About, format!("Version {}", super::release()), kit::FAINT),
        ];
        let tiles: Vec<Tile> = rows
            .iter()
            .map(|(page, detail, color)| Tile {
                glyph: page.glyph(),
                title: page.label(),
                detail,
                on: false,
                color: *color,
            })
            .collect();
        if let Some(n) = kit::grid(ui, &tiles, 2, 78.0, false) {
            self.page = rows[n].0;
        }
        ui.add_space(4.0);
        kit::sheet(ui, |ui| self.update_row(ui));
    }

    /// One press: ask GitHub, fetch, check, replace, open again.
    fn update_row(&mut self, ui: &mut egui::Ui) {
        use crate::update::State;
        let state = self.update.lock().unwrap_or_else(|e| e.into_inner()).clone();
        let mine = super::release();
        let idle = !self.running && !self.listening && self.recording.is_none() && !self.setup.busy();
        let (color, line, busy) = match &state {
            State::Idle => (
                ACCENT_LIGHT,
                format!("You have version {mine}. What I know about you stays."),
                false,
            ),
            State::Asking => (ACCENT_LIGHT, "Asking GitHub…".into(), true),
            State::Latest => (OK, format!("Version {mine} is the latest."), false),
            State::Getting(line) => (ACCENT_LIGHT, line.clone(), true),
            State::Ready(r, _) => (
                OK,
                format!("Version {} is here. I close and come back.", r.version),
                true,
            ),
            State::Failed(e) => (DANGER, e.clone(), false),
        };
        let line = if idle || busy {
            line
        } else {
            "Stop listening first, then update.".into()
        };
        let mut press = false;
        kit::row(ui, i::REFRESH, color, "Update Apollo", &line, |ui| {
            if busy {
                busy_indicator(ui);
            } else {
                ui.add_enabled_ui(idle, |ui| {
                    press = kit::button(ui, None, "Update", Feel::Main).clicked();
                });
            }
        });
        if press {
            if crate::update::installed().is_none() {
                let words = "This Apollo was built from the source code. Update it there, with git pull.".into();
                *self.update.lock().unwrap_or_else(|e| e.into_inner()) = State::Failed(words);
                return;
            }
            let (state, ctx) = (self.update.clone(), self.ctx.clone());
            std::thread::spawn(move || crate::update::look(mine, &state, || ctx.request_repaint()));
        }
    }

    /// The new version is here and checked: hand over, and close.
    pub(super) fn update_poll(&mut self) {
        use crate::update::State;
        let ready = match &*self.update.lock().unwrap_or_else(|e| e.into_inner()) {
            State::Ready(r, msi) => Some((r.clone(), msi.clone())),
            _ => None,
        };
        let Some((release, msi)) = ready else { return };
        if self.running || self.listening || self.recording.is_some() {
            return; // when he has finished
        }
        self.log_line(&format!("update: to {}", release.version));
        match crate::update::hand_over(&release, &msi) {
            Ok(()) => self.quit(),
            Err(e) => *self.update.lock().unwrap_or_else(|e| e.into_inner()) = State::Failed(e),
        }
    }

    // ----------------------------------------------------------------- Voice

    fn page_voice(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Voice", "");
        self.banner(ui);
        self.voice_test(ui);
        self.voice_choice(ui);
        let mut s = self.settings.clone();
        kit::sheet(ui, |ui| {
            kit::row(
                ui,
                i::KEYBOARD,
                ACCENT_LIGHT,
                "Hold to talk",
                "Speak while you hold these keys.",
                |ui| {
                    key_combo(ui, "talk-key", &mut s.talk_key, &TALK_KEYS);
                },
            );
        });
        kit::sheet(ui, |ui| {
            ui.label(kit::title("How to talk to me", 15.0));
            for (glyph, color, head, line) in [
                (i::CHECK, OK, "“Open Discord”, “Can you…”, “I want you to…”", "I do it."),
                (
                    i::CROSS,
                    kit::FAINT,
                    "“Maybe I should…”, “I wonder…”",
                    "You are thinking aloud. I let it pass.",
                ),
                (
                    i::MIC,
                    ACCENT_LIGHT,
                    "“Apollo, …” or “I'm talking to you”",
                    "Always for me. “Freefall” still works.",
                ),
                (i::STOP, DANGER, "“Stop”", "I stop at once."),
            ] {
                kit::row(ui, glyph, color, head, line, |_| {});
            }
        });
        if s != self.settings {
            self.apply(s);
        }
    }

    /// The microphone, live: talk and watch it move.
    fn voice_test(&mut self, ui: &mut egui::Ui) {
        if self.settings.stt.is_empty() {
            return;
        }
        let mut press = false;
        let (on, level) = (self.listening, audio::level(&self.level));
        kit::sheet(ui, |ui| {
            let line = match self.heard.last() {
                Some((text, _)) if on => format!("“{}”", short(text, 60)),
                _ if on => "Say something.".to_string(),
                _ => "Turn it on and just talk.".to_string(),
            };
            kit::row(
                ui,
                i::MIC,
                if on { OK } else { ACCENT_LIGHT },
                if on { "I'm listening" } else { "Listen to me" },
                &line,
                |ui| {
                    press = kit::button(
                        ui,
                        None,
                        if on { "Stop" } else { "Start" },
                        if on { Feel::Plain } else { Feel::Main },
                    )
                    .clicked();
                    if on {
                        let (r, _) = ui.allocate_exact_size(Vec2::new(64.0, 30.0), egui::Sense::hover());
                        let t = if motion(ui.ctx()) {
                            ui.input(|i| i.time) as f32
                        } else {
                            0.0
                        };
                        for n in 0..9 {
                            let wave = 0.5 + 0.5 * (t * 7.0 + n as f32 * 1.1).sin();
                            let h = 4.0 + (level * 5.0).min(1.0) * 24.0 * (0.35 + 0.65 * wave);
                            let c = Pos2::new(r.left() + 4.0 + n as f32 * 7.0, r.center().y);
                            ui.painter().rect_filled(
                                egui::Rect::from_center_size(c, Vec2::new(4.0, h)),
                                CornerRadius::same(2),
                                ACCENT_LIGHT,
                            );
                        }
                        ui.ctx().request_repaint_after(Duration::from_millis(33));
                    }
                },
            );
        });
        if press && on {
            self.listen_stop();
        } else if press {
            self.listen_start();
        }
    }

    /// Who turns speech into words: also a step of the first run.
    pub(super) fn voice_choice(&mut self, ui: &mut egui::Ui) {
        let mut pick = None;
        let current = self.settings.stt.clone();
        kit::sheet(ui, |ui| {
            ui.label(kit::title("Who listens", 15.0));
            ui.label(
                kit::quiet("This changes how well your words are written down, not how clever Apollo is.").size(12.5),
            );
            let line = |spec: &str| match spec {
                "" => "You type instead.",
                "parakeet:v3" => "The fastest. Good transcription. Nothing leaves this PC.",
                "whisper:small" => "Balanced: speed and transcription quality. Nothing leaves this PC.",
                "whisper:turbo" => "The smartest: the best transcription, a little slower. Nothing leaves this PC.",
                s if speech_is_local(s) => "Nothing leaves this PC.",
                s if s.starts_with("openai") => "Your voice goes to OpenAI. Needs a key.",
                _ => "Your voice goes to Google. Needs a key.",
            };
            let mut rows = |ui: &mut egui::Ui, local: bool| {
                let mut list: Vec<_> = SPEECH
                    .iter()
                    .filter(|(_, spec)| (speech_is_local(spec) || spec.is_empty()) == local)
                    .collect();
                list.sort_by_key(|(_, spec)| (spec.is_empty(), *spec != "parakeet:v3"));
                for (label, spec) in list {
                    if choice_row(ui, current == *spec, label, line(spec)) && current != *spec {
                        pick = Some(spec.to_string());
                    }
                }
            };
            rows(ui, true);
            if !current.is_empty() && !speech_is_local(&current) {
                rows(ui, false);
            } else {
                kit::more(ui, "Online services", |ui| rows(ui, false));
            }
            let missing = speech_is_local(&current) && self.brain_notes.iter().any(|n| n.contains("not downloaded"));
            if let Some(line) = &self.download {
                ui.horizontal(|ui| {
                    busy_indicator(ui);
                    ui.label(kit::quiet(line).size(12.0));
                });
            } else if missing && kit::button(ui, None, "Download it", Feel::Main).clicked() {
                self.download = Some("Starting the download".into());
                self.send(ToEngine::DownloadSpeech(current.clone()));
            }
            for n in self.brain_notes.iter().filter(|n| n.contains("push to talk")) {
                ui.label(kit::quiet(n.trim_start_matches("note: ")).size(12.0));
            }
        });
        if let Some(stt) = pick {
            let mut s = self.settings.clone();
            s.stt = stt;
            self.apply(s);
        }
    }

    // ----------------------------------------------------------- Permissions

    fn page_safety(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Permissions", "How much may I do?");
        self.mode_choice(ui);
        kit::sheet(ui, |ui| {
            ui.label(kit::title("I always ask before I", 15.0));
            ui.add_space(4.0);
            ui.columns(4, |cols| {
                for (col, (glyph, word, color)) in cols.iter_mut().zip([
                    (i::SEND, "send", ACCENT_LIGHT),
                    (i::DELETE, "delete", DANGER),
                    (i::CARD, "pay", OK),
                    (i::CROSS, "lose your work", WARN),
                ]) {
                    col.vertical_centered(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(44.0), egui::Sense::hover());
                        kit::badge(ui.painter(), r.center(), glyph, 20.0, color);
                        ui.label(RichText::new(word).size(13.0));
                    });
                }
            });
        });
        kit::sheet(ui, |ui| {
            kit::row(
                ui,
                i::STOP,
                DANGER,
                "To stop me",
                "Or touch the mouse: I pause.",
                |ui| {
                    kit::keycaps(ui, "Esc+Esc");
                },
            );
        });
        let mut s = self.settings.clone();
        kit::more(ui, "More options", |ui| {
            kit::sheet(ui, |ui| {
                kit::row(
                    ui,
                    i::WINDOW,
                    ACCENT_LIGHT,
                    "See one app only",
                    "Its name, such as notepad. Empty: the whole screen.",
                    |ui| {
                        // Applied on Enter or when the field is left, not on every key.
                        let r = ui.add(kit::field(&mut self.models.private_draft, "whole screen").desired_width(130.0));
                        if r.lost_focus() {
                            s.private_app = self.models.private_draft.trim().to_string();
                        }
                    },
                );
                if s.drive_consent {
                    kit::row(
                        ui,
                        i::POINTER,
                        WARN,
                        "Mouse and keyboard",
                        "You allowed me to use them.",
                        |ui| {
                            if kit::button(ui, None, "Take back", Feel::Plain).clicked() {
                                s.drive_consent = false;
                                if s.mode() == Mode::Drive {
                                    s.mode = Mode::DryRun.as_str().to_string();
                                }
                            }
                        },
                    );
                }
            });
            kit::sheet(ui, |ui| self.browser_ui(ui));
        });
        if s != self.settings {
            self.apply(s);
        }
    }

    /// The four ways of working, as cards: also a step of the first run.
    pub(super) fn mode_choice(&mut self, ui: &mut egui::Ui) {
        let modes = [Mode::Drive, Mode::Background, Mode::Guide, Mode::DryRun];
        let mode = self.settings.mode();
        let tiles: Vec<Tile> = modes
            .iter()
            .map(|m| Tile {
                glyph: mode_glyph(*m),
                title: mode_label(*m),
                detail: mode_help(*m),
                on: *m == mode,
                color: if *m == Mode::Drive { OK } else { ACCENT_LIGHT },
            })
            .collect();
        if let Some(n) = kit::grid(ui, &tiles, 2, 116.0, true) {
            if modes[n] == Mode::Drive && !self.settings.drive_consent {
                self.drive_ask = true;
            } else if modes[n] != mode {
                self.drive_ask = false;
                let mut s = self.settings.clone();
                s.mode = modes[n].as_str().to_string();
                self.apply(s);
            }
        }
        ui.add_space(4.0);
        if self.drive_ask {
            let mut answer = None;
            kit::rise(ui, egui::Id::new("drive-ask"), 0.0, |ui| {
                card(ui, OK, |ui| {
                    ui.label(kit::title("Let me use your mouse and keyboard?", 16.0));
                    for (glyph, line) in [
                        (i::POINTER, "I click and type for you, for real."),
                        (i::HELP, "I ask before I send, delete or pay."),
                        (
                            i::STOP,
                            "Touch the mouse and I pause. Esc twice stops me, except in windows run as administrator.",
                        ),
                    ] {
                        ui.horizontal(|ui| {
                            let (r, _) = ui.allocate_exact_size(Vec2::splat(20.0), egui::Sense::hover());
                            kit::icon(ui.painter(), r.center(), glyph, 13.0, OK);
                            ui.add(egui::Label::new(RichText::new(line).size(13.5)).wrap());
                        });
                    }
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        if kit::button(ui, Some(i::CHECK), "Yes, allow", Feel::Main).clicked() {
                            answer = Some(true);
                        }
                        if kit::button(ui, None, "Not now", Feel::Plain).clicked() {
                            answer = Some(false);
                        }
                    });
                });
            });
            if let Some(yes) = answer {
                self.drive_ask = false;
                if yes {
                    let mut s = self.settings.clone();
                    s.drive_consent = true;
                    s.mode = Mode::Drive.as_str().to_string();
                    self.apply(s);
                }
            }
        }
        if mode == Mode::Background && self.settings.private_app().is_none() {
            card(ui, WARN, |ui| {
                ui.horizontal(|ui| {
                    ui.label(kit::title("In which app?", 14.0));
                    let r = ui.add(kit::field(&mut self.models.private_draft, "notepad").desired_width(170.0));
                    if r.lost_focus() && !self.models.private_draft.trim().is_empty() {
                        let mut s = self.settings.clone();
                        s.private_app = self.models.private_draft.trim().to_string();
                        self.apply(s);
                    }
                });
            });
        }
    }

    // ------------------------------------------------------------- Shortcuts

    fn page_shortcuts(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Shortcuts", "They work in every app.");
        self.banner(ui);
        let mut s = self.settings.clone();
        kit::sheet(ui, |ui| {
            kit::row(ui, i::CHAT, ACCENT_LIGHT, "Ask", "Opens a box to type in.", |ui| {
                key_combo(ui, "ask-key", &mut s.ask_key, &ASK_KEYS);
            });
            kit::row(ui, i::MIC, ACCENT_LIGHT, "Talk", "Hold it while you speak.", |ui| {
                key_combo(ui, "talk-key-2", &mut s.talk_key, &TALK_KEYS);
            });
        });
        kit::sheet(ui, |ui| {
            kit::row(ui, i::STOP, DANGER, "Stop", "Drops what I am doing.", |ui| {
                kit::keycaps(ui, "Esc+Esc")
            });
            kit::row(ui, i::POWER, DANGER, "Quit", "Closes Apollo.", |ui| {
                kit::keycaps(ui, "Ctrl+Alt+F12")
            });
        });
        if s != self.settings {
            self.apply(s);
        }
    }

    // --------------------------------------------------------------- Privacy

    /// The screen and the voice: whether each stays here, and where it goes.
    fn goes_out(&self) -> [(bool, String); 2] {
        let p = self.settings.provider();
        let screen = match p.kind {
            Kind::Local | Kind::Demo => (true, "Stays on this PC".to_string()),
            Kind::Api => (false, format!("Goes to {}", p.label)),
            Kind::Plan => (false, "Goes to OpenAI".to_string()),
        };
        let voice = match self.settings.stt.as_str() {
            "" => (true, "Never recorded".to_string()),
            s if speech_is_local(s) => (true, "Stays on this PC".to_string()),
            s if s.starts_with("openai") => (false, "Goes to OpenAI".to_string()),
            _ => (false, "Goes to Google".to_string()),
        };
        [screen, voice]
    }

    fn page_privacy(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "Privacy", "");
        let where_to = self.goes_out();
        kit::sheet(ui, |ui| {
            for ((local, line), (glyph, head)) in where_to
                .iter()
                .zip([(i::EYE, "Your screen and requests"), (i::MIC, "Your voice")])
            {
                kit::row(ui, glyph, if *local { OK } else { WARN }, head, line, |ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(20.0), egui::Sense::hover());
                    let mark = if *local { i::LOCK } else { i::GLOBE };
                    kit::icon(ui.painter(), r.center(), mark, 15.0, if *local { OK } else { WARN });
                });
            }
        });
        kit::sheet(ui, |ui| {
            for (glyph, head, line) in [
                (i::LOCK, "Passwords", "I never read password boxes."),
                (
                    i::KEYBOARD,
                    "Your keys",
                    "Kept by Windows, sent only to their own company.",
                ),
                (i::WINDOW, "This window", "I never see my own windows."),
                (i::HEART, "No tracking", "Nothing about you is collected."),
            ] {
                kit::row(ui, glyph, OK, head, line, |_| {});
            }
        });
        let mut forget = false;
        kit::sheet(ui, |ui| {
            kit::row(
                ui,
                i::EYE,
                ACCENT_LIGHT,
                "Ask me again",
                "Before I look at your screen.",
                |ui| {
                    forget = kit::button(ui, None, "Forget my answers", Feel::Plain).clicked();
                },
            );
            if let Some(n) = &self.models.note {
                ui.label(kit::quiet(n).size(12.5));
            }
        });
        if forget {
            let note = match freefall_client_core::consent::default_path() {
                Some(p) if p.exists() => match std::fs::remove_file(&p) {
                    Ok(()) => "Forgotten. I will ask next time.".to_string(),
                    Err(e) => format!("Couldn't remove it: {e}"),
                },
                _ => "Nothing to forget yet.".to_string(),
            };
            self.models.note = Some(note);
        }
    }

    /// Plain lines: who gets the screen, the text and the voice.
    pub(super) fn privacy_lines(&self) -> Vec<String> {
        let [(_, screen), (_, voice)] = self.goes_out();
        vec![
            format!("What I see: {}.", lower(&screen)),
            format!("What I hear: {}.", lower(&voice)),
        ]
    }

    // ----------------------------------------------------------------- About

    fn page_about(&mut self, ui: &mut egui::Ui) {
        self.page_title(ui, "About", "");
        kit::sheet(ui, |ui| {
            let (text, color) = self.brain_chip();
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::new(46.0, 56.0), egui::Sense::hover());
                pointer::mark(ui.painter(), r.left_top() + Vec2::new(6.0, 5.0), 1.0);
                ui.vertical(|ui| {
                    ui.add_space(6.0);
                    ui.label(kit::title("Apollo for Windows", 17.0));
                    ui.horizontal(|ui| {
                        ui.label(kit::quiet(format!("Version {}", super::release())));
                        let (d, _) = ui.allocate_exact_size(Vec2::splat(9.0), egui::Sense::hover());
                        ui.painter().circle_filled(d.center(), 4.0, color);
                        ui.label(kit::quiet(text));
                    });
                });
            });
        });
        kit::sheet(ui, |ui| self.update_row(ui));
        kit::sheet(ui, |ui| {
            if let Some(dir) = Settings::path().and_then(|p| p.parent().map(std::path::Path::to_path_buf)) {
                kit::row(
                    ui,
                    i::FOLDER,
                    ACCENT_LIGHT,
                    "My files",
                    "Settings, and a history of each session.",
                    |ui| {
                        if kit::button(ui, None, "Open", Feel::Plain).clicked() {
                            let _ = std::process::Command::new("explorer").arg(dir).spawn();
                        }
                    },
                );
            }
            kit::row(
                ui,
                i::REFRESH,
                ACCENT_LIGHT,
                "Setup",
                "Add a brain or ears, or go through the first steps again.",
                |ui| {
                    if kit::button(ui, None, "Start", Feel::Plain).clicked() {
                        self.wizard = Some(wizard::Wizard::default());
                    }
                },
            );
        });
        kit::more(ui, "Details", |ui| {
            kit::sheet(ui, |ui| {
                ui.label(kit::quiet(format!("Model: {}", self.model_line())).size(12.5));
                if let BrainState::Ready { verified, .. } = &self.brain {
                    let line = if *verified {
                        "The brain proved it is the one this app started."
                    } else {
                        "This app did not start the brain it talks to."
                    };
                    ui.label(kit::quiet(line).size(12.5));
                }
                for n in &self.brain_notes {
                    ui.label(kit::quiet(n.trim_start_matches("note: ")).size(12.5));
                }
                ui.hyperlink_to(
                    "Apollo on GitHub",
                    format!("https://github.com/{}", crate::update::REPO),
                );
                ui.hyperlink_to(
                    "Freefall, which Apollo grew out of",
                    "https://github.com/walidboulanouar/freefall",
                );
            });
        });
    }
}

/// The first letter small, names left as they are.
fn lower(text: &str) -> String {
    let mut letters = text.chars();
    letters
        .next()
        .map(|c| c.to_lowercase().chain(letters).collect())
        .unwrap_or_default()
}

/// Lines of small things, each line in the middle. Their width is known from
/// the frame before.
fn centered_wrap(ui: &mut egui::Ui, id: &str, body: impl FnOnce(&mut egui::Ui)) {
    let id = egui::Id::new((id, "width"));
    let used = ui.data(|d| d.get_temp::<f32>(id)).unwrap_or(ui.available_width());
    let room = ui.available_width();
    ui.horizontal(|ui| {
        ui.add_space(((room - used) / 2.0).max(0.0));
        let r = ui
            .vertical(|ui| {
                ui.set_max_width(room);
                ui.horizontal_wrapped(|ui| {
                    ui.spacing_mut().item_spacing = Vec2::new(8.0, 8.0);
                    body(ui);
                })
                .response
                .rect
                .width()
            })
            .inner;
        if (r - used).abs() > 0.5 {
            ui.data_mut(|d| d.insert_temp(id, r));
            ui.ctx().request_repaint();
        }
    });
}

/// A page with nothing on it yet.
fn empty(ui: &mut egui::Ui, glyph: char, head: &str, line: &str) {
    ui.add_space(70.0);
    ui.vertical_centered(|ui| {
        let (r, _) = ui.allocate_exact_size(Vec2::splat(84.0), egui::Sense::hover());
        kit::badge(ui.painter(), r.center(), glyph, 36.0, ACCENT_LIGHT);
        ui.label(kit::title(head, 18.0));
        ui.label(kit::quiet(line).size(14.0));
    });
}

fn spent(secs: f32) -> String {
    match secs {
        s if s < 10.0 => format!("{s:.1} s"),
        s if s < 60.0 => format!("{s:.0} s"),
        s => format!("{} min {:02}", s as u32 / 60, s as u32 % 60),
    }
}

/// An error in words anybody understands; the log keeps the exact one.
pub(super) fn plain_error(e: &str) -> String {
    let line = e.lines().next().unwrap_or_default().trim();
    let low = line.to_ascii_lowercase();
    let has = |words: &[&str]| words.iter().any(|w| low.contains(w));
    if has(&["max_turns", "without finishing"]) {
        return "I tried several times and could not finish. Tell me the next step, or say it another way.".into();
    }
    if has(&["command failed or denied"]) {
        return "One step did not go through, so I stopped.".into();
    }
    if has(&["no_screen", "no frames", "screen capture"]) {
        return "I could not see your screen. Try again in a moment.".into();
    }
    if has(&["connection", "websocket", "timed out", "timeout"]) {
        return "My brain did not answer. Try again in a moment.".into();
    }
    let line = line.strip_prefix("brain error ").unwrap_or(line);
    match line.split_once(": ") {
        Some((code, rest)) if !code.contains(' ') && code.contains('_') => rest.to_string(),
        _ => line.to_string(),
    }
}

fn mode_row(ui: &mut egui::Ui, mode: Mode, on: bool) -> bool {
    let (rect, r) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 54.0), egui::Sense::click());
    r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::RadioButton, true, on, mode_label(mode)));
    let warm = kit::glide(ui.ctx(), r.id.with("warm"), if r.hovered() { 1.0 } else { 0.0 }, 0.16);
    let p = ui.painter();
    let fill = if on { SKY } else { SKY.gamma_multiply(0.6 * warm) };
    p.rect_filled(rect, CornerRadius::same(12), fill);
    let color = if mode == Mode::Drive { OK } else { ACCENT_LIGHT };
    kit::badge(
        p,
        rect.left_center() + Vec2::new(27.0, 0.0),
        mode_glyph(mode),
        16.0,
        color,
    );
    p.text(
        rect.left_top() + Vec2::new(54.0, 9.0),
        Align2::LEFT_TOP,
        mode_label(mode),
        kit::bold(13.5),
        INK,
    );
    p.text(
        rect.left_top() + Vec2::new(54.0, 28.0),
        Align2::LEFT_TOP,
        mode_help(mode),
        FontId::proportional(12.0),
        MUTED,
    );
    if on {
        kit::icon(
            p,
            rect.right_center() - Vec2::new(18.0, 0.0),
            i::CHECK,
            13.0,
            ACCENT_LIGHT,
        );
    }
    let r = r.on_hover_cursor(egui::CursorIcon::PointingHand);
    if r.clicked() {
        ui.close();
    }
    r.clicked()
}

/// A row to pick: a round mark, a title and one line under it. Returns true
/// when clicked.
pub(super) fn choice_row(ui: &mut egui::Ui, on: bool, title: &str, detail: &str) -> bool {
    let back = ui.painter().add(egui::Shape::Noop);
    let pick = ui.id().with(("pick", title));
    let r = egui::Frame::NONE
        .inner_margin(Margin::symmetric(12, 8))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::new(18.0, 18.0), egui::Sense::hover());
                let k = kit::glide(ui.ctx(), pick, if on { 1.0 } else { 0.0 }, 0.22);
                let c = r.center();
                let edge = kit::blend(Color32::from_rgb(178, 196, 210), ACCENT_LIGHT, k);
                ui.painter().circle_stroke(c, 8.0, Stroke::new(1.6_f32, edge));
                ui.painter()
                    .circle_filled(c, 4.8 * kit::spring(k), ACCENT_LIGHT.gamma_multiply(k));
                ui.add_space(2.0);
                ui.vertical(|ui| {
                    ui.spacing_mut().item_spacing.y = 1.0;
                    ui.label(kit::title(title, 13.5));
                    if !detail.is_empty() {
                        ui.label(RichText::new(detail).color(MUTED).size(12.5));
                    }
                });
            });
        })
        .response
        .interact(egui::Sense::click())
        .on_hover_cursor(egui::CursorIcon::PointingHand);
    r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::RadioButton, true, on, title));
    let warm = kit::glide(ui.ctx(), r.id.with("warm"), if r.hovered() { 1.0 } else { 0.0 }, 0.16);
    let fill = if on { SKY } else { SKY.gamma_multiply(0.6 * warm) };
    ui.painter().set(
        back,
        egui::epaint::RectShape::filled(r.rect, CornerRadius::same(12), fill),
    );
    r.clicked()
}

fn key_combo(ui: &mut egui::Ui, id: &str, value: &mut String, keys: &[&str]) {
    egui::ComboBox::from_id_salt(id)
        .selected_text(RichText::new(key_label(value)).font(kit::bold(13.0)))
        .width(170.0)
        .show_ui(ui, |ui| {
            for k in keys {
                ui.selectable_value(value, k.to_string(), key_label(k));
            }
        });
}

/// One step of a task: its mark, its words, how long it took.
fn step_row(ui: &mut egui::Ui, id: egui::Id, step: &Step) {
    ui.horizontal(|ui| {
        kit::step_mark(ui, id, step.took, step.failed);
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if let Some(s) = step.took {
                ui.label(RichText::new(spent(s)).size(12.0).color(kit::FAINT));
            }
            ui.with_layout(egui::Layout::left_to_right(egui::Align::Center), |ui| {
                let (text, color) = if step.took.is_none() {
                    (format!("{}…", step.doing), INK)
                } else {
                    (step.text.clone(), MUTED)
                };
                ui.add(egui::Label::new(RichText::new(text).size(13.5).color(color)).truncate());
            });
        });
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_error_is_told_in_plain_words() {
        for (raw, says) in [
            (
                "max_turns: Stopped after 8 turns without finishing",
                "I tried several times",
            ),
            ("Task stopped: command failed or denied", "One step did not go through"),
            ("test_guard: another window is in front", "another window is in front"),
            ("The talk key is taken.", "The talk key is taken."),
        ] {
            assert!(plain_error(raw).starts_with(says), "{raw}: {}", plain_error(raw));
        }
    }

    #[test]
    fn every_page_opens_from_its_name_and_belongs_somewhere() {
        for page in Page::ALL {
            assert_eq!(Page::from_arg(&format!("{page:?}").to_lowercase()), Some(page));
            assert!(Page::PLACES.contains(&page.place()));
        }
    }
}
