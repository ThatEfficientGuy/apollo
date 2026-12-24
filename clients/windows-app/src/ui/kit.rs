//! The look of the window, in parts: icons, type, motion, cards, switches.
//! Every page is made of these, so all of them move and answer alike.
//!
//! Motion follows Windows' own timing (Microsoft's motion guidance): what
//! comes in slows down as it arrives, in about a quarter of a second, and
//! nothing moves when Windows' animations are turned off.

use super::*;

/// Behind the cards.
pub(super) const GROUND: Color32 = Color32::from_rgb(245, 249, 253);
/// Text and icons that only help.
pub(super) const FAINT: Color32 = Color32::from_rgb(139, 156, 170);

/// Code points of Windows' icon font (Segoe MDL2 Assets, on 10 and 11).
pub(super) mod icons {
    pub const HOME: char = '\u{E80F}';
    pub const CLOCK: char = '\u{E81C}';
    pub const IDEA: char = '\u{EA80}';
    pub const GEAR: char = '\u{E713}';
    pub const MIC: char = '\u{E720}';
    pub const CHIP: char = '\u{E950}';
    pub const SHIELD: char = '\u{EA18}';
    pub const KEYBOARD: char = '\u{E765}';
    pub const LOCK: char = '\u{E72E}';
    pub const INFO: char = '\u{E946}';
    pub const BACK: char = '\u{E72B}';
    pub const NEXT: char = '\u{E76C}';
    pub const DOWN: char = '\u{E70D}';
    pub const CHECK: char = '\u{E73E}';
    pub const CROSS: char = '\u{E711}';
    pub const COPY: char = '\u{E8C8}';
    pub const STOP: char = '\u{E71A}';
    pub const UP: char = '\u{E74A}';
    pub const SEND: char = '\u{E724}';
    pub const DELETE: char = '\u{E74D}';
    pub const PENCIL: char = '\u{E70F}';
    pub const GLOBE: char = '\u{E774}';
    pub const MUSIC: char = '\u{EC4F}';
    pub const TIMER: char = '\u{E916}';
    pub const EYE: char = '\u{E7B3}';
    pub const POINTER: char = '\u{E8B0}';
    pub const WINDOW: char = '\u{E737}';
    pub const REFRESH: char = '\u{E72C}';
    pub const PERSON: char = '\u{E77B}';
    pub const CARD: char = '\u{E8C7}';
    pub const FOLDER: char = '\u{E8B7}';
    pub const POWER: char = '\u{E7E8}';
    pub const HELP: char = '\u{E897}';
    pub const HEART: char = '\u{EB51}';
    pub const WARNING: char = '\u{E7BA}';
    pub const APPS: char = '\u{E71D}';
    pub const CHAT: char = '\u{E8BD}';
}
use icons as i;

pub(super) const ICONS: &str = "icons";
pub(super) const BOLD: &str = "bold";

fn icon_font(size: f32) -> FontId {
    FontId::new(size, egui::FontFamily::Name(ICONS.into()))
}

pub(super) fn bold(size: f32) -> FontId {
    FontId::new(size, egui::FontFamily::Name(BOLD.into()))
}

pub(super) fn title(text: impl Into<String>, size: f32) -> RichText {
    RichText::new(text).font(bold(size)).color(INK)
}

pub(super) fn quiet(text: impl Into<String>) -> RichText {
    RichText::new(text).color(MUTED).size(13.0)
}

pub(super) fn icon(p: &egui::Painter, at: Pos2, glyph: char, size: f32, color: Color32) {
    p.text(at, Align2::CENTER_CENTER, glyph, icon_font(size), color);
}

// ---------------------------------------------------------------- motion

/// Arrives fast and settles.
pub(super) fn ease(k: f32) -> f32 {
    1.0 - (1.0 - k.clamp(0.0, 1.0)).powi(4)
}

/// Goes a little past the end and comes back.
pub(super) fn spring(k: f32) -> f32 {
    let k = k.clamp(0.0, 1.0) - 1.0;
    1.0 + 2.4 * k * k * k + 1.4 * k * k
}

