//! What can be read on the screen, pure: the words the text reader found, put
//! together as a person sees them, and where something moves.
//!
//! Steam, games and many programs tell Windows nothing about what they show:
//! one empty pane. The user said "click on the word Magasin" with that word in
//! front of them, and the brain had never seen it.

use crate::frame::Bgra;

/// One word as the reader gives it: text and `[x, y, w, h]` in picture pixels.
pub type Word = (String, [f64; 4]);

/// Words of one line with a gap between them are separate things: "MAGASIN
/// BIBLIOTHÈQUE" are two entries of a menu, "Jouer maintenant" is one button.
/// A space is about half as wide as a letter; menus leave more than this many
/// letters. Not measured by the height: the accent of BIBLIOTHÈQUE makes it
/// taller, and the whole menu was one thing (live test, 2026-12-23).
const GAP: f64 = 1.0;

pub const MOST_TEXT: usize = 400;

pub fn pieces(words: Vec<Word>) -> Vec<Word> {
    let mut out: Vec<Word> = Vec::new();
    let mut last: Option<([f64; 4], usize)> = None;
    for (text, r) in words {
        let letters = text.chars().count().max(1);
        if text.trim().is_empty() {
            continue;
        }
        let joins = last.is_some_and(|(l, n)| {
            let tall = l[3].max(r[3]).max(8.0);
            let wide = (l[2] + r[2]) / (n + letters) as f64;
            let gap = r[0] - (l[0] + l[2]);
            gap < (wide * GAP).max(tall * 0.48)
                && gap > -tall
                && (l[1] + l[3] / 2.0 - r[1] - r[3] / 2.0).abs() < tall * 0.8
        });
        match (joins, out.last_mut()) {
            (true, Some((t, b))) => {
                t.push(' ');
                t.push_str(text.trim());
                *b = around(*b, r);
            }
            _ => out.push((text.trim().to_string(), r)),
        }
        last = Some((r, letters));
    }
    // A stray dot or line of an icon is not a word.
    out.retain(|(t, r)| t.chars().any(char::is_alphanumeric) && r[2] >= 3.0 && r[3] >= 4.0);
    out
}

fn around(a: [f64; 4], b: [f64; 4]) -> [f64; 4] {
    let (x, y) = (a[0].min(b[0]), a[1].min(b[1]));
    [
        x,
        y,
        (a[0] + a[2]).max(b[0] + b[2]) - x,
        (a[1] + a[3]).max(b[1] + b[3]) - y,
    ]
}

/// What `first` read, and what only `second` found.
pub fn both(first: Vec<Word>, second: Vec<Word>) -> Vec<Word> {
    let overlap = |a: &[f64; 4], b: &[f64; 4]| {
        let w = (a[0] + a[2]).min(b[0] + b[2]) - a[0].max(b[0]);
        let h = (a[1] + a[3]).min(b[1] + b[3]) - a[1].max(b[1]);
        w > 1.0 && h > 1.0
    };
    let mut first = first;
    // "14,2 heures" was read as "142 heures" at one size: of two readings
    // with the same letters and digits, the one with the marks in the number.
    let bare = |t: &str| t.chars().filter(|c| c.is_alphanumeric()).collect::<String>();
    let marks = |t: &str| {
        let c: Vec<char> = t.chars().collect();
        c.windows(3)
            .filter(|w| w[0].is_ascii_digit() && matches!(w[1], ',' | '.' | ':') && w[2].is_ascii_digit())
            .count()
    };
    for (t, r) in &mut first {
        if t.chars().any(|c| c.is_ascii_digit())
            && let Some((better, _)) = second
                .iter()
                .find(|(s, q)| overlap(r, q) && bare(s) == bare(t) && marks(s) > marks(t))
        {
            *t = better.clone();
        }
    }
    let missed: Vec<Word> = second
        .into_iter()
        .filter(|(t, r)| {
            t.chars().filter(|c| c.is_alphanumeric()).count() > 2 && !first.iter().any(|(_, f)| overlap(r, f))
        })
        .collect();
    let mut out = first;
    out.extend(missed);
    out
}

const CELL: usize = 16;

