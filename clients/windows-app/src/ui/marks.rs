//! A number on everything that can be clicked, or a grid, over the whole
//! screen: "show numbers", then "seven" (the brain's marks.py). Drawn in the
//! cursor's own window, which lets every click through and which the model's
//! picture of the screen leaves out.

use super::*;

/// The brain forgets them after two minutes; so does the screen.
const STAY: Duration = Duration::from_secs(120);

#[derive(Debug, Clone, PartialEq)]
pub(super) enum What {
    /// (number, left, middle), in parts of the screen.
    Numbers(Vec<(u32, f32, f32)>),
    /// Left, top, width, height, in parts of the screen; columns, rows.
    Grid([f32; 4], u32, u32),
}

#[derive(Debug, Clone)]
pub(super) struct Marks {
    pub what: What,
    pub since: Instant,
}

impl Marks {
    /// `numbers 1 120 4300;2 ...`, `grid 0 0 10000 10000 16 9`; None: none.
    pub fn read(words: &str) -> Option<Marks> {
        let part = |t: &str| {
            t.parse::<f32>()
                .ok()
                .filter(|v| (0.0..=10000.0).contains(v))
                .map(|v| v / 10000.0)
        };
        let what = if let Some(rest) = words.strip_prefix("numbers ") {
            let all: Vec<_> = rest
                .split(';')
                .filter_map(|one| {
                    let mut p = one.split(' ');
                    Some((p.next()?.parse().ok()?, part(p.next()?)?, part(p.next()?)?))
                })
                .take(999)
                .collect();
            if all.is_empty() {
                return None;
            }
            What::Numbers(all)
        } else {
            let p: Vec<&str> = words.strip_prefix("grid ")?.split(' ').collect();
            let [x, y, w, h, cols, rows] = p[..] else { return None };
            let count = |t: &str| t.parse::<u32>().ok().filter(|n| (1..=40).contains(n));
            What::Grid([part(x)?, part(y)?, part(w)?, part(h)?], count(cols)?, count(rows)?)
        };
        Some(Marks {
            what,
            since: Instant::now(),
        })
    }

    pub fn over(&self) -> bool {
        self.since.elapsed() > STAY
    }

    pub fn paint(&self, p: &egui::Painter, screen: Vec2, age: f32) {
        let k = (age / 0.16).clamp(0.0, 1.0);
        match &self.what {
            What::Numbers(all) => {
                let mut taken: Vec<egui::Rect> = Vec::new();
                for &(n, x, y) in all {
                    let text = p.layout_no_wrap(n.to_string(), kit::bold(12.5), Color32::WHITE);
                    let size = Vec2::new((text.size().x + 9.0).max(19.0), 18.0);
                    // At the left edge of the thing, so that its words stay readable.
                    let mut at = egui::Rect::from_min_size(
                        Pos2::new(x * screen.x - size.x * 0.62, y * screen.y - size.y * 0.5),
                        size,
                    );
                    let room = egui::Rect::from_min_size(Pos2::ZERO, screen).shrink(1.0);
                    at = at.translate(Vec2::new(
                        (room.left() - at.left()).max(0.0),
                        (room.top() - at.top()).max(0.0),
                    ));
                    // Two never stand on each other.
                    for _ in 0..4 {
                        match taken.iter().find(|t| t.intersects(at)) {
                            Some(t) => at = at.translate(Vec2::new(t.right() + 2.0 - at.left(), 0.0)),
                            None => break,
                        }
                    }
                    taken.push(at);
                    let back = ACCENT.gamma_multiply(k);
                    p.rect_filled(at.expand(1.5), 8.0, Color32::WHITE.gamma_multiply(k));
                    p.rect_filled(at, 7.0, back);
                    p.galley(at.center() - text.size() * 0.5, text, Color32::WHITE);
                }
            }
            What::Grid([x, y, w, h], cols, rows) => {
                let area = egui::Rect::from_min_size(
                    Pos2::new(x * screen.x, y * screen.y),
                    Vec2::new(w * screen.x, h * screen.y),
                );
                let near = area.width() < screen.x * 0.5;
                if near {
                    // The rest of the screen steps back.
                    let dim = Color32::from_black_alpha((90.0 * k) as u8);
                    let all = egui::Rect::from_min_size(Pos2::ZERO, screen);
                    for r in [
                        egui::Rect::from_min_max(all.min, Pos2::new(all.right(), area.top())),
                        egui::Rect::from_min_max(Pos2::new(all.left(), area.bottom()), all.max),
                        egui::Rect::from_min_max(Pos2::new(all.left(), area.top()), area.left_bottom()),
                        egui::Rect::from_min_max(area.right_top(), Pos2::new(all.right(), area.bottom())),
                    ] {
                        p.rect_filled(r, 0.0, dim);
                    }
                }
                let cell = Vec2::new(area.width() / *cols as f32, area.height() / *rows as f32);
                let line = |a: Pos2, b: Pos2| {
                    p.line_segment(
                        [a, b],
                        Stroke::new(2.6_f32, Color32::from_white_alpha((120.0 * k) as u8)),
                    );
                    p.line_segment([a, b], Stroke::new(1.0_f32, ACCENT.gamma_multiply(0.85 * k)));
                };
                for c in 0..=*cols {
                    let x = area.left() + cell.x * c as f32;
                    line(Pos2::new(x, area.top()), Pos2::new(x, area.bottom()));
                }
                for r in 0..=*rows {
                    let y = area.top() + cell.y * r as f32;
                    line(Pos2::new(area.left(), y), Pos2::new(area.right(), y));
                }
                let size = if near { 11.5 } else { 13.0 };
                for n in 0..cols * rows {
                    let at = area.min + Vec2::new(cell.x * (n % cols) as f32, cell.y * (n / cols) as f32);
                    let text = p.layout_no_wrap((n + 1).to_string(), kit::bold(size), Color32::WHITE);
                    // In the corner: the middle is what would be clicked.
                    let back = egui::Rect::from_min_size(at + Vec2::splat(2.0), text.size() + Vec2::new(7.0, 1.0));
                    p.rect_filled(back, 5.0, ACCENT.gamma_multiply(0.92 * k));
                    p.galley(back.min + Vec2::new(3.5, 0.5), text, Color32::WHITE);
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_words_of_the_brain() {
        let m = Marks::read("numbers 1 0 5000;12 9000 10000").unwrap();
        assert_eq!(m.what, What::Numbers(vec![(1, 0.0, 0.5), (12, 0.9, 1.0)]));
        let g = Marks::read("grid 0 2500 10000 5000 16 9").unwrap();
        assert_eq!(g.what, What::Grid([0.0, 0.25, 1.0, 0.5], 16, 9));
        for nothing in [
            "",
            "numbers ",
            "numbers a b c",
            "grid 0 0 1 1",
            "grid 0 0 1 1 0 9",
            "grid 0 0 20000 1 4 4",
            "x",
        ] {
            assert!(Marks::read(nothing).is_none(), "{nothing}");
        }
    }
}