fn mix(a: f32, b: f32, k: f32) -> f32 {
    a + (b - a) * k
}

pub(super) fn blend(a: Color32, b: Color32, k: f32) -> Color32 {
    let m = |x: u8, y: u8| mix(f32::from(x), f32::from(y), k.clamp(0.0, 1.0)).round() as u8;
    Color32::from_rgba_premultiplied(m(a.r(), b.r()), m(a.g(), b.g()), m(a.b(), b.b()), m(a.a(), b.a()))
}

/// `to`, reached smoothly from wherever it is now.
pub(super) fn glide(ctx: &egui::Context, id: egui::Id, to: f32, secs: f32) -> f32 {
    if !motion(ctx) {
        return to;
    }
    let now = ctx.input(|i| i.time);
    let (mut from, mut goal, mut at) = ctx
        .data(|d| d.get_temp::<(f32, f32, f64)>(id))
        .unwrap_or((to, to, now - 10.0));
    let value = |from: f32, goal: f32, at: f64| mix(from, goal, ease((now - at) as f32 / secs));
    if goal != to {
        (from, goal, at) = (value(from, goal, at), to, now);
    }
    ctx.data_mut(|d| d.insert_temp(id, (from, goal, at)));
    if now - at < f64::from(secs) {
        ctx.request_repaint();
    }
    value(from, goal, at)
}

/// 0 to 1 since something came on screen, `delay` later than its neighbours.
pub(super) fn arrive(ctx: &egui::Context, id: egui::Id, delay: f32, secs: f32) -> f32 {
    if !motion(ctx) {
        return 1.0;
    }
    let now = ctx.input(|i| i.time);
    let (mut first, last) = ctx.data(|d| d.get_temp::<(f64, f64)>(id)).unwrap_or((now, now));
    if now - last > 4.0 {
        first = now; // it was gone
    }
    ctx.data_mut(|d| d.insert_temp(id, (first, now)));
    let k = ((now - first) as f32 - delay) / secs;
    if k < 1.0 {
        ctx.request_repaint();
    }
    k.clamp(0.0, 1.0)
}

/// `body`, risen into place and faded in.
pub(super) fn rise(ui: &mut egui::Ui, id: egui::Id, delay: f32, body: impl FnOnce(&mut egui::Ui)) {
    let k = ease(arrive(ui.ctx(), id, delay, 0.32));
    ui.scope(|ui| {
        ui.set_opacity(k);
        if k < 1.0 {
            ui.add_space(14.0 * (1.0 - k));
        }
        body(ui);
    });
}

/// How much the pointer is over something, 0 to 1, and pressed.
fn warmth(ui: &egui::Ui, r: &egui::Response) -> f32 {
    let over = r.hovered() || r.has_focus();
    glide(ui.ctx(), r.id.with("warm"), if over { 1.0 } else { 0.0 }, 0.18)
}

fn sink(ui: &egui::Ui, r: &egui::Response) -> f32 {
    let down = r.is_pointer_button_down_on();
    glide(ui.ctx(), r.id.with("down"), if down { 1.0 } else { 0.0 }, 0.12)
}

// ----------------------------------------------------------------- cards

pub(super) fn soft_shadow(k: f32) -> egui::Shadow {
    egui::Shadow {
        offset: [0, 2 + (3.0 * k) as i8],
        blur: 12 + (10.0 * k) as u8,
        spread: 0,
        color: Color32::from_rgba_unmultiplied(30, 80, 120, 14 + (16.0 * k) as u8),
    }
}

/// A white card.
pub(super) fn sheet(ui: &mut egui::Ui, body: impl FnOnce(&mut egui::Ui)) {
    egui::Frame::NONE
        .fill(CARD)
        .stroke(Stroke::new(1.0_f32, CARD_EDGE.gamma_multiply(0.7)))
        .shadow(soft_shadow(0.0))
        .corner_radius(CornerRadius::same(16))
        .inner_margin(Margin::symmetric(18, 15))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            body(ui)
        });
    ui.add_space(10.0);
}

