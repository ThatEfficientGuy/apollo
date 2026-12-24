//! How his message boxes look: colours, size, font, place. The user changes
//! it by saying so ("black text on white", "bigger", "on the left"); the brain
//! turns that into the short words read here (`boxes.py`), and the look is
//! kept with the app's settings.

use serde::{Deserialize, Serialize};

pub type Rgb = [u8; 3];

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Look {
    pub text: Rgb,
    pub back: Rgb,
    /// Letters, in points.
    pub size: f32,
    /// Of one box, in points; 0: as wide as the text needs.
    pub width: f32,
    /// One of [`FONTS`].
    pub font: String,
    pub bold: bool,
    /// `top`, `left`, `bottom-right`, `middle`, ..., or `25% 40%`: so far
    /// from the left and from the top, 100% being the other side.
    pub place: String,
    /// 1: nothing shows through.
    pub solid: f32,
    /// Of the corners.
    pub round: f32,
}

impl Default for Look {
    fn default() -> Self {
        Look {
            text: [255, 255, 255],
            back: [31, 32, 36],
            size: 17.0,
            width: 0.0,
            font: "segoe".into(),
            bold: false,
            place: "top".into(),
            solid: 1.0,
            round: 18.0,
        }
    }
}

/// Name, file, file of the bold letters. All come with Windows.
pub const FONTS: [(&str, &str, &str); 14] = [
    ("segoe", "segoeui.ttf", "seguisb.ttf"),
    ("arial", "arial.ttf", "arialbd.ttf"),
    ("calibri", "calibri.ttf", "calibrib.ttf"),
    ("verdana", "verdana.ttf", "verdanab.ttf"),
    ("tahoma", "tahoma.ttf", "tahomabd.ttf"),
    ("trebuchet", "trebuc.ttf", "trebucbd.ttf"),
    ("times", "times.ttf", "timesbd.ttf"),
    ("georgia", "georgia.ttf", "georgiab.ttf"),
    ("consolas", "consola.ttf", "consolab.ttf"),
    ("courier", "cour.ttf", "courbd.ttf"),
    ("comic", "comic.ttf", "comicbd.ttf"),
    ("handwriting", "segoepr.ttf", "segoeprb.ttf"),
    ("ink", "Inkfree.ttf", "Inkfree.ttf"),
    ("impact", "impact.ttf", "impact.ttf"),
];

pub const PLACES: [&str; 9] = [
    "top",
    "top-left",
    "top-right",
    "left",
    "middle",
    "right",
    "bottom",
    "bottom-left",
    "bottom-right",
];

/// What the user wants done with the message on the screen.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Do {
    Hide,
    /// The last one again.
    Show,
    /// It stays, through the next tasks too.
    Keep,
    Next,
    Previous,
}

/// One change, or one thing to do. None: no such words.
#[derive(Debug, Clone, PartialEq)]
pub enum Said {
    Look(Look),
    Do(Do),
    Undo,
}

const SIZES: (f32, f32) = (11.0, 44.0);
const WIDTHS: (f32, f32) = (240.0, 1100.0);

impl Look {
    /// The file its letters are in: (normal, bold).
    pub fn files(&self) -> (&'static str, &'static str) {
        let (_, normal, bold) = FONTS.iter().find(|f| f.0 == self.font).unwrap_or(&FONTS[0]);
        (normal, bold)
    }

