//! His messages, over the screen. A box is as large as its text needs; what
//! does not fit goes on in the next box beside it, and nothing is ever cut
//! off (a summary used to end in "..." after six lines). A message stays until
//! the next task, so there is time to read it, and its look is the user's.

use super::*;
use crate::look::{Look, Rgb};
use egui::epaint::text::{LayoutJob, TextFormat};
use std::ops::Range;

/// The families [`super::widgets::fonts_for`] fills with the look's font.
pub(super) const LETTERS: &str = "message";
pub(super) const BOLD: &str = "message bold";

/// "Opened Steam." goes by itself, as before.
const SHORT: usize = 60;
/// Shown in a new look when there was nothing to see it on.
pub(super) const SAMPLE: &str = "This is how I write to you now.";
const LINGER: Duration = Duration::from_secs(10);
/// The brain says what is asked of the box itself within this time; only then
/// does the message of the task before go.
const NEXT_TASK: Duration = Duration::from_millis(450);
const FADE: f32 = 0.3;
/// Below the cloud.
const DOCK: f32 = 88.0;
const EDGE: f32 = 24.0;
const BETWEEN: f32 = 12.0;
const PAD: Vec2 = Vec2::new(17.0, 13.0);
/// Round the boxes, for their shadow.
const MARGIN: f32 = 14.0;
const FOOT: f32 = 20.0;

#[derive(Debug, Clone)]
pub(super) struct Message {
    pub text: String,
    pub failed: bool,
    pub at: Instant,
    /// The task it belongs to is over.
    pub ended: Option<Instant>,
    /// "Keep it there": through the next tasks too.
    pub keep: bool,
    /// Another task has begun.
    pub old: Option<Instant>,
    pub closed: Option<Instant>,
    pub page: usize,
}

impl Message {
    pub fn new(text: String, failed: bool) -> Self {
        Message {
            text,
            failed,
            at: Instant::now(),
            ended: None,
            keep: false,
            old: None,
            closed: None,
            page: 0,
        }
    }

    /// Something to read, not a short "done".
    pub fn stays(&self) -> bool {
        self.keep || self.text.chars().count() > SHORT || self.text.trim().contains('\n')
    }

    /// When it goes; None: not by itself.
    fn goes_at(&self) -> Option<Instant> {
        let by_itself = self.ended.filter(|_| !self.stays()).map(|at| at.max(self.at) + LINGER);
        let pushed = self.old.filter(|_| !self.keep).map(|at| at + NEXT_TASK);
        [self.closed, by_itself, pushed].into_iter().flatten().min()
    }

    /// How much of it shows now, 0 to 1.
    pub fn shows(&self, now: Instant) -> f32 {
        let Some(gone) = self.goes_at() else { return 1.0 };
        1.0 - (now.saturating_duration_since(gone).as_secs_f32() / FADE).min(1.0)
    }

    /// On the screen again, or still: with the look just changed.
    pub fn again(&mut self) {
        (self.old, self.closed) = (None, None);
        self.at = Instant::now() - Duration::from_secs(5); // not written out once more
        if self.ended.is_some() {
            self.ended = Some(Instant::now());
        }
    }
}

// ----------------------------------------------------------- what it is made of

#[derive(Debug, PartialEq)]
enum Kind {
    Title,
    Text,
    /// A dash or a number stands before it.
    Point(String),
}

#[derive(Debug, PartialEq)]
struct Block {
    kind: Kind,
    /// The words, and whether they are bold.
    spans: Vec<(String, bool)>,
    /// A blank line stood before it.
    apart: bool,
}