/// An icon in a round tint.
pub(super) fn badge(p: &egui::Painter, c: Pos2, glyph: char, r: f32, color: Color32) {
    p.circle_filled(c, r, blend(CARD, color, 0.13));
    icon(p, c, glyph, r * 0.95, color);
}

fn say(ui: &egui::Ui, text: &str, font: FontId, color: Color32, width: f32, rows: usize) -> Arc<egui::Galley> {
    let mut job = egui::text::LayoutJob::simple(text.to_string(), font, color, width);
    job.wrap.max_rows = rows;
    ui.fonts(|f| f.layout_job(job))
}

pub(super) struct Tile<'a> {
    pub glyph: char,
    pub title: &'a str,
    pub detail: &'a str,
    pub on: bool,
    pub color: Color32,
}

impl Tile<'_> {
    /// A card to press: an icon, a title and a line. It lifts under the
    /// pointer and sinks when pressed; the chosen one gets a check.
    pub fn show(&self, ui: &mut egui::Ui, size: Vec2, chooses: bool) -> egui::Response {
        let (rect, r) = ui.allocate_exact_size(size, egui::Sense::click());
        r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::Button, true, self.on, self.title));
        let (warm, down) = (warmth(ui, &r), sink(ui, &r));
        let on = glide(ui.ctx(), r.id.with("on"), if self.on { 1.0 } else { 0.0 }, 0.22);
        let rect = rect.translate(Vec2::new(0.0, down * 1.5 - warm * 1.5));
        let p = ui.painter();
        let round = CornerRadius::same(16);
        p.add(soft_shadow(warm * (1.0 - down)).as_shape(rect, round));
        p.rect_filled(rect, round, blend(CARD, SKY, on * 0.75 + warm * 0.2));
        let edge = blend(
            blend(CARD_EDGE.gamma_multiply(0.7), Color32::from_rgb(159, 210, 242), warm),
            ACCENT_LIGHT,
            on,
        );
        p.rect_stroke(rect, round, Stroke::new(1.0 + 0.6 * on, edge), egui::StrokeKind::Inside);
        let tall = size.y >= 104.0;
        let at = if tall {
            rect.left_top() + Vec2::new(34.0, 34.0)
        } else {
            rect.left_center() + Vec2::new(36.0, 0.0)
        };
        badge(p, at, self.glyph, 18.0 + warm * 1.2, self.color);
        let left = if tall { rect.left() + 17.0 } else { at.x + 32.0 };
        let width = rect.right() - left - if chooses || !tall { 34.0 } else { 14.0 };
        let head = say(ui, self.title, bold(15.0), INK, width, 1);
        let line = say(ui, self.detail, FontId::proportional(12.5), MUTED, width, 2);
        let high = head.size().y
            + if self.detail.is_empty() {
                0.0
            } else {
                line.size().y + 1.0
            };
        let top = if tall {
            rect.top() + 61.0
        } else {
            rect.center().y - high / 2.0
        };
        let next = top + head.size().y + 1.0;
        p.galley(Pos2::new(left, top), head, INK);
        p.galley(Pos2::new(left, next), line, MUTED);
        if chooses {
            if on > 0.01 {
                let c = if tall {
                    rect.right_top() + Vec2::new(-24.0, 24.0)
                } else {
                    rect.right_center() + Vec2::new(-24.0, 0.0)
                };
                p.circle_filled(c, 10.0 * spring(on), ACCENT_LIGHT);
                icon(p, c, i::CHECK, 11.0 * on, Color32::WHITE);
            }
        } else if !tall {
            let c = rect.right_center() + Vec2::new(-20.0 + warm * 3.0, 0.0);
            icon(p, c, i::NEXT, 10.0, blend(FAINT, ACCENT, warm));
        }
        r.on_hover_cursor(egui::CursorIcon::PointingHand)
    }
}