/// Where the pictures differ from one to the next: `[x, y, w, h]` of each
/// area, the largest first. A playing video is one large area; a blinking
/// cursor or a spinner is far too small to be listed.
pub fn moving(shots: &[Bgra]) -> Vec<[i64; 4]> {
    let Some(first) = shots.first() else { return Vec::new() };
    let (w, h) = (first.width as usize, first.height as usize);
    let (cols, rows) = (w / CELL, h / CELL);
    if cols == 0 || rows == 0 || shots.iter().any(|s| (s.width as usize, s.height as usize) != (w, h)) {
        return Vec::new();
    }
    let mut hits = vec![0u8; cols * rows];
    for pair in shots.windows(2) {
        let (a, b) = (&pair[0].data, &pair[1].data);
        for cy in 0..rows {
            for cx in 0..cols {
                let mut sum = 0u32;
                // Every third pixel tells enough.
                for y in (cy * CELL..(cy + 1) * CELL).step_by(3) {
                    let row = y * w;
                    for x in (cx * CELL..(cx + 1) * CELL).step_by(3) {
                        let i = (row + x) * 4;
                        sum += (0..3).map(|c| a[i + c].abs_diff(b[i + c]) as u32).sum::<u32>();
                    }
                }
                if sum > 36 * 7 {
                    hits[cy * cols + cx] += 1;
                }
            }
        }
    }
    let mut seen = vec![false; cols * rows];
    let mut found: Vec<([i64; 4], usize)> = Vec::new();
    for start in 0..hits.len() {
        if hits[start] == 0 || seen[start] {
            continue;
        }
        let (mut stack, mut n) = (vec![start], 0usize);
        let (mut x0, mut y0, mut x1, mut y1) = (cols, rows, 0, 0);
        seen[start] = true;
        while let Some(i) = stack.pop() {
            let (x, y) = (i % cols, i / cols);
            n += 1;
            (x0, y0, x1, y1) = (x0.min(x), y0.min(y), x1.max(x), y1.max(y));
            // Quiet parts of a video lie between the moving ones.
            for dy in -3i64..=3 {
                for dx in -3i64..=3 {
                    let (nx, ny) = (x as i64 + dx, y as i64 + dy);
                    if nx < 0 || ny < 0 || nx >= cols as i64 || ny >= rows as i64 {
                        continue;
                    }
                    let j = ny as usize * cols + nx as usize;
                    if hits[j] > 0 && !seen[j] {
                        seen[j] = true;
                        stack.push(j);
                    }
                }
            }
        }
        let c = CELL as i64;
        let r = [
            x0 as i64 * c,
            y0 as i64 * c,
            (x1 - x0 + 1) as i64 * c,
            (y1 - y0 + 1) as i64 * c,
        ];
        if r[2] >= 96 && r[3] >= 64 && n >= 8 {
            found.push((r, n));
        }
    }
    found.sort_by_key(|(r, n)| std::cmp::Reverse((*n, r[2] * r[3])));
    found.into_iter().take(6).map(|(r, _)| r).collect()
}

/// The languages to read with, best first: one with accents reads English as
/// well, the English one loses "BIBLIOTHÈQUE".
pub fn reading_order(mine: &[String], can: &[String]) -> Vec<String> {
    let base = |t: &str| t.split('-').next().unwrap_or(t).to_ascii_lowercase();
    let mut out: Vec<String> = Vec::new();
    let mut add = |t: &String| {
        if !out.contains(t) {
            out.push(t.clone());
        }
    };
    let matching = |t: &String| {
        can.iter()
            .find(|c| *c == t)
            .or_else(|| can.iter().find(|c| base(c) == base(t)))
    };
    for t in mine.iter().filter(|t| base(t) != "en") {
        matching(t).into_iter().for_each(&mut add);
    }
    for t in mine.iter() {
        matching(t).into_iter().for_each(&mut add);
    }
    can.iter().for_each(&mut add);
    out
}