/// Paragraphs, points and titles; the stars and hashes of Markdown go.
fn blocks(text: &str) -> Vec<Block> {
    let (mut out, mut apart) = (Vec::new(), false);
    for line in text.trim().lines() {
        let line = line.trim_end();
        let plain = line.trim_start();
        if plain.is_empty() {
            apart = true;
            continue;
        }
        let (kind, rest) = if let Some(t) = ["#### ", "### ", "## ", "# "]
            .iter()
            .find_map(|h| plain.strip_prefix(h))
        {
            (Kind::Title, t)
        } else if let Some(t) = ["- ", "* ", "• ", "– "].iter().find_map(|b| plain.strip_prefix(b)) {
            (Kind::Point("•".into()), t)
        } else if let Some((n, t)) = plain
            .split_once(['.', ')'])
            .filter(|(n, t)| (1..=2).contains(&n.len()) && n.bytes().all(|b| b.is_ascii_digit()) && t.starts_with(' '))
        {
            (Kind::Point(format!("{n}.")), t.trim_start())
        } else {
            (Kind::Text, plain)
        };
        // One long paragraph is hard to read: a gap every few sentences.
        let parts = if kind == Kind::Text {
            paragraphs(rest)
        } else {
            vec![rest]
        };
        for (i, part) in parts.into_iter().enumerate() {
            out.push(Block {
                kind: match &kind {
                    Kind::Title => Kind::Title,
                    Kind::Text => Kind::Text,
                    Kind::Point(mark) => Kind::Point(mark.clone()),
                },
                spans: spans(part),
                apart: std::mem::take(&mut apart) || i > 0,
            });
        }
    }
    out
}

/// A paragraph over 420 characters, in parts that end with a sentence.
fn paragraphs(text: &str) -> Vec<&str> {
    let (mut out, mut from) = (Vec::new(), 0);
    if text.chars().count() > 420 {
        let ends = text
            .char_indices()
            .zip(text.chars().skip(1))
            .filter_map(|((i, c), next)| (matches!(c, '.' | '!' | '?') && next == ' ').then_some(i + 1));
        for end in ends {
            if text[from..end].chars().count() >= 230 && text[end..].chars().count() >= 90 {
                out.push(text[from..end].trim());
                from = end;
            }
        }
    }
    out.push(text[from..].trim());
    out
}

fn spans(text: &str) -> Vec<(String, bool)> {
    if text.matches("**").count() < 2 {
        return vec![(text.to_string(), false)];
    }
    let parts: Vec<&str> = text.split("**").collect();
    let last = parts.len() - 1;
    parts
        .into_iter()
        .enumerate()
        .filter(|(_, p)| !p.is_empty())
        // An odd star at the end opens nothing.
        .map(|(i, p)| (p.to_string(), i % 2 == 1 && i < last))
        .collect()
}

/// One line on the screen.
struct Row {
    galley: Arc<egui::Galley>,
    /// Where it is in its galley, from the top.
    from: f32,
    height: f32,
    width: f32,
    indent: f32,
    mark: Option<Arc<egui::Galley>>,
    gap: f32,
    /// A title goes with what follows it.
    holds: bool,
}

pub(super) fn color(c: Rgb) -> Color32 {
    Color32::from_rgb(c[0], c[1], c[2])
}

fn rows(ctx: &egui::Context, look: &Look, text: &str, width: f32) -> Vec<Row> {
    let ink = color(look.text);
    let font = |bold: bool, k: f32| {
        let family = if bold || look.bold { BOLD } else { LETTERS };
        FontId::new(look.size * k, egui::FontFamily::Name(family.into()))
    };
    let lay = |spans: &[(String, bool)], bold: bool, k: f32, width: f32| {
        let mut job = LayoutJob::default();
        job.wrap.max_width = width;
        for (words, strong) in spans {
            job.append(words, 0.0, TextFormat::simple(font(bold || *strong, k), ink));
        }
        ctx.fonts(|f| f.layout_job(job))
    };
    let mut out = Vec::new();
    let mut after_point = false;
    for block in blocks(text) {
        let point = matches!(block.kind, Kind::Point(_));
        let title = block.kind == Kind::Title;
        let indent = if point { look.size * 1.25 } else { 0.0 };
        let galley = lay(&block.spans, title, if title { 1.12 } else { 1.0 }, width - indent);
        let gap = if out.is_empty() {
            0.0
        } else if block.apart || title {
            look.size * 0.62
        } else if point && after_point {
            look.size * 0.2
        } else {
            look.size * 0.14
        };
        after_point = point;
        for (i, row) in galley.rows.iter().enumerate() {
            let mark = match &block.kind {
                Kind::Point(m) if i == 0 => Some(lay(&[(m.clone(), false)], false, 1.0, width)),
                _ => None,
            };
            out.push(Row {
                from: row.pos.y,
                height: row.size.y,
                width: row.size.x + indent,
                galley: galley.clone(),
                indent,
                mark,
                gap: if i == 0 { gap } else { 0.0 },
                holds: title,
            });
        }
    }
    out
}