/// Tiles side by side, `per_row` at a time. The one pressed, if any.
pub(super) fn grid(ui: &mut egui::Ui, tiles: &[Tile], per_row: usize, height: f32, chooses: bool) -> Option<usize> {
    let mut hit = None;
    let gap = 12.0;
    let w = (ui.available_width() - gap * (per_row as f32 - 1.0)) / per_row as f32;
    for (n, row) in tiles.chunks(per_row).enumerate() {
        let id = ui.id().with(("row", n));
        rise(ui, id, 0.04 * n as f32, |ui| {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                for (k, tile) in row.iter().enumerate() {
                    if tile.show(ui, Vec2::new(w, height), chooses).clicked() {
                        hit = Some(n * per_row + k);
                    }
                }
            });
        });
        ui.add_space(gap - ui.spacing().item_spacing.y);
    }
    hit
}

/// A strip of a set height, its things in the middle of it.
pub(super) fn bar(ui: &mut egui::Ui, high: f32, body: impl FnOnce(&mut egui::Ui)) {
    let size = Vec2::new(ui.available_width(), high);
    let (rect, _) = ui.allocate_exact_size(size, egui::Sense::hover());
    let middle = egui::Layout::left_to_right(egui::Align::Center);
    ui.scope_builder(egui::UiBuilder::new().max_rect(rect).layout(middle), body);
}

/// A row with an icon, two short texts, and whatever goes on the right.
pub(super) fn row(
    ui: &mut egui::Ui,
    glyph: char,
    color: Color32,
    head: &str,
    line: &str,
    right: impl FnOnce(&mut egui::Ui),
) {
    const HIGH: f32 = 42.0;
    let at = ui.cursor().min;
    let full = egui::Rect::from_min_size(at, Vec2::new(ui.available_width(), HIGH));
    let side = egui::Layout::right_to_left(egui::Align::Center);
    let used = ui
        .new_child(
            egui::UiBuilder::new()
                .max_rect(full)
                .layout(side)
                .id_salt(("right", head)),
        )
        .scope(|ui| {
            right(ui);
            ui.min_rect().width()
        })
        .inner;
    let left = at.x + 48.0;
    let width = (full.right() - used - 12.0 - left).max(60.0);
    let head = say(ui, head, bold(14.0), INK, width, 3);
    let line = say(ui, line, FontId::proportional(12.5), MUTED, width, 3);
    let gap = if line.text().is_empty() {
        0.0
    } else {
        line.size().y + 1.0
    };
    let high = head.size().y + gap;
    let (rect, _) = ui.allocate_exact_size(Vec2::new(full.width(), HIGH.max(high + 6.0)), egui::Sense::hover());
    let p = ui.painter();
    badge(p, Pos2::new(at.x + 18.0, rect.top() + HIGH / 2.0), glyph, 17.0, color);
    let top = if high <= HIGH {
        rect.top() + (HIGH - high) / 2.0
    } else {
        rect.top() + 3.0
    };
    let next = top + head.size().y + 1.0;
    p.galley(Pos2::new(left, top), head, INK);
    if gap > 0.0 {
        p.galley(Pos2::new(left, next), line, MUTED);
    }
}

/// A box to type in.
pub(super) fn field<'a>(text: &'a mut String, hint: &str) -> egui::TextEdit<'a> {
    egui::TextEdit::singleline(text)
        .hint_text(RichText::new(hint).color(FAINT))
        .margin(Margin::symmetric(12, 8))
}

/// A switch that slides. True when it changed.
pub(super) fn switch(ui: &mut egui::Ui, on: &mut bool, name: &str) -> bool {
    let (rect, r) = ui.allocate_exact_size(Vec2::new(44.0, 26.0), egui::Sense::click());
    let enabled = ui.is_enabled();
    r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::Checkbox, enabled, *on, name));
    let changed = r.clicked();
    if changed {
        *on = !*on;
    }
    let k = glide(ui.ctx(), r.id.with("on"), if *on { 1.0 } else { 0.0 }, 0.24);
    let warm = warmth(ui, &r);
    let p = ui.painter();
    let off = Color32::from_rgb(202, 214, 224);
    p.rect_filled(rect, CornerRadius::same(13), blend(off, ACCENT_LIGHT, k));
    let c = Pos2::new(mix(rect.left() + 13.0, rect.right() - 13.0, k), rect.center().y);
    p.circle_filled(c + Vec2::new(0.0, 1.0), 10.0, Color32::from_black_alpha(26));
    p.circle_filled(c, 9.6 + warm * 0.7, Color32::WHITE);
    r.on_hover_cursor(egui::CursorIcon::PointingHand);
    changed
}

