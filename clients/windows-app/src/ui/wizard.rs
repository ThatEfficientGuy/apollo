//! First run, in five short steps: hello, what to install, how closely it
//! looks at the screen, how much it may do, and something to try.

use super::kit::{Feel, icons as i};
use super::*;

#[derive(Default)]
pub(super) struct Wizard {
    pub(super) step: usize,
}

const STEPS: usize = 5;

impl App {
    pub(super) fn wizard_ui(&mut self, ctx: &egui::Context) {
        let step = self.wizard.as_ref().map_or(0, |w| w.step);
        let mut go = step as isize;
        egui::TopBottomPanel::bottom("wizard-nav")
            .show_separator_line(false)
            .frame(
                egui::Frame::NONE
                    .fill(kit::GROUND)
                    .inner_margin(Margin::symmetric(28, 18)),
            )
            .show(ctx, |ui| {
                kit::bar(ui, 42.0, |ui| {
                    kit::dots(ui, STEPS, step);
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        let words = match step {
                            0 => "Let's go",
                            1 if self.setup.to_fetch() > 0 && !self.setup.busy() => "Install",
                            s if s + 1 == STEPS => "Finish",
                            _ => "Next",
                        };
                        if kit::sized_button(ui, None, words, Feel::Main, 120.0, 40.0).clicked() {
                            go += 1;
                        }
                        if step > 0 && kit::sized_button(ui, None, "Back", Feel::Plain, 0.0, 40.0).clicked() {
                            go -= 1;
                        }
                    });
                });
            });
        egui::CentralPanel::default()
            .frame(
                egui::Frame::NONE
                    .fill(kit::GROUND)
                    .inner_margin(Margin::symmetric(28, 22)),
            )
            .show(ctx, |ui| {
                egui::ScrollArea::vertical()
                    .id_salt(("wizard", step))
                    .auto_shrink(false)
                    .show(ui, |ui| {
                        let width = (ui.available_width() - 16.0).min(620.0);
                        let side = (ui.available_width() - width) / 2.0;
                        kit::rise(ui, egui::Id::new(("wizard-step", step)), 0.0, |ui| {
                            ui.horizontal_top(|ui| {
                                ui.spacing_mut().item_spacing.x = 0.0;
                                ui.add_space(side.max(0.0));
                                ui.vertical(|ui| {
                                    ui.set_width(width);
                                    ui.spacing_mut().item_spacing.x = 8.0;
                                    self.wizard_step(ui, step);
                                });
                            });
                        });
                    });
            });
        if step == 1 && go == 2 {
            self.setup_start();
        }
        if go != step as isize {
            if go as usize >= STEPS {
                self.wizard_done();
            } else if let Some(w) = &mut self.wizard {
                w.step = go as usize;
            }
        }
    }

    fn wizard_done(&mut self) {
        let mut s = self.settings.clone();
        s.onboarded = true;
        self.apply(s);
        self.wizard = None;
        self.page = Page::Home;
    }

    fn wizard_step(&mut self, ui: &mut egui::Ui, step: usize) {
        let head = |ui: &mut egui::Ui, text: &str, line: &str| {
            ui.vertical_centered(|ui| {
                ui.label(kit::title(text, 26.0));
                ui.label(kit::quiet(line).size(15.0));
            });
            ui.add_space(18.0);
        };
        match step {
            0 => {
                ui.add_space(26.0);
                ui.vertical_centered(|ui| {
                    let t = ui.input(|i| i.time) as f32;
                    kit::hero(ui, 170.0, pointer::State::Idle, 9.0, t);
                    ui.ctx().request_repaint_after(Duration::from_millis(33));
                });
                ui.add_space(14.0);
                head(ui, "Hi, I'm Apollo", "Tell me what you want. I do it on your computer.");
                ui.columns(3, |cols| {
                    for (n, (col, (glyph, word))) in cols
                        .iter_mut()
                        .zip([(i::MIC, "You talk"), (i::EYE, "I look"), (i::POINTER, "I do it")])
                        .enumerate()
                    {
                        kit::rise(col, egui::Id::new(("hello", n)), 0.25 + 0.14 * n as f32, |ui| {
                            ui.vertical_centered(|ui| {
                                let (r, _) = ui.allocate_exact_size(Vec2::splat(56.0), egui::Sense::hover());
                                kit::badge(ui.painter(), r.center(), glyph, 26.0, ACCENT_LIGHT);
                                ui.label(kit::title(word, 14.5));
                            });
                        });
                    }
                });
            }
            1 => {
                head(
                    ui,
                    "What should I install?",
                    "I ticked what I recommend. Tick more if you like.",
                );
                self.setup_body(ui);
                kit::more(ui, "Use an online model or my ChatGPT plan instead", |ui| {
                    self.models_body(ui)
                });
            }
            2 => {
                head(
                    ui,
                    "How closely should I look?",
                    "You can change this at any time, under Brain.",
                );
                self.setup_strip(ui);
                self.detail_choice(ui);
                self.banner(ui);
            }
            3 => {
                head(ui, "How much may I do?", "You can change this at any time.");
                self.setup_strip(ui);
                self.mode_choice(ui);
            }
            _ => {
                if self.setup.busy() {
                    head(
                        ui,
                        "Almost ready",
                        "I tell you when the download is done. Then try one of these.",
                    );
                } else {
                    head(ui, "You're ready", "Try one of these.");
                }
                self.setup_strip(ui);
                kit::sheet(ui, |ui| {
                    let talk = key_label(&self.settings.talk_key);
                    kit::row(
                        ui,
                        i::MIC,
                        ACCENT_LIGHT,
                        "“What time is it?”",
                        "Hold these keys and say it.",
                        |ui| {
                            kit::keycaps(ui, &talk);
                        },
                    );
                    let ask = key_label(&self.settings.ask_key);
                    kit::row(
                        ui,
                        i::CHAT,
                        ACCENT_LIGHT,
                        "“Open YouTube”",
                        "Press these keys and type it.",
                        |ui| {
                            kit::keycaps(ui, &ask);
                        },
                    );
                    kit::row(
                        ui,
                        i::STOP,
                        DANGER,
                        "Something wrong?",
                        "Press Esc twice. I stop.",
                        |ui| {
                            kit::keycaps(ui, "Esc+Esc");
                        },
                    );
                });
            }
        }
    }
}