// --------------------------------------------------------------- into boxes

/// The rows of each box, none higher than `most`: (height, gap, holds).
fn pack(rows: &[(f32, f32, bool)], most: f32) -> Vec<Range<usize>> {
    let (mut out, mut from, mut used) = (Vec::new(), 0, 0.0);
    for (i, &(height, gap, _)) in rows.iter().enumerate() {
        let more = if i == from { height } else { gap + height };
        if i > from && used + more > most {
            // A title does not stay behind alone.
            let mut cut = i;
            while cut > from + 1 && rows[cut - 1].2 {
                cut -= 1;
            }
            if rows[cut - 1].2 {
                cut = i;
            }
            out.push(from..cut);
            from = cut;
            used = (cut..=i)
                .map(|k| rows[k].0 + if k == cut { 0.0 } else { rows[k].1 })
                .sum();
        } else {
            used += more;
        }
    }
    if from < rows.len() {
        out.push(from..rows.len());
    }
    out
}

fn high(rows: &[(f32, f32, bool)], range: &Range<usize>) -> f32 {
    range
        .clone()
        .map(|k| rows[k].0 + if k == range.start { 0.0 } else { rows[k].1 })
        .sum()
}

/// A message laid out for a screen: the boxes of every page.
pub(super) struct Sheet {
    rows: Vec<Row>,
    pages: Vec<Vec<(Range<usize>, egui::Rect)>>,
}

impl Sheet {
    pub fn new(ctx: &egui::Context, look: &Look, text: &str, area: egui::Rect) -> Sheet {
        let k = look.size / 17.0;
        let widest = area.width() - 2.0 * EDGE - 2.0 * PAD.x;
        let long = text.chars().count() > 360 || text.lines().count() > 9;
        let mut width = if look.width > 0.0 {
            look.width - 2.0 * PAD.x
        } else {
            375.0 * k * if long { 1.3 } else { 1.0 }
        }
        .min(widest);
        let top = if under_the_cloud(&look.place) { DOCK } else { EDGE };
        // Not over the whole height: what the user works on stays in sight.
        let most = ((area.height() - top - EDGE) * 0.82 - 2.0 * PAD.y).max(look.size * 4.0);
        let sizes = |rows: &[Row]| rows.iter().map(|r| (r.height, r.gap, r.holds)).collect::<Vec<_>>();
        let mut rows = rows(ctx, look, text, width);
        let mut parts = pack(&sizes(&rows), most);
        if parts.len() > 1 && look.width == 0.0 {
            // Wider first, then more boxes.
            width = (560.0 * k).min(widest);
            rows = self::rows(ctx, look, text, width);
            parts = pack(&sizes(&rows), most);
        }
        let columns =
            (((area.width() - 2.0 * EDGE + BETWEEN) / (width + 2.0 * PAD.x + BETWEEN)).floor() as usize).clamp(1, 3);
        let heights = sizes(&rows);
        if (2..=columns).contains(&parts.len()) {
            // Side by side they are about equally long.
            let (n, all) = (parts.len(), high(&heights, &(0..heights.len())));
            let mut each = all / n as f32;
            while each < most {
                let even = pack(&heights, each);
                if even.len() <= n {
                    parts = even;
                    break;
                }
                each += look.size * 0.5;
            }
        }
        let paged = parts.len() > columns;
        let pages = parts
            .chunks(columns)
            .map(|page| {
                let boxes: Vec<Vec2> = page
                    .iter()
                    .map(|r| {
                        let wide = if page.len() > 1 || paged {
                            width
                        } else {
                            rows[r.clone()].iter().fold(0.0, |w, row| row.width.max(w))
                        };
                        let foot = if paged { FOOT } else { 0.0 };
                        Vec2::new(wide.ceil(), high(&heights, r).ceil() + foot) + 2.0 * PAD
                    })
                    .collect();
                page.iter().cloned().zip(arrange(&boxes, &look.place, area)).collect()
            })
            .collect();
        Sheet { rows, pages }
    }