    /// `size +`, `colors #000000 #ffffff`, `place left`, several with `;`.
    pub fn after(&self, words: &str) -> Option<Said> {
        let mut look = self.clone();
        for part in words.split(';').map(str::trim).filter(|p| !p.is_empty()) {
            let (what, how) = part.split_once(' ').unwrap_or((part, ""));
            let how = how.trim();
            match what {
                "hide" => return Some(Said::Do(Do::Hide)),
                "show" => return Some(Said::Do(Do::Show)),
                "keep" => return Some(Said::Do(Do::Keep)),
                "next" => return Some(Said::Do(Do::Next)),
                "previous" => return Some(Said::Do(Do::Previous)),
                "undo" => return Some(Said::Undo),
                "reset" => look = Look::default(),
                "size" => {
                    let k = step(how, 1.25, look.size)?;
                    // The box grows with its letters.
                    if look.width > 0.0 {
                        look.width *= k / look.size;
                    }
                    look.size = k;
                }
                "width" => {
                    let now = if look.width > 0.0 { look.width } else { 405.0 };
                    look.width = step(how, 1.3, now)?;
                }
                "colors" => {
                    let (text, back) = how.split_once(' ')?;
                    let (text, back) = (rgb(text), rgb(back.trim()));
                    if text.is_none() && back.is_none() {
                        return None;
                    }
                    look.text = text.unwrap_or(look.text);
                    look.back = back.unwrap_or(look.back);
                    // Only one was named: the other one makes it readable.
                    if text.is_none() && contrast(look.text, look.back) < READABLE {
                        look.text = opposite(look.back);
                    } else if back.is_none() && contrast(look.text, look.back) < READABLE {
                        look.back = opposite(look.text);
                    }
                }
                "swap" => (look.text, look.back) = (look.back, look.text),
                "font" if how == "next" => {
                    let now = FONTS.iter().position(|f| f.0 == look.font).unwrap_or(0);
                    look.font = FONTS[(now + 1) % FONTS.len()].0.into();
                }
                "font" => look.font = FONTS.iter().find(|f| f.0 == how)?.0.into(),
                "bold" => look.bold = how != "off",
                "place" => look.place = PLACES.iter().find(|p| **p == how)?.to_string(),
                // `at 25 -`: a quarter from the left, as high as it is.
                "at" => {
                    let (x, y) = how.split_once(' ')?;
                    let now = spot(&look.place)?;
                    let or = |t: &str, d: f32| if t.trim() == "-" { Some(d) } else { number(t) };
                    look.place = spelled(or(x, now.0)?, or(y, now.1)?);
                }
                // `nudge -8 0`: a little to the left of where it is.
                "nudge" => {
                    let (x, y) = how.split_once(' ')?;
                    let now = spot(&look.place)?;
                    look.place = spelled(now.0 + number(x)?, now.1 + number(y)?);
                }
                "solid" => {
                    look.solid = match how {
                        "+" => look.solid + 0.2,
                        "-" => look.solid - 0.2,
                        n => n.parse::<f32>().ok()?,
                    }
                }
                "round" => {
                    look.round = match how {
                        "+" => look.round + 10.0,
                        "-" => look.round - 10.0,
                        n => n.parse::<f32>().ok()?,
                    }
                }
                _ => return None,
            }
        }
        Some(Said::Look(look.fixed()))
    }

    /// Whatever was asked for, or stands in the file, it can be read.
    pub fn fixed(mut self) -> Look {
        let or = |x: f32, d: f32| if x.is_finite() { x } else { d };
        self.size = or(self.size, 17.0).clamp(SIZES.0, SIZES.1);
        self.width = or(self.width, 0.0);
        if self.width > 0.0 {
            self.width = self.width.clamp(WIDTHS.0, WIDTHS.1);
        }
        self.solid = or(self.solid, 1.0).clamp(0.55, 1.0);
        self.round = or(self.round, 18.0).clamp(0.0, 34.0);
        self.text = readable(self.text, self.back);
        // See-through over a white page and a black one: still to be read.
        while self.solid < 1.0
            && [0.0, 255.0].iter().any(|behind| {
                let seen = self
                    .back
                    .map(|v| (f32::from(v) * self.solid + behind * (1.0 - self.solid)) as u8);
                contrast(self.text, seen) < READABLE
            })
        {
            self.solid = (self.solid + 0.02).min(1.0);
        }
        if !FONTS.iter().any(|f| f.0 == self.font) {
            self.font = FONTS[0].0.into();
        }
        self.place = match spot(&self.place) {
            Some(_) if PLACES.contains(&self.place.as_str()) => self.place,
            Some((x, y)) => spelled(x, y),
            None => PLACES[0].into(),
        };
        self
    }
}