/// A row that is a switch.
pub(super) fn switch_row(ui: &mut egui::Ui, glyph: char, head: &str, line: &str, on: &mut bool) -> bool {
    let mut changed = false;
    row(ui, glyph, ACCENT_LIGHT, head, line, |ui| changed = switch(ui, on, head));
    changed
}

/// Two to four words to pick one of; the pick slides under them.
pub(super) fn segments(ui: &mut egui::Ui, id: &str, names: &[&str], at: usize) -> Option<usize> {
    let font = bold(13.0);
    let widths: Vec<f32> = names
        .iter()
        .map(|n| say(ui, n, font.clone(), INK, f32::INFINITY, 1).size().x + 32.0)
        .collect();
    let (rect, _) = ui.allocate_exact_size(Vec2::new(widths.iter().sum::<f32>() + 8.0, 36.0), egui::Sense::hover());
    let id = ui.id().with(id);
    let before = |n: usize| rect.left() + 4.0 + widths[..n].iter().sum::<f32>();
    let x = glide(ui.ctx(), id.with("x"), before(at) - rect.left(), 0.26) + rect.left();
    let w = glide(ui.ctx(), id.with("w"), widths[at], 0.26);
    let p = ui.painter().clone();
    p.rect_filled(rect, CornerRadius::same(18), Color32::from_rgb(231, 240, 247));
    let pick = egui::Rect::from_min_size(Pos2::new(x, rect.top() + 4.0), Vec2::new(w, 28.0));
    p.add(soft_shadow(0.2).as_shape(pick, CornerRadius::same(14)));
    p.rect_filled(pick, CornerRadius::same(14), CARD);
    let mut hit = None;
    for (n, name) in names.iter().enumerate() {
        let cell = egui::Rect::from_min_size(Pos2::new(before(n), rect.top()), Vec2::new(widths[n], 36.0));
        let r = ui.interact(cell, id.with(n), egui::Sense::click());
        r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::RadioButton, true, n == at, *name));
        p.text(
            cell.center(),
            Align2::CENTER_CENTER,
            name,
            font.clone(),
            if n == at { INK } else { MUTED },
        );
        if r.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() && n != at {
            hit = Some(n);
        }
    }
    hit
}

// --------------------------------------------------------------- buttons

#[derive(Clone, Copy, PartialEq)]
pub(super) enum Feel {
    Main,
    Plain,
    Danger,
}

/// A round-ended button, with an icon when `glyph` is given.
pub(super) fn button(ui: &mut egui::Ui, glyph: Option<char>, text: &str, feel: Feel) -> egui::Response {
    sized_button(ui, glyph, text, feel, 0.0, 36.0)
}

pub(super) fn sized_button(
    ui: &mut egui::Ui,
    glyph: Option<char>,
    text: &str,
    feel: Feel,
    min: f32,
    high: f32,
) -> egui::Response {
    let enabled = ui.is_enabled();
    let words = say(ui, text, bold(13.5), INK, f32::INFINITY, 1);
    let lead = if glyph.is_some() && !text.is_empty() { 22.0 } else { 0.0 };
    let body = words.size().x + lead;
    let w = if text.is_empty() { high } else { (body + 34.0).max(min) };
    let (rect, r) = ui.allocate_exact_size(Vec2::new(w, high), egui::Sense::click());
    r.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, enabled, text));
    let (warm, down) = (warmth(ui, &r), sink(ui, &r));
    let rect = rect.shrink(down * 1.2);
    let (fill, ink) = match feel {
        Feel::Main => (blend(ACCENT, Color32::from_rgb(22, 113, 173), warm), Color32::WHITE),
        Feel::Plain => (
            blend(Color32::from_rgb(234, 242, 248), Color32::from_rgb(218, 234, 246), warm),
            INK,
        ),
        Feel::Danger => (
            blend(Color32::from_rgb(253, 238, 237), Color32::from_rgb(249, 219, 217), warm),
            Color32::from_rgb(178, 55, 51),
        ),
    };
    let p = ui.painter();
    p.rect_filled(rect, CornerRadius::same((high / 2.0) as u8), fill);
    let x = rect.center().x - body / 2.0;
    if let Some(g) = glyph {
        let at = if text.is_empty() {
            rect.center()
        } else {
            Pos2::new(x + 7.0, rect.center().y)
        };
        icon(p, at, g, 13.5, ink);
    }
    p.galley_with_override_text_color(Pos2::new(x + lead, rect.center().y - words.size().y / 2.0), words, ink);
    r.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// Something to say, ready to press.