    pub fn pages(&self) -> usize {
        self.pages.len()
    }

    fn page(&self, n: usize) -> &[(Range<usize>, egui::Rect)] {
        self.pages
            .get(n.min(self.pages.len().saturating_sub(1)))
            .map_or(&[], |p| p)
    }

    /// The part of the screen a page covers.
    pub fn covers(&self, n: usize) -> egui::Rect {
        self.page(n)
            .iter()
            .fold(egui::Rect::NOTHING, |all, (_, r)| all.union(*r))
            .expand(MARGIN)
    }

    /// `origin`: the top left of the window that is painted into.
    pub fn paint(&self, p: &egui::Painter, look: &Look, n: usize, origin: Pos2, age: f32, failed: bool) {
        let age = if motion(p.ctx()) { age } else { 60.0 };
        let lines = self.page(n).iter().map(|(r, _)| r.len()).sum::<usize>().max(1);
        let each = (1.3 / lines as f32).min(0.055);
        let solid = |c: Color32| c.gamma_multiply(look.solid);
        let mut shown = 0;
        for (range, place) in self.page(n) {
            let rise = 6.0 * (1.0 - age / 0.26).max(0.0).powi(3);
            let place = place.translate(Vec2::new(0.0, rise) - origin.to_vec2());
            p.rect_filled(
                place.translate(Vec2::new(0.0, 3.0)),
                look.round,
                Color32::from_black_alpha((42.0 * look.solid) as u8),
            );
            p.rect_filled(place, look.round, solid(color(look.back)));
            // On a light page a white box would have no end, and on a dark one a black box.
            p.rect_stroke(
                place,
                look.round,
                Stroke::new(1.0_f32, color(look.text).gamma_multiply(0.16)),
                egui::StrokeKind::Inside,
            );
            if failed {
                let bar =
                    egui::Rect::from_min_size(place.min + Vec2::new(6.0, 12.0), Vec2::new(3.5, place.height() - 24.0));
                p.rect_filled(bar, 2.0, Color32::from_rgb(214, 82, 92));
            }
            let mut y = place.top() + PAD.y;
            for i in range.clone() {
                let row = &self.rows[i];
                if i > range.start {
                    y += row.gap;
                }
                // Line after line, as one reads.
                let k = ((age - shown as f32 * each) / 0.2).clamp(0.0, 1.0);
                shown += 1;
                if k > 0.0 {
                    let x = place.left() + PAD.x;
                    let line = egui::Rect::from_min_max(
                        Pos2::new(place.left(), y - 1.0),
                        Pos2::new(place.right(), y + row.height + 1.0),
                    );
                    let mut q = p.with_clip_rect(line.intersect(p.clip_rect()));
                    q.multiply_opacity(k * k * (3.0 - 2.0 * k));
                    if let Some(mark) = &row.mark {
                        q.galley(Pos2::new(x + look.size * 0.15, y), mark.clone(), color(look.text));
                    }
                    q.galley(
                        Pos2::new(x + row.indent, y - row.from),
                        row.galley.clone(),
                        color(look.text),
                    );
                }
                y += row.height;
            }
        }
        if self.pages() > 1
            && let Some((_, last)) = self.page(n).last()
        {
            let at = last.right_bottom() - origin.to_vec2() - Vec2::new(PAD.x, 9.0);
            p.text(
                at,
                egui::Align2::RIGHT_BOTTOM,
                format!("{} / {}   say “next”", n.min(self.pages() - 1) + 1, self.pages()),
                FontId::proportional(12.0),
                color(look.text).gamma_multiply(0.62),
            );
        }
    }
}