/// Where a place is: percent from the left and from the top.
pub fn spot(place: &str) -> Option<(f32, f32)> {
    if PLACES.contains(&place) {
        let side = |low: &str, high: &str| match () {
            _ if place.contains(low) => 0.0,
            _ if place.contains(high) => 100.0,
            _ => 50.0,
        };
        return Some((side("left", "right"), side("top", "bottom")));
    }
    let (x, y) = place.split_once(' ')?;
    Some((number(x.strip_suffix('%')?)?, number(y.strip_suffix('%')?)?))
}

fn spelled(x: f32, y: f32) -> String {
    format!("{}% {}%", x.clamp(0.0, 100.0).round(), y.clamp(0.0, 100.0).round())
}

fn number(text: &str) -> Option<f32> {
    text.trim().parse().ok().filter(|n: &f32| n.is_finite())
}

/// `+`, `++`, `-`, `--` in steps, or a number.
fn step(how: &str, k: f32, now: f32) -> Option<f32> {
    Some(match how {
        "+" => now * k,
        "++" => now * k * k * k,
        "-" => now / k,
        "--" => now / (k * k),
        // `*1.15`: 15% more than it is.
        n if n.starts_with('*') => now * number(&n[1..]).filter(|n| *n > 0.0)?,
        n => n.parse().ok().filter(|n: &f32| n.is_finite() && *n > 0.0)?,
    })
}

fn rgb(text: &str) -> Option<Rgb> {
    let hex = text.strip_prefix('#').filter(|h| h.len() == 6 && h.is_ascii())?;
    let part = |i: usize| u8::from_str_radix(&hex[i..i + 2], 16).ok();
    Some([part(0)?, part(2)?, part(4)?])
}

/// The least difference between letters and what is behind them (WCAG AA).
pub const READABLE: f32 = 4.5;

fn light(c: Rgb) -> f32 {
    let part = |v: u8| {
        let v = f32::from(v) / 255.0;
        if v <= 0.04045 {
            v / 12.92
        } else {
            ((v + 0.055) / 1.055).powf(2.4)
        }
    };
    0.2126 * part(c[0]) + 0.7152 * part(c[1]) + 0.0722 * part(c[2])
}

pub fn contrast(a: Rgb, b: Rgb) -> f32 {
    let (a, b) = (light(a), light(b));
    (a.max(b) + 0.05) / (a.min(b) + 0.05)
}

fn opposite(c: Rgb) -> Rgb {
    let (white, black) = ([255, 255, 255], [0, 0, 0]);
    if contrast(c, white) >= contrast(c, black) {
        white
    } else {
        black
    }
}

/// `text`, or darker or lighter until it can be read on `back`.
fn readable(text: Rgb, back: Rgb) -> Rgb {
    if contrast(text, back) >= READABLE {
        return text;
    }
    let to = opposite(back);
    for step in 1..=10 {
        let k = step as f32 / 10.0;
        let mix = |i: usize| (f32::from(text[i]) * (1.0 - k) + f32::from(to[i]) * k).round() as u8;
        let mixed = [mix(0), mix(1), mix(2)];
        if contrast(mixed, back) >= READABLE {
            return mixed;
        }
    }
    to
}

#[cfg(test)]
mod tests {
    use super::*;

    fn look(words: &str) -> Look {
        match Look::default().after(words) {
            Some(Said::Look(l)) => l,
            other => panic!("{words}: {other:?}"),
        }
    }