/// Twice the size in each direction, with the pixels between them: small
/// letters are read much better.
pub fn double(src: &Bgra) -> Bgra {
    let (w, h) = (src.width as usize, src.height as usize);
    let mut data = vec![0u8; w * h * 16];
    for y in 0..h {
        let below = if y + 1 < h { y + 1 } else { y };
        for x in 0..w {
            let right = if x + 1 < w { x + 1 } else { x };
            let at = |x: usize, y: usize| (y * w + x) * 4;
            let (a, b, c, d) = (at(x, y), at(right, y), at(x, below), at(right, below));
            let (o0, o1) = ((y * 2 * w * 2 + x * 2) * 4, ((y * 2 + 1) * w * 2 + x * 2) * 4);
            for k in 0..4 {
                let [p, q, r, s] = [a, b, c, d].map(|i| src.data[i + k] as u16);
                data[o0 + k] = p as u8;
                data[o0 + 4 + k] = ((p + q) / 2) as u8;
                data[o1 + k] = ((p + r) / 2) as u8;
                data[o1 + 4 + k] = ((p + q + r + s) / 4) as u8;
            }
        }
    }
    Bgra {
        width: src.width * 2,
        height: src.height * 2,
        data,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn w(t: &str, x: f64, w: f64) -> Word {
        (t.into(), [x, 40.0, w, 14.0])
    }

    #[test]
    fn a_menu_is_several_things_and_a_button_is_one() {
        let line = vec![
            w("MAGASIN", 78.0, 82.0),
            w("BIBLIOTHÈQUE", 181.0, 130.0),
            w("Jouer", 400.0, 40.0),
            w("maintenant", 445.0, 80.0),
            w("•", 560.0, 4.0),
        ];
        let found: Vec<String> = pieces(line).into_iter().map(|p| p.0).collect();
        assert_eq!(found, ["MAGASIN", "BIBLIOTHÈQUE", "Jouer maintenant"]);
    }

    #[test]
    fn an_accent_does_not_join_a_menu() {
        // As they were read from the picture: BIBLIOTHÈQUE is 20 high.
        let line: Vec<Word> = vec![
            ("BIBLIOTHÈQUE".into(), [181.0, 38.0, 138.0, 20.0]),
            ("COMMUNAUTÉ".into(), [336.0, 38.0, 130.0, 18.0]),
            ("AVATAR".into(), [481.0, 41.0, 72.0, 14.0]),
        ];
        let found: Vec<String> = pieces(line).into_iter().map(|p| p.0).collect();
        assert_eq!(found, ["BIBLIOTHÈQUE", "COMMUNAUTÉ", "AVATAR"]);
        let text = ["Jeu", "de", "stratégie", "en", "temps", "réel"];
        let mut x = 100.0;
        let line = text
            .iter()
            .map(|t| {
                let wide = t.chars().count() as f64 * 7.0;
                x += wide + 5.0;
                (t.to_string(), [x - wide - 5.0, 10.0, wide, 13.0])
            })
            .collect();
        assert_eq!(pieces(line).len(), 1);
    }

    #[test]
    fn the_box_of_a_button_holds_all_its_words() {
        let p = pieces(vec![w("Jouer", 400.0, 40.0), w("maintenant", 445.0, 80.0)]);
        assert_eq!(p[0].1, [400.0, 40.0, 125.0, 14.0]);
    }

    #[test]
    fn a_number_keeps_its_comma() {
        let first = vec![
            w("142 heures", 100.0, 74.0),
            w("1-27", 300.0, 30.0),
            w("2019", 400.0, 30.0),
        ];
        let second = vec![
            w("14,2 heures", 101.0, 73.0),
            w("1:27", 300.0, 30.0),
            w("2018", 400.0, 30.0),
        ];
        let found: Vec<String> = both(first, second).into_iter().map(|p| p.0).collect();
        assert_eq!(found, ["14,2 heures", "1:27", "2019"]);
    }

    #[test]
    fn a_second_reading_only_adds_what_was_missed() {
        let first = vec![w("Parcourir", 100.0, 50.0), w("Matériel", 300.0, 50.0)];
        let second = vec![
            w("Parcounr", 102.0, 48.0),
            w("Catégories", 200.0, 60.0),
            w("•l", 400.0, 5.0),
        ];
        let found: Vec<String> = both(first, second).into_iter().map(|p| p.0).collect();
        assert_eq!(found, ["Parcourir", "Matériel", "Catégories"]);
    }

    fn shot(moved: Option<(usize, usize, usize, usize, u8)>) -> Bgra {
        let mut s = Bgra::black(640, 480);
        if let Some((x0, y0, w, h, v)) = moved {
            for y in y0..y0 + h {
                for x in x0..x0 + w {
                    let i = (y * 640 + x) * 4;
                    s.data[i..i + 3].fill(v);
                }
            }
        }
        s
    }

    #[test]
    fn a_playing_video_is_found_and_a_blinking_cursor_is_not() {
        let video = [10, 60, 110].map(|v| shot(Some((160, 96, 320, 192, v))));
        assert_eq!(moving(&video), [[160, 96, 320, 192]]);
        let cursor = [0, 255, 0].map(|v| shot(Some((200, 200, 2, 16, v))));
        assert!(moving(&cursor).is_empty());
        assert!(moving(&[shot(None), shot(None)]).is_empty());
        assert!(moving(&[]).is_empty());
    }

    #[test]
    fn a_language_with_accents_reads_first() {
        let s = |v: &[&str]| v.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        let can = s(&["en-GB", "en-US", "fr-CA", "fr-FR"]);
        assert_eq!(
            reading_order(&s(&["en-US", "en-CA", "fr-CA", "fr-FR"]), &can)[0],
            "fr-CA"
        );
        assert_eq!(reading_order(&s(&["en-US"]), &s(&["en-US"])), ["en-US"]);
        assert_eq!(reading_order(&s(&["pt-BR"]), &s(&["en-US"])), ["en-US"]);
        assert!(reading_order(&s(&["en-US"]), &[]).is_empty());
    }

    #[test]
    fn a_picture_is_doubled_with_the_pixels_between() {
        let src = Bgra {
            width: 2,
            height: 1,
            data: vec![0, 0, 0, 255, 100, 100, 100, 255],
        };
        let d = double(&src);
        assert_eq!((d.width, d.height), (4, 2));
        assert_eq!(
            d.data[..16],
            [0, 0, 0, 255, 50, 50, 50, 255, 100, 100, 100, 255, 100, 100, 100, 255]
        );
    }
}