/// The top of the middle of the screen is where his cloud stands.
fn under_the_cloud(place: &str) -> bool {
    crate::look::spot(place).is_none_or(|(x, y)| y < 1.0 && (30.0..=70.0).contains(&x))
}

/// Side by side, in reading order, at that place of the screen.
fn arrange(boxes: &[Vec2], place: &str, area: egui::Rect) -> Vec<egui::Rect> {
    let wide = boxes.iter().map(|b| b.x).sum::<f32>() + BETWEEN * (boxes.len().max(1) - 1) as f32;
    let high = boxes.iter().fold(0.0, |h: f32, b| h.max(b.y));
    let (x, y) = crate::look::spot(place).unwrap_or((50.0, 0.0));
    let left = area.left() + EDGE + (area.width() - 2.0 * EDGE - wide) * x / 100.0;
    let edge = if under_the_cloud(place) { DOCK } else { EDGE };
    let top = area.top() + edge + (area.height() - edge - EDGE - high) * y / 100.0;
    let mut x = left.max(area.left() + 4.0);
    boxes
        .iter()
        .map(|b| {
            let r = egui::Rect::from_min_size(Pos2::new(x, top.max(area.top() + 4.0)), *b);
            x += b.x + BETWEEN;
            r
        })
        .collect()
}

// ------------------------------------------------------------- on the screen

/// A picture of the real window, read back from the graphics card, twice a
/// second: `message-<n>.ppm` over white and black halves. For checks with the
/// monitor off, when Windows shows no OpenGL window to anyone.
fn shoot(ctx: &egui::Context, folder: &str, n: usize) {
    use eframe::{egui_glow, glow};
    let id = egui::Id::new("shot at");
    let now = Instant::now();
    ctx.request_repaint_after(Duration::from_millis(100));
    if ctx
        .data(|d| d.get_temp::<Instant>(id))
        .is_some_and(|t| now.duration_since(t) < Duration::from_millis(450))
    {
        return;
    }
    ctx.data_mut(|d| d.insert_temp(id, now));
    let path = std::path::Path::new(folder).join(format!("message-{n}.ppm"));
    let read = egui_glow::CallbackFn::new(move |info, painter| {
        use glow::HasContext;
        let [w, h] = info.screen_size_px.map(|v| v as usize);
        let mut px = vec![0u8; w * h * 4];
        // SAFETY: the context is current here, and there is room for every pixel.
        unsafe {
            painter.gl().read_pixels(
                0,
                0,
                w as i32,
                h as i32,
                glow::RGBA,
                glow::UNSIGNED_BYTE,
                glow::PixelPackData::Slice(Some(&mut px)),
            );
        }
        let mut out = format!("P6 {w} {h} 255\n").into_bytes();
        for row in px.chunks_exact(w * 4).rev() {
            for (x, c) in row.chunks_exact(4).enumerate() {
                let behind = if x < w / 2 { 255 - u16::from(c[3]) } else { 0 };
                out.extend([c[0], c[1], c[2]].map(|v| (u16::from(v) + behind).min(255) as u8));
            }
        }
        let _ = std::fs::write(&path, out);
    });
    ctx.layer_painter(egui::LayerId::new(egui::Order::Debug, id))
        .add(egui::PaintCallback {
            rect: ctx.screen_rect(),
            callback: Arc::new(read),
        });
}

impl App {
    /// He says something: it takes the place of what he said before.
    pub(super) fn tell(&mut self, text: String, failed: bool) {
        if text.trim().is_empty() {
            return;
        }
        let mut next = Message::new(text, failed);
        if let Some(before) = &self.message
            && before.old.is_none()
            && before.closed.is_none()
            && next.text.starts_with(&before.text)
        {
            // He is still writing: it grows, it does not begin again.
            let begun = Instant::now().checked_sub(Duration::from_secs(5)).unwrap_or(before.at);
            (next.at, next.page) = (before.at.min(begun), before.page);
        }
        if next.stays() || self.last_said.is_empty() {
            self.last_said = next.text.clone();
        }
        self.message = Some(next);
    }