    #[test]
    fn the_words_of_the_brain() {
        assert_eq!(look("size +").size, 17.0 * 1.25);
        assert_eq!(look("size 24").size, 24.0);
        assert!(look("width +").width > 500.0);
        let paper = look("colors #000000 #ffffff");
        assert_eq!((paper.text, paper.back), ([0, 0, 0], [255, 255, 255]));
        let blue = look("colors - #1e5ab4");
        assert_eq!((blue.text, blue.back), ([255, 255, 255], [30, 90, 180]));
        let white = look("colors #000000 #ffffff; colors - #1e5ab4");
        assert_eq!(white.text, [255, 255, 255], "not grey");
        assert_eq!(look("font comic").files(), ("comic.ttf", "comicbd.ttf"));
        assert_eq!(look("font next").font, "arial");
        assert_eq!(look("place bottom-left").place, "bottom-left");
        let many = look("size +; colors #000000 #ffffff; place left");
        assert!(many.size > 17.0 && many.back == [255, 255, 255] && many.place == "left");
        assert_eq!(look("size 24; reset"), Look::default());
        assert_eq!(look("size 20; size *1.15").size, 20.0 * 1.15);
        // "To the left ... a little to the right ... 25% ... top center."
        assert_eq!(look("place left; nudge 8 0").place, "8% 50%");
        assert_eq!(look("nudge 8 0").place, "58% 0%");
        assert_eq!(look("place left; nudge 8 0; at 25 -").place, "25% 50%");
        assert_eq!(look("place right; nudge 30 0; nudge -10 -200").place, "90% 0%");
        assert_eq!(look("at 25 -; place top").place, "top");
        assert_eq!(Look::default().after("hide"), Some(Said::Do(Do::Hide)));
        assert_eq!(Look::default().after("undo"), Some(Said::Undo));
        for nonsense in [
            "",
            "colors red blue",
            "colors - -",
            "size big",
            "font wingdings",
            "place moon",
            "size nan",
            "size *0",
            "size *x",
            "at 25",
            "at x 3",
            "nudge 5",
            "nudge inf 0",
            "dance",
        ] {
            if nonsense.is_empty() {
                continue;
            }
            assert_eq!(Look::default().after(nonsense), None, "{nonsense}");
        }
    }

    #[test]
    fn it_can_always_be_read() {
        // Yellow on white, white on white, grey on grey.
        for (text, back) in [
            ("#ffff00", "#ffffff"),
            ("#ffffff", "#ffffff"),
            ("#808080", "#7f7f7f"),
            ("#0000ff", "#000000"),
            ("#ff0000", "#00ff00"),
        ] {
            let l = look(&format!("colors {text} {back}"));
            assert!(
                contrast(l.text, l.back) >= READABLE,
                "{text} on {back} became {:?}",
                l.text
            );
        }
        // Only the text is named, and it is as dark as the box.
        let l = look("colors #000000 -");
        assert_eq!((l.text, l.back), ([0, 0, 0], [255, 255, 255]));
        let mut l = Look::default();
        for _ in 0..40 {
            l = match l.after("size +").unwrap() {
                Said::Look(l) => l,
                _ => unreachable!(),
            };
        }
        assert_eq!(l.size, SIZES.1);
        for _ in 0..40 {
            l = match l.after("size -").unwrap() {
                Said::Look(l) => l,
                _ => unreachable!(),
            };
        }
        assert_eq!(l.size, SIZES.0);
        for colors in [
            "",
            "colors #000000 #ffffff; ",
            "colors - #1e5ab4; ",
            "colors #ffd84d #000000; ",
        ] {
            let l = look(&format!("{colors}solid 0"));
            let over = |b: f32| l.back.map(|v| (f32::from(v) * l.solid + b * (1.0 - l.solid)) as u8);
            assert!(
                contrast(l.text, over(0.0)) >= READABLE && contrast(l.text, over(255.0)) >= READABLE,
                "{colors}{}",
                l.solid
            );
            assert!(l.solid < 1.0, "{colors}");
        }
    }

    #[test]
    fn a_broken_file_gives_a_readable_box() {
        let l: Look =
            serde_json::from_str(r#"{"size": 900, "text": [31,32,36], "font": "x", "place": "", "solid": -4}"#)
                .unwrap();
        let l = l.fixed();
        assert!(
            l.size == SIZES.1
                && contrast(l.text, l.back) >= READABLE
                && l.font == "segoe"
                && l.place == "top"
                && l.solid >= 0.55
        );
    }
}