pub(super) fn chip(ui: &mut egui::Ui, glyph: char, text: &str) -> egui::Response {
    let words = say(ui, text, FontId::proportional(13.5), INK, 300.0, 1);
    let (rect, r) = ui.allocate_exact_size(Vec2::new(words.size().x + 50.0, 36.0), egui::Sense::click());
    r.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, text));
    let (warm, down) = (warmth(ui, &r), sink(ui, &r));
    let rect = rect.translate(Vec2::new(0.0, down - warm));
    let p = ui.painter();
    let round = CornerRadius::same(18);
    p.add(soft_shadow(warm * 0.6).as_shape(rect, round));
    p.rect_filled(rect, round, blend(CARD, SKY, warm));
    p.rect_stroke(
        rect,
        round,
        Stroke::new(1.0_f32, blend(CARD_EDGE.gamma_multiply(0.8), ACCENT_LIGHT, warm * 0.7)),
        egui::StrokeKind::Inside,
    );
    icon(p, rect.left_center() + Vec2::new(20.0, 0.0), glyph, 13.5, ACCENT_LIGHT);
    p.galley(
        Pos2::new(rect.left() + 34.0, rect.center().y - words.size().y / 2.0),
        words,
        INK,
    );
    r.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// Keys, drawn as keys.
pub(super) fn keycaps(ui: &mut egui::Ui, keys: &str) {
    let turned = ui.layout().prefer_right_to_left();
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 5.0;
        let mut keys: Vec<&str> = keys.split('+').collect();
        if turned {
            keys.reverse();
        }
        for key in keys {
            let words = say(ui, key, bold(12.5), INK, f32::INFINITY, 1);
            let (rect, _) =
                ui.allocate_exact_size(Vec2::new((words.size().x + 18.0).max(30.0), 28.0), egui::Sense::hover());
            let p = ui.painter();
            let round = CornerRadius::same(7);
            p.rect_filled(
                rect.translate(Vec2::new(0.0, 2.0)),
                round,
                Color32::from_rgb(201, 218, 231),
            );
            p.rect_filled(rect, round, CARD);
            p.rect_stroke(
                rect,
                round,
                Stroke::new(1.0_f32, Color32::from_rgb(201, 218, 231)),
                egui::StrokeKind::Inside,
            );
            p.galley(rect.center() - words.size() / 2.0, words, INK);
        }
    });
}