    /// "Black text on white", "bigger", "close it", "next": his own boxes.
    pub(super) fn restyle(&mut self, words: &str) {
        use crate::look::{Do, Said};
        self.quiet = true;
        let look = match self.settings.look.after(words) {
            Some(Said::Look(look)) => look,
            Some(Said::Undo) => self.look_before.clone().unwrap_or_default(),
            Some(Said::Do(what)) => {
                match what {
                    Do::Hide => {
                        let now = Instant::now();
                        match &mut self.message {
                            Some(m) if m.closed.is_none() && (m.old.is_some() || m.shows(now) > 0.0) => {
                                m.closed = Some(now)
                            }
                            _ => self.pinned = None,
                        }
                    }
                    Do::Show => {
                        let text = self.last_said.clone();
                        self.tell(
                            if text.is_empty() {
                                "I have not said anything yet.".into()
                            } else {
                                text
                            },
                            false,
                        );
                    }
                    Do::Keep => {
                        if let Some(m) = self.message.take() {
                            self.pinned = Some(m.text);
                        }
                    }
                    Do::Next | Do::Previous => {
                        if let Some(m) = &mut self.message {
                            m.again();
                            m.page = if what == Do::Next {
                                m.page + 1
                            } else {
                                m.page.saturating_sub(1)
                            };
                        }
                    }
                }
                self.ctx.request_repaint();
                return;
            }
            None => {
                self.log_line(&format!("box: {words}?"));
                return;
            }
        };
        if look != self.settings.look {
            if look.font != self.settings.look.font {
                self.ctx.set_fonts(system_fonts(&look));
            }
            self.look_before = Some(std::mem::replace(&mut self.settings.look, look));
            if let Err(e) = self.settings.save() {
                self.log_line(&e);
            }
        }
        // It is seen on what stands there, or on a few words to look at.
        let now = Instant::now();
        match &mut self.message {
            Some(m) if m.closed.is_none() && (m.old.is_some() || m.shows(now) > 0.0) => m.again(),
            _ if self.pinned.is_some() => {}
            // `finish` puts what the brain says of it there.
            _ => self.message = Some(Message::new(SAMPLE.into(), false)),
        }
        self.ctx.request_repaint();
    }

    /// What stands there now: (text, page, age, failed, how much it shows).
    fn standing(&self) -> Option<(String, usize, f32, bool, f32)> {
        let now = Instant::now();
        let m = self.message.as_ref().filter(|m| m.shows(now) > 0.0);
        match (m, &self.pinned) {
            (Some(m), Some(pin)) if !m.stays() => {
                Some((format!("**{}**\n\n{pin}", m.text.trim()), 0, 9.0, m.failed, 1.0))
            }
            (Some(m), _) => Some((
                m.text.clone(),
                m.page,
                m.at.elapsed().as_secs_f32(),
                m.failed,
                m.shows(now),
            )),
            (None, Some(pin)) => Some((pin.clone(), 0, 9.0, false, 1.0)),
            (None, None) => None,
        }
    }

    pub(super) fn message_shows(&self) -> bool {
        self.standing().is_some()
    }

