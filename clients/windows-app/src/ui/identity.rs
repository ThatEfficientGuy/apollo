use super::kit::icons as i;
use super::*;
use crate::identity::{Profile, key};
use freefall_client_core::protocol::PlannerContext;

#[derive(Default)]
pub(super) struct Editor {
    id: String,
    profile: Profile,
    pub(super) report: Option<PlannerContext>,
    status: String,
}

impl Editor {
    pub(super) fn show(&mut self, ui: &mut egui::Ui, s: &Settings) {
        let id = key(s);
        if self.id != id {
            match Profile::load(s) {
                Ok(profile) => {
                    self.profile = profile;
                    self.id = id;
                    self.status.clear();
                }
                Err(e) => {
                    ui.label(format!("Cannot read identity.json. {e}"));
                    return;
                }
            }
        }
        let p = &mut self.profile;
        let names = [
            ("How I speak", "Be warm and brief."),
            ("How I work", "Ask before closing a game."),
            ("About you", "My name is Alex. I speak French and English."),
            ("Things to know", "My photos are in D:\\Pictures."),
        ];
        for (n, (name, hint)) in names.iter().enumerate() {
            let usable = n < 2 || s.memory;
            kit::rise(ui, egui::Id::new(("identity", n)), 0.04 * n as f32, |ui| {
                kit::sheet(ui, |ui| {
                    ui.add_enabled_ui(usable, |ui| {
                        let glyph = [i::CHAT, i::SHIELD, i::PERSON, i::IDEA][n];
                        let line = if usable { "" } else { "Turn Memory on to use this." };
                        kit::switch_row(ui, glyph, name, line, &mut p.enabled[n]);
                        ui.add(
                            egui::TextEdit::multiline(&mut p.notes[n])
                                .hint_text(RichText::new(*hint).color(kit::FAINT))
                                .margin(Margin::symmetric(12, 8))
                                .desired_rows(2)
                                .desired_width(f32::INFINITY)
                                .char_limit(2000),
                        );
                    });
                });
            });
        }
        kit::more(ui, "Advanced", |ui| {
            kit::sheet(ui, |ui| {
                kit::switch_row(
                    ui,
                    i::APPS,
                    "Use notes about apps",
                    "The ones under Memory.",
                    &mut p.skills,
                );
                ui.add_enabled_ui(s.memory, |ui| {
                    kit::switch_row(
                        ui,
                        i::HEART,
                        "Use what I remember",
                        "What you like, and recent requests.",
                        &mut p.recall,
                    );
                });
                kit::row(
                    ui,
                    i::CHIP,
                    ACCENT_LIGHT,
                    "Room to think",
                    "In tokens. More needs more memory.",
                    |ui| {
                        ui.add(egui::DragValue::new(&mut p.budget).range(2048..=1048576).speed(128));
                    },
                );
                ui.separator();
                match &self.report {
                    Some(r) => {
                        let used = r.text_tokens.saturating_add(r.image_tokens).saturating_add(r.reserved);
                        ui.label(kit::quiet(format!("Last step: ~{used} of {} tokens", r.budget)).size(12.5));
                        ui.add(egui::ProgressBar::new((used as f32 / r.budget.max(1) as f32).min(1.0)));
                        ui.label(kit::quiet(&r.summary).size(12.0));
                    }
                    None => {
                        ui.label(kit::quiet("Nothing was sent to the model yet.").size(12.5));
                    }
                }
                ui.label(
                    kit::quiet(format!("Saved for {} on this PC. Keep secrets out.", s.provider_spec())).size(12.0),
                );
            });
        });
        ui.add_space(6.0);
        if kit::button(ui, Some(i::CHECK), "Save", kit::Feel::Main).clicked() {
            self.status = match p.save(s) {
                Ok(()) => "Saved. I use it from your next request.".into(),
                Err(e) => format!("Save failed. {e}"),
            };
        }
        ui.label(kit::quiet(&self.status));
    }
}