/// "More options": closed until pressed, with a chevron that turns.
pub(super) fn more(ui: &mut egui::Ui, name: &str, body: impl FnOnce(&mut egui::Ui)) {
    let id = ui.id().with(("more", name));
    let mut open = ui.data(|d| d.get_temp::<bool>(id)).unwrap_or(false);
    let words = say(ui, name, bold(13.0), MUTED, f32::INFINITY, 1);
    let (rect, r) = ui.allocate_exact_size(Vec2::new(words.size().x + 30.0, 30.0), egui::Sense::click());
    r.widget_info(|| egui::WidgetInfo::selected(egui::WidgetType::CollapsingHeader, true, open, name));
    if r.clicked() {
        open = !open;
        ui.data_mut(|d| d.insert_temp(id, open));
    }
    let warm = warmth(ui, &r);
    let k = glide(ui.ctx(), id.with("k"), if open { 1.0 } else { 0.0 }, 0.22);
    let ink = blend(MUTED, ACCENT, warm);
    let c = rect.left_center() + Vec2::new(8.0, 0.0);
    let turn = egui::emath::Rot2::from_angle(k * std::f32::consts::FRAC_PI_2);
    let at = |x: f32, y: f32| c + turn * Vec2::new(x, y);
    let line = Stroke::new(1.7_f32, ink);
    ui.painter().line_segment([at(-2.0, -4.0), at(2.0, 0.0)], line);
    ui.painter().line_segment([at(2.0, 0.0), at(-2.0, 4.0)], line);
    ui.painter().galley_with_override_text_color(
        Pos2::new(rect.left() + 22.0, rect.center().y - words.size().y / 2.0),
        words,
        ink,
    );
    r.on_hover_cursor(egui::CursorIcon::PointingHand);
    if open {
        rise(ui, id.with("in"), 0.0, body);
    } else {
        ui.data_mut(|d| d.remove::<(f64, f64)>(id.with("in")));
    }
}

// ------------------------------------------------------------- the cloud

/// Freefall itself, in the middle of Home: it breathes, rings while it
/// listens, turns while it works, counts down while it waits for a yes, and
/// bursts when it is done. Pressed, it listens.
pub(super) fn hero(ui: &mut egui::Ui, size: f32, state: pointer::State, since: f32, t: f32) -> egui::Response {
    use pointer::State;
    let (rect, r) = ui.allocate_exact_size(Vec2::splat(size + 44.0), egui::Sense::click());
    r.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, "Listen"));
    let (warm, down) = (warmth(ui, &r), sink(ui, &r));
    let p = ui.painter();
    let moving = motion(ui.ctx());
    let t = if moving { t } else { 0.0 };
    let k = size / 150.0;
    let c = rect.center() + Vec2::new(0.0, (t * 1.6).sin() * 2.5 * k);
    let breath = (t * 1.6).sin() * 0.5 + 0.5;
    let radius = size * 0.5 * (1.0 + 0.012 * breath + 0.03 * warm - 0.035 * down);
    let (tone, _, _) = state.tone();
    let rings = |level: f32| {
        for n in 0..3 {
            let life = if moving {
                (t * 0.55 + n as f32 / 3.0).fract()
            } else {
                n as f32 / 3.0
            };
            let out = radius + 20.0 * k * life * (0.75 + level * 1.4);
            p.circle_stroke(
                c,
                out,
                Stroke::new(2.2 * k, tone.gamma_multiply((1.0 - life) * (0.35 + 0.5 * level))),
            );
        }
    };
    let arc = |from: f32, part: f32, r: f32, w: f32, color: Color32| {
        let pts = (0..=48)
            .map(|j| c + Vec2::angled(from + std::f32::consts::TAU * part * j as f32 / 48.0) * r)
            .collect();
        p.add(egui::epaint::PathShape::line(pts, Stroke::new(w, color)));
    };
    match state {
        State::Listening => rings(0.12),
        State::Hearing(level) => rings((level * 6.0).min(1.0)),
        _ => {}
    }
    // The disc, lit from above.
    p.add(
        egui::Shadow {
            offset: [0, (7.0 * k) as i8],
            blur: (30.0 * k) as u8,
            spread: 0,
            color: Color32::from_rgba_unmultiplied(40, 120, 180, 34 + (18.0 * warm) as u8),
        }
        .as_shape(
            egui::Rect::from_center_size(c, Vec2::splat(radius * 2.0)),
            CornerRadius::same(255),
        ),
    );
    let quiet = matches!(state, State::Asleep | State::Ignored);
    let low = if quiet {
        Color32::from_rgb(226, 232, 238)
    } else {
        blend(SKY, tone, 0.22)
    };
    let mut disc = egui::epaint::Mesh::default();
    disc.colored_vertex(c, blend(Color32::WHITE, low, 0.42));
    for j in 0..=64 {
        let a = Vec2::angled(std::f32::consts::TAU * j as f32 / 64.0);
        disc.colored_vertex(c + a * radius, blend(Color32::WHITE, low, 0.5 + 0.5 * a.y));
        if j > 0 {
            disc.add_triangle(0, j, j + 1);
        }
    }
    p.add(disc);
    p.circle_stroke(c, radius, Stroke::new(1.5 * k, blend(Color32::WHITE, tone, 0.45)));
    match state {
        State::Thinking => {
            arc(t * 3.2, 0.16, radius + 7.0 * k, 3.4 * k, tone);
            arc(
                t * 3.2 + std::f32::consts::PI,
                0.16,
                radius + 7.0 * k,
                3.4 * k,
                tone.gamma_multiply(0.4),
            );
        }
        State::Working => arc(t * 4.2, 0.3 + 0.1 * (t * 2.0).sin(), radius + 7.0 * k, 3.6 * k, tone),
        State::Needs(left) => {
            p.circle_stroke(c, radius + 7.0 * k, Stroke::new(4.0 * k, tone.gamma_multiply(0.18)));
            arc(-std::f32::consts::FRAC_PI_2, left, radius + 7.0 * k, 4.0 * k, tone);
        }
        State::Done => {
            let life = if moving { (since / 0.9).min(1.0) } else { 1.0 };
            arc(
                -std::f32::consts::FRAC_PI_2,
                ease(since / 0.5),
                radius + 6.0 * k,
                3.6 * k,
                tone,
            );
            for j in 0..14 {
                let a = Vec2::angled(std::f32::consts::TAU * (j as f32 + 0.5 * (j % 2) as f32) / 14.0);
                let far = radius + (6.0 + (20.0 + 9.0 * (j % 3) as f32) * ease(life)) * k;
                let color = [OK, ACCENT_LIGHT, WARN][j % 3].gamma_multiply(1.0 - life * life);
                p.circle_filled(c + a * far, (4.2 - 2.4 * life) * k, color);
            }
        }
        _ => {}
    }
    let hop = if moving { pointer::hop(state, since).0 } else { 0.0 };
    pointer::face(
        p,
        c - Vec2::new(0.0, hop * 12.0 * k),
        state,
        since,
        t,
        1.62 * k * (1.0 + 0.03 * warm),
    );
    r.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// A step's mark: turning, a check that draws itself, or a cross.