    pub(super) fn message_window(&mut self, ctx: &egui::Context) {
        static READY: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
        let hidden = self.dismissed && !self.running && self.confirm.is_none();
        let standing = self.standing().filter(|_| !hidden);
        let ppp = ctx.native_pixels_per_point().unwrap_or(1.0);
        let [x, y, w, h] = winutil::work_area();
        let area = egui::Rect::from_min_size(Pos2::new(x / ppp, y / ppp), Vec2::new(w, h) / ppp);
        let look = self.settings.look.clone();
        let sheet = standing.as_ref().map(|s| Sheet::new(ctx, &look, &s.0, area));
        // Parked and small, not closed, as the cursor's window: a new one
        // takes too long to appear, and shows black first.
        let page = standing.as_ref().map_or(0, |s| s.1);
        let frame = sheet
            .as_ref()
            .map_or(egui::Rect::from_min_size(PARKED.into(), Vec2::splat(64.0)), |s| {
                s.covers(page)
            });
        let ready = READY.load(std::sync::atomic::Ordering::Relaxed);
        let builder = egui::ViewportBuilder::default()
            .with_title("Apollo companion")
            .with_position(frame.min)
            .with_inner_size(frame.size())
            .with_decorations(false)
            .with_transparent(true)
            .with_window_level(egui::WindowLevel::AlwaysOnTop)
            .with_taskbar(false)
            .with_active(false)
            .with_resizable(false);
        let (mut hover, mut close, mut turn) = (false, false, false);
        let shots = self.shots;
        ctx.show_viewport_immediate(ViewportId::from_hash_of("message"), builder, |ctx, _| {
            if !ready && winutil::present_message() {
                READY.store(true, std::sync::atomic::Ordering::Relaxed);
            }
            let (Some(sheet), Some((text, page, age, failed, shows))) = (&sheet, &standing) else {
                return;
            };
            egui::CentralPanel::default().frame(egui::Frame::NONE).show(ctx, |ui| {
                let mut p = ui.painter().clone();
                p.multiply_opacity(*shows);
                sheet.paint(&p, &look, *page, frame.min, *age, *failed);
                hover = ctx
                    .input(|i| i.pointer.hover_pos())
                    .is_some_and(|at| ui.max_rect().contains(at));
                if hover {
                    let corner = Pos2::new(frame.width() - MARGIN - 8.0, MARGIN + 8.0);
                    let button = |ui: &mut egui::Ui, n: f32, glyph: char, id: &str| {
                        let r =
                            egui::Rect::from_center_size(corner - Vec2::new(12.0 + 28.0 * n, -12.0), Vec2::splat(24.0));
                        let on = ui.interact(r, egui::Id::new(id), egui::Sense::click());
                        let back = color(look.text).gamma_multiply(if on.hovered() { 0.95 } else { 0.75 });
                        ui.painter().circle_filled(r.center(), 12.0, back);
                        kit::icon(ui.painter(), r.center(), glyph, 11.0, color(look.back));
                        on.clicked()
                    };
                    close = button(ui, 0.0, kit::icons::CROSS, "close message");
                    if button(ui, 1.0, kit::icons::COPY, "copy message") {
                        ctx.copy_text(text.clone());
                    }
                    turn = sheet.pages() > 1 && button(ui, 2.0, kit::icons::NEXT, "next page");
                }
            });
            if *age < 1.8 || *shows < 1.0 {
                ctx.request_repaint();
            }
            if let Some(folder) = arg("--shots") {
                shoot(ctx, &folder, shots);
            }
        });
        let Some(m) = &mut self.message else {
            if close {
                self.pinned = None;
            }
            return;
        };
        if let Some(sheet) = &sheet {
            m.page = m.page.min(sheet.pages() - 1);
            if turn {
                m.page = (m.page + 1) % sheet.pages();
            }
        }
        if close {
            m.closed = Some(Instant::now());
        } else if hover && m.ended.is_some() {
            m.ended = Some(Instant::now()); // being read
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_text_is_taken_apart() {
        let b = blocks("# News\nTwo things **today**:\n\n- one\n* two\n3. three\n\nThe end.");
        let kinds: Vec<_> = b
            .iter()
            .map(|b| format!("{:?}{}", b.kind, if b.apart { "+" } else { "" }))
            .collect();
        assert_eq!(
            kinds,
            [
                "Title",
                "Text",
                "Point(\"•\")+",
                "Point(\"•\")",
                "Point(\"3.\")",
                "Text+"
            ]
        );
        assert_eq!(
            b[1].spans,
            [
                ("Two things ".to_string(), false),
                ("today".to_string(), true),
                (":".to_string(), false)
            ]
        );
        // Not a list, and not bold.
        assert_eq!(blocks("3.5 GB are free")[0].kind, Kind::Text);
        assert_eq!(blocks("2 ** 8 is 256")[0].spans, [("2 ** 8 is 256".to_string(), false)]);
    }

    #[test]
    fn nothing_is_lost_in_long_paragraphs() {
        let text = "This is a sentence of some length, to have something. ".repeat(20);
        let parts = paragraphs(text.trim());
        assert!(parts.len() >= 3 && parts.iter().all(|p| p.ends_with('.')));
        assert_eq!(parts.join(" "), text.trim());
        assert_eq!(paragraphs("Short."), ["Short."]);
    }

    #[test]
    fn rows_go_into_boxes_and_none_is_lost() {
        let rows: Vec<(f32, f32, bool)> = (0..40)
            .map(|i| (20.0, if i % 5 == 0 { 10.0 } else { 0.0 }, i % 10 == 9))
            .collect();
        for most in [60.0, 95.0, 200.0, 333.0, 5000.0] {
            let parts = pack(&rows, most);
            assert_eq!(parts.first().unwrap().start, 0);
            assert_eq!(parts.last().unwrap().end, 40);
            for (a, b) in parts.iter().zip(parts.iter().skip(1)) {
                assert_eq!(a.end, b.start);
                assert!(!rows[a.end - 1].2, "a title stays behind at {most}");
            }
            assert!(parts.iter().all(|p| high(&rows, p) <= most), "{most}");
        }
        assert!(pack(&[], 100.0).is_empty());
        // One row higher than the box is shown all the same.
        assert_eq!(pack(&[(50.0, 0.0, false), (50.0, 0.0, true)], 10.0), [0..1, 1..2]);
    }

    #[test]
    fn it_goes_when_it_should() {
        let now = Instant::now();
        let at = |s: u64| now + Duration::from_secs(s);
        let mut short = Message::new("Opened Steam.".into(), false);
        assert_eq!(short.shows(at(500)), 1.0, "while its task runs");
        short.ended = Some(now);
        assert!(short.shows(at(5)) == 1.0 && short.shows(at(12)) == 0.0);
        let mut long = Message::new("word ".repeat(80), false);
        long.ended = Some(now);
        assert_eq!(long.shows(at(3600)), 1.0, "until the next task");
        long.old = Some(at(100));
        assert!(long.shows(at(100)) == 1.0 && long.shows(at(102)) == 0.0);
        long.keep = true;
        assert_eq!(long.shows(at(900)), 1.0);
        long.closed = Some(at(1000));
        assert_eq!(long.shows(at(1002)), 0.0);
        long.again();
        assert_eq!(long.shows(at(5000)), 1.0);
    }

    #[test]
    fn boxes_stay_on_the_screen() {
        let area = egui::Rect::from_min_size(Pos2::new(0.0, 0.0), Vec2::new(1920.0, 1040.0));
        for place in crate::look::PLACES {
            for boxes in [vec![Vec2::new(400.0, 90.0)], vec![Vec2::new(590.0, 700.0); 3]] {
                let placed = arrange(&boxes, place, area);
                assert!(placed.iter().all(|r| area.contains_rect(*r)), "{place} {placed:?}");
                assert!(placed.windows(2).all(|w| w[0].right() < w[1].left()));
            }
        }
        assert!(arrange(&[Vec2::splat(100.0)], "bottom-right", area)[0].min.x > 1700.0);
        let at = |place: &str| arrange(&[Vec2::new(400.0, 100.0)], place, area)[0].min;
        assert!(at("0% 50%") == at("left") && at("100% 100%") == at("bottom-right") && at("50% 0%") == at("top"));
        assert!(at("left").x < at("8% 50%").x && at("8% 50%").x < at("25% 50%").x && at("25% 50%").x < 500.0);
        assert_eq!(at("25% 50%").y, at("left").y);
    }
}
