//! Shared look and small widgets.

use super::*;

/// Amber: waiting on the user, paused.
pub(super) const WARN: Color32 = Color32::from_rgb(232, 163, 59);

/// Windows' own fonts, in place of egui's bundled ones (their OFL and Ubuntu
/// font licenses are not among the licenses the project accepts): Segoe UI
/// for text, Segoe UI Symbol and Emoji for symbols, Consolas for monospace.
/// The first file found in each list is used; Windows 10 and 11 have all.
pub(super) fn system_fonts(look: &crate::look::Look) -> egui::FontDefinitions {
    let dir = std::env::var_os("WINDIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| "C:\\Windows".into())
        .join("Fonts");
    let mut fonts = egui::FontDefinitions::empty();
    let mut add = |family: egui::FontFamily, files: &[&str]| {
        for file in files {
            if let Ok(bytes) = std::fs::read(dir.join(file)) {
                let name = file.to_string();
                fonts
                    .font_data
                    .entry(name.clone())
                    .or_insert_with(|| Arc::new(egui::FontData::from_owned(bytes)));
                fonts.families.entry(family.clone()).or_default().push(name);
            }
        }
    };
    let text = ["segoeui.ttf", "arial.ttf", "seguisym.ttf", "seguiemj.ttf"];
    add(egui::FontFamily::Proportional, &text);
    add(
        egui::FontFamily::Name(kit::BOLD.into()),
        &[
            "seguisb.ttf",
            "segoeuib.ttf",
            "segoeui.ttf",
            "arial.ttf",
            "seguisym.ttf",
        ],
    );
    add(
        egui::FontFamily::Name(kit::ICONS.into()),
        &["segmdl2.ttf", "SegoeIcons.ttf", "seguisym.ttf", "segoeui.ttf"],
    );
    // His messages, in the font the user chose for them.
    let (normal, bold) = look.files();
    add(
        egui::FontFamily::Name(message::LETTERS.into()),
        &[normal, "segoeui.ttf", "arial.ttf", "seguisym.ttf", "seguiemj.ttf"],
    );
    add(
        egui::FontFamily::Name(message::BOLD.into()),
        &[
            bold,
            "seguisb.ttf",
            "segoeuib.ttf",
            "arial.ttf",
            "seguisym.ttf",
            "seguiemj.ttf",
        ],
    );
    add(
        egui::FontFamily::Monospace,
        &["consola.ttf", "cour.ttf", "segoeui.ttf", "seguisym.ttf"],
    );
    fonts
}

pub(super) fn style(ctx: &egui::Context) {
    ctx.set_fonts(system_fonts(&Default::default()));
    // Light, whatever Windows' own theme: the light blue design is one look,
    // so controls never mix with a dark Windows theme.
    ctx.set_theme(egui::ThemePreference::Light);
    ctx.all_styles_mut(|s| {
        s.visuals = egui::Visuals::light();
        s.visuals.override_text_color = Some(INK);
        s.visuals.extreme_bg_color = Color32::WHITE; // text fields
        s.visuals.faint_bg_color = SURFACE;
        s.visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, CARD_EDGE);
        s.visuals.widgets.inactive.weak_bg_fill = Color32::from_rgb(238, 244, 248);
        s.visuals.widgets.inactive.bg_fill = Color32::from_rgb(238, 244, 248);
        s.visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, CARD_EDGE);
        s.visuals.widgets.hovered.weak_bg_fill = Color32::from_rgb(222, 238, 249);
        s.visuals.widgets.hovered.bg_fill = Color32::from_rgb(222, 238, 249);
        s.visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, Color32::from_rgb(159, 210, 242));
        s.visuals.widgets.active.weak_bg_fill = Color32::from_rgb(207, 230, 246);
        s.visuals.widgets.active.bg_fill = Color32::from_rgb(207, 230, 246);
        s.spacing.item_spacing = Vec2::new(8.0, 7.0);
        s.spacing.button_padding = Vec2::new(14.0, 6.0);
        s.spacing.interact_size.y = 30.0;
        s.spacing.icon_width = 18.0;
        s.spacing.icon_width_inner = 11.0;
        s.text_styles.insert(egui::TextStyle::Body, FontId::proportional(13.5));
        s.text_styles
            .insert(egui::TextStyle::Button, FontId::proportional(13.5));
        s.text_styles.insert(egui::TextStyle::Small, FontId::proportional(12.0));
        s.visuals.selection.bg_fill = SKY;
        s.visuals.selection.stroke = Stroke::new(1.0_f32, ACCENT);
        s.visuals.hyperlink_color = ACCENT;
        s.visuals.panel_fill = CARD;
        s.visuals.window_fill = CARD;
        s.visuals.window_stroke = Stroke::new(1.0_f32, CARD_EDGE);
        let r = CornerRadius::same(10);
        s.visuals.widgets.inactive.corner_radius = r;
        s.visuals.widgets.hovered.corner_radius = r;
        s.visuals.widgets.active.corner_radius = r;
        s.visuals.widgets.noninteractive.corner_radius = r;
    });
}

pub(super) fn primary_button(text: &str) -> egui::Button<'_> {
    egui::Button::new(RichText::new(text).font(kit::bold(13.5)).color(Color32::WHITE))
        .fill(ACCENT)
        .corner_radius(CornerRadius::same(17))
        .min_size(Vec2::new(0.0, 34.0))
}

pub(super) fn section(ui: &mut egui::Ui, title: &str) {
    ui.add_space(12.0);
    ui.label(kit::title(title, 15.0));
}

pub(super) fn card(ui: &mut egui::Ui, edge: Color32, body: impl FnOnce(&mut egui::Ui)) {
    egui::Frame::NONE
        .fill(CARD)
        .stroke(Stroke::new(1.2_f32, edge.gamma_multiply(0.7)))
        .shadow(kit::soft_shadow(0.2))
        .corner_radius(CornerRadius::same(16))
        .inner_margin(Margin::symmetric(18, 14))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            body(ui)
        });
    ui.add_space(6.0);
}

/// `{"via":"dry-run","planned":["move 640 360","down left",...]}` → a short line.
pub(super) fn summarize_observed(json: &str) -> String {
    let v: serde_json::Value = serde_json::from_str(json).unwrap_or_default();
    let via = v.get("via").and_then(|x| x.as_str()).unwrap_or("");
    let planned: Vec<String> = v
        .get("planned")
        .and_then(|p| p.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(str::to_string)).collect())
        .unwrap_or_default();
    match (via, planned.is_empty()) {
        ("dry-run", false) => format!("would {}", planned.join(", ")),
        (via, _) => via.to_string(),
    }
}

/// `text` cut to `max` characters, with an ellipsis when cut.
pub(super) fn short(text: &str, max: usize) -> String {
    let text = text.trim();
    if text.chars().count() <= max {
        return text.to_string();
    }
    let cut: String = text.chars().take(max.saturating_sub(1)).collect();
    format!("{}…", cut.trim_end())
}

pub(super) fn motion(ctx: &egui::Context) -> bool {
    ctx.style().animation_time > 0.0
}

pub(super) fn busy_indicator(ui: &mut egui::Ui) {
    if motion(ui.ctx()) {
        ui.spinner();
    } else {
        ui.label(RichText::new("…").color(ACCENT));
    }
}