pub(super) fn step_mark(ui: &mut egui::Ui, id: egui::Id, took: Option<f32>, failed: bool) {
    let (r, _) = ui.allocate_exact_size(Vec2::splat(20.0), egui::Sense::hover());
    let c = r.center();
    let ctx = ui.ctx().clone();
    let p = ui.painter();
    if took.is_none() {
        let t = if motion(&ctx) {
            ctx.input(|i| i.time) as f32
        } else {
            0.0
        };
        p.circle_stroke(c, 7.0, Stroke::new(1.8_f32, CARD_EDGE));
        let pts = (0..=14)
            .map(|k| c + Vec2::angled(t * 5.0 + k as f32 * 0.16) * 7.0)
            .collect();
        p.add(egui::epaint::PathShape::line(pts, Stroke::new(2.0_f32, ACCENT_LIGHT)));
        return;
    }
    let k = arrive(&ctx, id.with("mark"), 0.0, 0.34);
    let color = if failed { DANGER } else { OK };
    p.circle_filled(c, 8.5 * spring(k), color);
    icon(
        p,
        c,
        if failed { i::CROSS } else { i::CHECK },
        9.5 * ease(k),
        Color32::WHITE,
    );
}

/// The dots of a sequence; the one you are on is long.
pub(super) fn dots(ui: &mut egui::Ui, count: usize, at: usize) {
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 6.0;
        for n in 0..count {
            let k = glide(ui.ctx(), ui.id().with(("dot", n)), if n == at { 1.0 } else { 0.0 }, 0.3);
            let (r, _) = ui.allocate_exact_size(Vec2::new(8.0 + 16.0 * k, 8.0), egui::Sense::hover());
            let color = if n <= at {
                ACCENT_LIGHT
            } else {
                Color32::from_rgb(207, 222, 234)
            };
            ui.painter().rect_filled(r, CornerRadius::same(4), color);
        }
    });
}
