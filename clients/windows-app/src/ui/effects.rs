//! What happens around the Freefall cursor: the thread of cloud that links it
//! to the cloud it came from, the puffs it sheds, and a small gesture for each
//! kind of action, so that whoever watches can tell what Freefall is doing.
//! Places are screen points; `Stage::under` and `Stage::over` draw them.

use super::flight::{Pose, Spring};
use super::*;
use egui::epaint::{Mesh, Vertex, WHITE_UV};

const MIST: Color32 = Color32::from_rgb(126, 158, 188);
const EDGE: Color32 = Color32::from_rgb(120, 170, 214);
const DEEP: Color32 = Color32::from_rgb(12, 68, 124);

/// An action, as the user would name it.
#[derive(Clone, Debug, PartialEq)]
pub(super) enum Act {
    /// It only goes there and looks.
    Point,
    Click,
    Double,
    Right,
    Type(String),
    Keys(Vec<String>),
    /// Which way the page is scrolled: 1 down, -1 up; `true` when sideways.
    Scroll(f32, bool),
    /// To where, from where it is pressed.
    Drag(Vec2),
    Open(String),
    Close,
    Workspace(String),
    Copy,
}

impl Act {
    /// The gesture for a command line, None for one that does nothing here.
    pub fn of(line: &str) -> Option<Act> {
        let line = line.trim();
        let (verb, rest) = line.split_once(' ').unwrap_or((line, ""));
        let rest = rest.trim();
        let numbers = || -> Vec<f32> {
            rest.split([' ', ','])
                .filter(|t| !t.is_empty())
                .map_while(|t| t.parse().ok())
                .collect()
        };
        Some(match verb.to_ascii_lowercase().as_str() {
            "click" if rest.contains("right") => Act::Right,
            "click" if rest.contains("x2") => Act::Double,
            "click" | "left_click" => Act::Click,
            "press" if rest.starts_with('#') => Act::Click,
            "double" | "double_click" => Act::Double,
            "right" | "right_click" | "rightclick" => Act::Right,
            "press" | "hotkey" | "key" => Act::Keys(
                rest.split(['+', ' '])
                    .filter(|k| !k.is_empty())
                    .take(5)
                    .map(key_label)
                    .collect(),
            ),
            "type" => {
                let text = if rest.starts_with('#') {
                    rest.split_once(' ').map_or("", |(_, t)| t)
                } else {
                    rest
                };
                Act::Type(text.trim().trim_matches('"').to_string())
            }
            "scroll" => {
                let n = numbers();
                let (dx, dy) = (n.get(2).copied().unwrap_or(0.0), n.get(3).copied().unwrap_or(0.0));
                if dx.abs() > dy.abs() {
                    Act::Scroll(dx.signum(), true)
                } else {
                    Act::Scroll(dy.signum(), false)
                }
            }
            "drag" => match numbers()[..] {
                [x1, y1, x2, y2, ..] => Act::Drag(Vec2::new(x2 - x1, y2 - y1)),
                _ => Act::Click,
            },
            "open" => {
                let what = rest.trim_matches('"');
                let what = what.split_once("://").map_or(what, |(_, u)| u);
                Act::Open(what.trim_start_matches("www.").to_string())
            }
            "copy" => Act::Copy,
            "move" | "focus" => Act::Point,
            _ => return None,
        })
    }

    /// The gesture for something the brain does itself ("Closing Blender").
    pub fn of_label(doing: &str) -> Option<Act> {
        let last = || doing.split_whitespace().last().unwrap_or("").to_string();
        if doing.starts_with("Closing") {
            Some(Act::Close)
        } else if doing.starts_with("Workspace") || doing.starts_with("Moving") {
            Some(Act::Workspace(last()))
        } else {
            None
        }
    }

    /// How long it is shown, and how long before the next one may start.
    fn times(&self) -> (f64, f64) {
        match self {
            Act::Point => (0.40, 0.12),
            Act::Click | Act::Right => (0.62, 0.30),
            Act::Double => (0.78, 0.42),
            Act::Type(text) => {
                let n = letters(text).count() as f64;
                (HANG + 0.40 + n * LETTER, HANG + 0.22 + n * LETTER)
            }
            Act::Keys(_) => (0.95, 0.55),
            Act::Scroll(..) => (0.80, 0.45),
            Act::Drag(_) => (0.95, 0.60),
            Act::Open(_) => (1.00, 0.55),
            Act::Close => (0.70, 0.45),
            Act::Workspace(_) => (1.00, 0.55),
            Act::Copy => (0.80, 0.45),
        }
    }
}

/// One letter falls in after the other, this many seconds apart.
const LETTER: f64 = 0.045;
/// The word hangs over the cursor this long before its letters drop.
const HANG: f64 = 0.30;

fn letters(text: &str) -> impl Iterator<Item = char> + '_ {
    text.chars().filter(|c| !c.is_whitespace()).take(18)
}

/// A little ball of cloud (or a drop, or confetti) on its way.
#[derive(Clone, Copy, Debug)]
struct Puff {
    at: Pos2,
    speed: Vec2,
    falls: f32,
    born: f64,
    life: f64,
    size: f32,
    grows: f32,
    color: Color32,
    solid: f32,
    /// How much of it is solid: little for mist, more for a ball.
    core: f32,
}

/// A bead of light on the thread: down with an action, up with its result.
#[derive(Clone, Copy, Debug)]
struct Bead {
    born: f64,
    up: bool,
}
const BEAD: f64 = 0.50;

/// What the stage needs to know about this moment.
#[derive(Clone, Copy)]
pub(super) struct Now<'a> {
    pub at: f64,
    pub pose: Option<&'a Pose>,
    pub landed: bool,
    pub state: pointer::State,
    /// How long the state has lasted.
    pub since: f32,
    /// The middle of the cloud.
    pub cloud: Pos2,
}

#[derive(Default)]
pub(super) struct Stage {
    waiting: Vec<(Act, f64)>,
    playing: Vec<(Act, f64)>,
    /// When the next waiting act may start.
    free_at: f64,
    puffs: Vec<Puff>,
    beads: Vec<Bead>,
    /// The middle of the thread, as it swings.
    slack: (Spring, Spring),
    /// Where the thread holds the cloud and the cursor.
    ends: Option<(Pos2, Pos2)>,
    /// How much of the thread shows.
    shown: Spring,
    was_out: bool,
    shed: f32,
    last_tip: Option<Pos2>,
    next_thought: f64,
    burst_for: Option<f64>,
    /// Which side the label is on: 0 right, 1 left, with the way between.
    side: Spring,
    pub left: bool,
    clock: f64,
    seed: u32,
}

/// How far down the thread goes from the cloud's middle.
const HOOK: Vec2 = Vec2::new(6.0, 20.0);

impl Stage {
    fn random(&mut self) -> f32 {
        self.seed = self.seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
        (self.seed >> 8) as f32 / (1u32 << 24) as f32
    }

    /// An action was sent: its gesture plays once the cursor is there.
    pub fn cue(&mut self, act: Act, now: f64) {
        self.waiting.push((act, now));
        if self.waiting.len() > 6 {
            self.waiting.remove(0);
        }
        self.beads.push(Bead { born: now, up: false });
    }

    /// Its result came back.
    pub fn result(&mut self, now: f64) {
        if self.was_out {
            self.beads.push(Bead { born: now, up: true });
        }
    }

    /// Something is still being shown at the target.
    pub fn busy(&self, now: f64) -> bool {
        !self.waiting.is_empty() || self.playing.iter().any(|(a, t)| now < t + a.times().0)
    }

    pub fn clear(&mut self) {
        *self = Stage {
            seed: self.seed,
            clock: self.clock,
            ..Default::default()
        };
    }

    pub fn side(&self) -> f32 {
        self.side.at.clamp(0.0, 1.0)
    }

    /// Whether anything is left to draw.
    pub fn empty(&self) -> bool {
        self.puffs.is_empty() && self.playing.is_empty() && !self.was_out && self.shown.at < 0.01
    }

    /// Move everything up to `now`. Returns the tap the cursor gets from an
    /// act that starts now: how hard it rocks.
    pub fn step(&mut self, now: Now) -> f32 {
        let dt = (now.at - self.clock).clamp(0.0, 0.05) as f32;
        self.clock = now.at;
        let mut rock = 0.0;
        // An act without a flight (no place to go) does not wait for ever.
        self.waiting.retain(|(_, t)| now.at < t + 3.0);
        self.playing.retain(|(a, t)| now.at < t + a.times().0);
        self.puffs.retain(|p| now.at < p.born + p.life);
        self.beads.retain(|b| now.at < b.born + BEAD);
        if let (true, Some(pose)) = (now.landed, now.pose)
            && !self.waiting.is_empty()
            && now.at >= self.free_at
        {
            let (act, _) = self.waiting.remove(0);
            self.free_at = now.at + act.times().1;
            rock = self.begin(&act, pose.tip, now.at);
            self.playing.push((act, now.at));
        }
        for p in &mut self.puffs {
            p.speed *= 1.0 - (2.6 * dt).min(0.5);
            p.speed.y += p.falls * dt;
            p.at += p.speed * dt;
        }
        self.pass_through_the_cloud(now);
        if let Some(pose) = now.pose {
            self.trail(pose, now.at);
            self.feel(now, pose);
        } else {
            self.last_tip = None;
        }
        let side = if self.left { 1.0 } else { 0.0 };
        for _ in 0..8 {
            self.side.pull(side, 26.0, 1.0, dt / 8.0);
        }
        self.swing(now, dt);
        rock
    }

    /// Puffs fall off the cloud as the cursor leaves it and comes back.
    fn pass_through_the_cloud(&mut self, now: Now) {
        let out = now.pose.is_some();
        if out != self.was_out {
            self.was_out = out;
            self.last_tip = None;
            let hook = now.cloud + HOOK;
            for i in 0..7 {
                let side = (i as f32 - 3.0) / 3.0;
                let r = self.random();
                self.puff(
                    hook + Vec2::new(side * 20.0, -4.0 + r * 5.0),
                    Vec2::new(side * 48.0, 26.0 + 44.0 * r),
                    (3.6 + 3.0 * r, 0.6),
                    0.55 + 0.25 * f64::from(r),
                    now.at,
                );
            }
        }
    }

    fn puff(&mut self, at: Pos2, speed: Vec2, (size, solid): (f32, f32), life: f64, now: f64) {
        self.puffs.push(Puff {
            at,
            speed,
            falls: 0.0,
            born: now,
            life,
            size,
            grows: 0.9,
            color: Color32::WHITE,
            solid,
            core: 0.5,
        });
        if self.puffs.len() > 240 {
            self.puffs.remove(0);
        }
    }

    /// Puffs come loose behind it, by distance: the same wisp at any speed.
    fn trail(&mut self, pose: &Pose, now: f64) {
        let tail = pose.tip + tail_of(pose);
        let last = self.last_tip.replace(tail).unwrap_or(tail);
        let step = tail - last;
        if pose.speed.length() < 220.0 || step.length() > 400.0 {
            self.shed = 0.0;
            return;
        }
        self.shed += step.length();
        while self.shed > 7.0 {
            self.shed -= 7.0;
            let (a, b, c) = (self.random(), self.random(), self.random());
            let back = step * (self.shed / step.length().max(0.1)).min(1.0);
            self.puff(
                tail - back + Vec2::new(a - 0.5, b - 0.5) * 7.0,
                pose.speed * 0.06 + Vec2::new(a - 0.5, b - 0.7) * 22.0,
                ((3.4 + 5.2 * c * c) * pose.scale, 0.30 * pose.alpha),
                0.26 + 0.34 * f64::from(c),
                now,
            );
            if let Some(puff) = self.puffs.last_mut() {
                puff.core = 0.12;
            }
        }
    }

    /// What it feels like: thinking, done, or it went wrong.
    fn feel(&mut self, now: Now, pose: &Pose) {
        use pointer::State;
        let body = pose.tip + tail_of(pose);
        match now.state {
            State::Thinking if now.landed && now.at >= self.next_thought => {
                // Thoughts rise from it, and it asks the cloud.
                self.next_thought = now.at + 0.42;
                let r = self.random();
                self.puff(
                    body + Vec2::new(9.0 + 5.0 * r, -10.0),
                    Vec2::new(16.0 + 12.0 * r, -52.0 - 16.0 * r),
                    (2.4 + 2.2 * r, 0.95),
                    1.0,
                    now.at,
                );
                if r > 0.55 {
                    self.beads.push(Bead { born: now.at, up: true });
                }
            }
            State::Error if now.since < 1.3 && now.at >= self.next_thought => {
                // A small shower.
                self.next_thought = now.at + 0.055;
                let r = self.random();
                self.puffs.push(Puff {
                    at: body + Vec2::new((r - 0.5) * 24.0, 11.0),
                    speed: Vec2::new(0.0, 50.0),
                    falls: 620.0,
                    born: now.at,
                    life: 0.46,
                    size: 2.7,
                    grows: -0.2,
                    color: Color32::from_rgb(92, 158, 214),
                    solid: 0.95,
                    core: 0.6,
                });
            }
            State::Done => {
                // Once per "done": confetti of cloud, sky and leaf.
                let began = now.at - f64::from(now.since);
                if self.burst_for.is_none_or(|t| (t - began).abs() > 0.3) {
                    self.burst_for = Some(began);
                    for i in 0..20 {
                        let r = self.random();
                        let a = i as f32 / 20.0 * std::f32::consts::TAU + r;
                        self.puffs.push(Puff {
                            at: body,
                            speed: Vec2::angled(a) * (120.0 + 130.0 * r) + Vec2::new(0.0, -90.0),
                            falls: 330.0,
                            born: now.at,
                            life: 0.65 + 0.35 * f64::from(r),
                            size: 3.0 + 2.4 * r,
                            grows: -0.45,
                            color: [Color32::WHITE, ACCENT_LIGHT, Color32::from_rgb(120, 200, 140)][i % 3],
                            solid: 1.0,
                            core: 0.7,
                        });
                    }
                }
            }
            _ => {}
        }
    }

    /// The thread's middle hangs, and lags behind both ends.
    fn swing(&mut self, now: Now, dt: f32) {
        let Some(pose) = now.pose else {
            self.shown.pull(0.0, 26.0, 1.0, dt);
            if let Some((a, b)) = &mut self.ends {
                *b += (*a - *b) * (dt * 16.0).min(1.0); // it is drawn in
            }
            return;
        };
        let a = now.cloud + HOOK;
        let b = pose.tip + tail_of(pose);
        let far = (b - a).length();
        let fast = pose.speed.length();
        // Taut when it flies, slack when it rests.
        let slack = (far * 0.10).min(56.0) * (1.0 - (fast / 1500.0).min(0.85));
        let middle = a + (b - a) * 0.5 + Vec2::new(0.0, slack);
        if self.ends.is_none() || self.shown.at < 0.02 {
            self.slack.0.at = middle.x;
            self.slack.1.at = middle.y;
        }
        self.ends = Some((a, b));
        let mut left = dt;
        while left > 0.0 {
            let slice = left.min(0.004);
            left -= slice;
            self.slack.0.pull(middle.x, 15.0, 0.30, slice);
            self.slack.1.pull(middle.y, 15.0, 0.30, slice);
            let shown = if fast > 200.0 { 1.0 } else { 0.62 };
            self.shown.pull(shown, 9.0, 1.0, slice);
        }
    }

    /// What starts with an act: puffs, and how hard the cursor rocks.
    fn begin(&mut self, act: &Act, tip: Pos2, now: f64) -> f32 {
        let ring = |stage: &mut Stage, n: usize, speed: f32, at: Pos2, size: f32| {
            for i in 0..n {
                let r = stage.random();
                let a = (i as f32 + r * 0.6) / n as f32 * std::f32::consts::TAU;
                stage.puff(
                    at + Vec2::angled(a) * 5.0,
                    Vec2::angled(a) * speed * (0.8 + 0.5 * r),
                    (size * (0.8 + 0.6 * r), 0.9),
                    0.34 + 0.14 * f64::from(r),
                    now + 0.07,
                );
            }
        };
        match act {
            Act::Click | Act::Right => {
                ring(self, 7, 120.0, tip, 2.3);
                2.2
            }
            Act::Double => {
                ring(self, 10, 150.0, tip, 2.4);
                2.8
            }
            Act::Close => {
                ring(self, 12, 135.0, tip + Vec2::new(-6.0, 6.0), 4.0);
                -3.2
            }
            Act::Open(_) => 3.0,
            Act::Keys(_) => 1.6,
            Act::Workspace(_) => 3.4,
            Act::Copy | Act::Drag(_) => 1.6,
            Act::Type(_) | Act::Scroll(..) | Act::Point => 0.0,
        }
    }

    /// How the acts move the cursor itself: its size, and where it nods to.
    pub fn touch(&self, now: f64) -> (f32, Vec2) {
        let (mut size, mut nod) = (1.0, Vec2::ZERO);
        let bump = |t: f64, long: f64| {
            if (0.0..long).contains(&t) {
                (t / long * std::f64::consts::PI).sin() as f32
            } else {
                0.0
            }
        };
        for (act, began) in &self.playing {
            let t = now - began;
            match act {
                // Down fast, up with a small bounce.
                Act::Click | Act::Right | Act::Copy => {
                    size *= 1.0 - 0.19 * bump(t, 0.15) + 0.06 * bump(t - 0.15, 0.16);
                }
                Act::Double => {
                    size *= 1.0 - 0.19 * bump(t, 0.12) - 0.19 * bump(t - 0.14, 0.12) + 0.06 * bump(t - 0.26, 0.16);
                }
                Act::Keys(_) => size *= 1.0 - 0.12 * bump(t - KEY_DOWN, 0.16),
                Act::Open(_) => size *= 1.0 - 0.14 * bump(t, 0.12) + 0.10 * bump(t - 0.12, 0.22),
                Act::Drag(_) => size *= 1.0 - 0.13 * bump(t, 0.75),
                Act::Type(text) => {
                    let n = letters(text).count() as f64;
                    let (begins, ends) = (HANG + 0.12, HANG + 0.22 + n * LETTER);
                    if t > begins && t < ends {
                        nod.y += (((t / LETTER) * std::f64::consts::PI).sin().abs() * 1.8) as f32;
                    }
                }
                Act::Scroll(way, sideways) => {
                    let k = 7.0 * way * (bump(t, 0.26) + 0.7 * bump(t - 0.26, 0.26));
                    nod += if *sideways {
                        Vec2::new(k, 0.0)
                    } else {
                        Vec2::new(0.0, k)
                    };
                }
                Act::Point | Act::Close | Act::Workspace(_) => {}
            }
        }
        (size, nod)
    }

    // ------------------------------------------------------------- drawing

    /// Behind the cursor: the thread, its beads and the puffs.
    pub fn under(&self, p: &egui::Painter, now: f64, shift: Vec2) {
        let mut mesh = Mesh::default();
        self.thread(&mut mesh, now, shift);
        for puff in self.puffs.iter().filter(|p| now >= p.born) {
            let k = ((now - puff.born) / puff.life).clamp(0.0, 1.0) as f32;
            // In quickly, out slowly.
            let a = puff.solid * (k * 9.0).min(1.0) * (1.0 - k) * (1.0 + 0.4 * k);
            let r = puff.size * (1.0 + puff.grows * k) * (0.6 + 0.4 * (k * 7.0).min(1.0));
            let at = puff.at + shift;
            if puff.color == Color32::WHITE {
                // A breath of blue round it, or it would be lost on white.
                disc(
                    &mut mesh,
                    at + Vec2::new(0.0, 0.8),
                    r + 2.0,
                    MIST,
                    a * 0.50,
                    puff.core * 0.8,
                );
            }
            if puff.falls > 500.0 {
                // A drop is long.
                for i in 1..4 {
                    disc(
                        &mut mesh,
                        at - Vec2::new(0.0, 1.9 * i as f32),
                        r * (1.0 - 0.2 * i as f32),
                        puff.color,
                        a,
                        0.5,
                    );
                }
            }
            disc(&mut mesh, at, r, puff.color, a, puff.core);
        }
        p.add(egui::Shape::mesh(mesh));
    }

    fn thread(&self, mesh: &mut Mesh, now: f64, shift: Vec2) {
        let Some((a, b)) = self.ends else { return };
        let shown = self.shown.at.clamp(0.0, 1.0);
        let far = (b - a).length();
        if shown < 0.02 || far < 12.0 {
            return;
        }
        let middle = Pos2::new(self.slack.0.at, self.slack.1.at);
        let bow = (middle.to_vec2() * 2.0 - (a.to_vec2() + b.to_vec2()) * 0.5).to_pos2();
        let at = |s: f32| {
            let r = 1.0 - s;
            (a.to_vec2() * (r * r) + bow.to_vec2() * (2.0 * r * s) + b.to_vec2() * (s * s)).to_pos2() + shift
        };
        let n = ((far / 9.0) as usize).clamp(16, 110);
        let line: Vec<Pos2> = (0..=n).map(|i| at(i as f32 / n as f32)).collect();
        // Thinner the farther it is stretched, thicker at both ends, and
        // slightly uneven, like spun cotton that slowly runs along.
        let thin = (1.0 - far / 3200.0).clamp(0.55, 1.0);
        let width = |s: f32| {
            let ends = (2.0 * s - 1.0).abs().powi(3);
            let spun = (s * far / 26.0 - now as f32 * 2.2).sin() * 0.24 + (s * far / 61.0 + now as f32).sin() * 0.2;
            (1.25 + spun) * thin + 1.9 * ends
        };
        // It shows most near its ends, and leaves the middle of the screen be.
        let solid = |s: f32| {
            let ends = (2.0 * s - 1.0).powi(2);
            shown * (0.50 + 0.42 * ends) * (s / 0.03).min(1.0)
        };
        ribbon(
            mesh,
            &line,
            |s| width(s) + 1.7,
            |s| MIST.gamma_multiply(solid(s) * 0.44),
        );
        ribbon(mesh, &line, width, |s| Color32::WHITE.gamma_multiply(solid(s)));
        for bead in &self.beads {
            let k = ((now - bead.born) / BEAD).clamp(0.0, 1.0) as f32;
            let k = k * k * (3.0 - 2.0 * k);
            let s = if bead.up { 1.0 - k } else { k };
            let fade = (k * 8.0).min(1.0) * ((1.0 - k) * 8.0).min(1.0) * (shown * 1.6).min(1.0);
            disc(mesh, at(s), 8.5, ACCENT_LIGHT, 0.34 * fade, 0.0);
            disc(mesh, at(s), 3.7, Color32::WHITE, fade, 0.6);
            disc(mesh, at(s), 1.9, ACCENT_LIGHT, 0.9 * fade, 0.5);
        }
    }

    /// Round and over the target: the gestures.
    pub fn over(&self, p: &egui::Painter, pose: &Pose, now: f64, shift: Vec2) {
        let tip = pose.tip + shift;
        for (act, began) in &self.playing {
            let t = now - began;
            let k = (t / act.times().0).clamp(0.0, 1.0) as f32;
            let t = t as f32;
            match act {
                Act::Point => brackets(p, tip, t),
                Act::Click => {
                    brackets(p, tip, t);
                    ring(p, tip, t - 0.06);
                }
                Act::Double => {
                    brackets(p, tip, t);
                    ring(p, tip, t - 0.05);
                    ring(p, tip, t - 0.19);
                }
                Act::Right => {
                    brackets(p, tip, t);
                    ring(p, tip, t - 0.06);
                    menu(p, tip, k);
                }
                Act::Type(text) => falling(p, tip, pose, text, t),
                Act::Keys(keys) => keycaps(p, tip, keys, t, k),
                Act::Scroll(way, sideways) => chevrons(p, tip, *way, *sideways, k),
                Act::Drag(by) => dragged(p, tip, *by, k),
                Act::Open(name) => window(p, tip, name, t, k),
                Act::Close => closing(p, tip, t),
                Act::Workspace(name) => workspace(p, tip, name, t, k),
                Act::Copy => cards(p, tip, t, k),
            }
        }
    }
}

/// From the tip to the back of the cursor's cloud, as it leans now.
fn tail_of(pose: &Pose) -> Vec2 {
    let (s, c) = (pose.lean * pointer::LEAN).sin_cos();
    let v = Vec2::new(19.0, 30.0) * pose.scale;
    Vec2::new(v.x * c - v.y * s, v.x * s + v.y * c)
}

/// 0 to 1 with a small overshoot: things that pop up.
fn pop(k: f32) -> f32 {
    let k = k.clamp(0.0, 1.0) - 1.0;
    1.0 + 2.4 * k * k * k + 1.4 * k * k
}

/// Shown from the start, gone at the end of `k`.
fn fade(k: f32, from: f32) -> f32 {
    ((1.0 - k) / (1.0 - from)).clamp(0.0, 1.0)
}

fn vertex(pos: Pos2, color: Color32) -> Vertex {
    Vertex {
        pos,
        uv: WHITE_UV,
        color,
    }
}

/// A soft ball: solid up to `core` of its radius, nothing at its edge.
fn disc(mesh: &mut Mesh, c: Pos2, r: f32, color: Color32, alpha: f32, core: f32) {
    if alpha < 0.01 || r < 0.2 {
        return;
    }
    const N: u32 = 16;
    let first = mesh.vertices.len() as u32;
    let color = color.gamma_multiply(alpha.min(1.0));
    mesh.vertices.push(vertex(c, color));
    for i in 0..N {
        let d = Vec2::angled(i as f32 / N as f32 * std::f32::consts::TAU);
        mesh.vertices.push(vertex(c + d * r * core.max(0.02), color));
        mesh.vertices.push(vertex(c + d * r, Color32::TRANSPARENT));
    }
    for i in 0..N {
        let (a, b) = (first + 1 + 2 * i, first + 1 + 2 * ((i + 1) % N));
        mesh.add_triangle(first, a, b);
        mesh.add_triangle(a, a + 1, b);
        mesh.add_triangle(b, a + 1, b + 1);
    }
}

/// A line with a width and a colour of its own at every place, soft at both sides.
fn ribbon(mesh: &mut Mesh, line: &[Pos2], width: impl Fn(f32) -> f32, color: impl Fn(f32) -> Color32) {
    let n = line.len();
    let first = mesh.vertices.len() as u32;
    for i in 0..n {
        let s = i as f32 / (n - 1) as f32;
        let way = (line[(i + 1).min(n - 1)] - line[i.saturating_sub(1)]).normalized();
        let side = Vec2::new(-way.y, way.x);
        let (half, c) = (width(s) * 0.5, color(s));
        for (off, c) in [
            (-half - 0.7, Color32::TRANSPARENT),
            (-(half - 0.3).max(0.05), c),
            ((half - 0.3).max(0.05), c),
            (half + 0.7, Color32::TRANSPARENT),
        ] {
            mesh.vertices.push(vertex(line[i] + side * off, c));
        }
    }
    for i in 0..(n as u32 - 1) {
        for j in 0..3 {
            let a = first + i * 4 + j;
            mesh.add_triangle(a, a + 1, a + 4);
            mesh.add_triangle(a + 1, a + 5, a + 4);
        }
    }
}

/// A line that shows on any background: white, with blue behind it.
fn twice(p: &egui::Painter, points: Vec<Pos2>, width: f32, alpha: f32) {
    let (blue, white) = (
        ACCENT.gamma_multiply(alpha * 0.85),
        Color32::WHITE.gamma_multiply(alpha),
    );
    p.add(egui::Shape::line(points.clone(), Stroke::new(width + 2.0, blue)));
    p.add(egui::Shape::line(points, Stroke::new(width, white)));
}

/// Four corners close in on the target: "this one".
fn brackets(p: &egui::Painter, tip: Pos2, t: f32) {
    let k = (t / 0.17).clamp(0.0, 1.0);
    let k = 1.0 - (1.0 - k).powi(3);
    let alpha = (t / 0.05).min(1.0) * (1.0 - (t - 0.20) / 0.16).clamp(0.0, 1.0);
    if alpha <= 0.0 {
        return;
    }
    let r = 27.0 - 14.0 * k;
    let turn = (1.0 - k) * 0.5;
    for i in 0..4 {
        let a = turn + std::f32::consts::FRAC_PI_2 * i as f32;
        let (x, y) = (Vec2::angled(a), Vec2::angled(a + std::f32::consts::FRAC_PI_2));
        let corner = tip + (x + y) * r;
        twice(p, vec![corner - x * 6.5, corner, corner - y * 6.5], 1.8, alpha);
    }
}

/// The ripple of a press.
fn ring(p: &egui::Painter, tip: Pos2, t: f32) {
    let k = t / 0.46;
    if !(0.0..1.0).contains(&k) {
        return;
    }
    let out = 1.0 - (1.0 - k).powi(3);
    let a = (1.0 - k).powf(1.4);
    let r = 4.0 + 25.0 * out;
    p.circle_filled(tip, r, ACCENT_LIGHT.gamma_multiply(a * 0.20));
    p.circle_stroke(tip, r + 1.2, Stroke::new(1.4 + 2.2 * a, ACCENT.gamma_multiply(a * 0.8)));
    p.circle_stroke(
        tip,
        r - 0.6,
        Stroke::new(1.0 + 1.6 * a, Color32::WHITE.gamma_multiply(a)),
    );
}

/// A white card with a thin edge and a light shadow.
fn card(p: &egui::Painter, rect: egui::Rect, round: f32, alpha: f32) {
    let round = CornerRadius::same(round.clamp(0.0, 40.0) as u8);
    p.rect_filled(
        rect.translate(Vec2::new(0.0, 2.0)).expand(1.0),
        round,
        Color32::from_black_alpha((30.0 * alpha) as u8),
    );
    p.rect_filled(rect, round, Color32::WHITE.gamma_multiply(alpha));
    p.rect_stroke(
        rect,
        round,
        Stroke::new(1.1_f32, EDGE.gamma_multiply(alpha)),
        egui::StrokeKind::Inside,
    );
}

fn word(p: &egui::Painter, at: Pos2, text: &str, size: f32, color: Color32, alpha: f32) {
    if size > 2.0 {
        // Whole sizes only: every new size is a new set of letters to keep.
        let size = (size * 2.0).round() / 2.0;
        p.text(
            at,
            Align2::CENTER_CENTER,
            text,
            FontId::proportional(size),
            color.gamma_multiply(alpha),
        );
    }
}

/// The side of the tip with room on the screen: above it, or below near the top.
fn above(p: &egui::Painter, tip: Pos2, by: f32) -> Pos2 {
    let room = p.clip_rect();
    let y = if tip.y - by - 46.0 < room.top() {
        tip.y + by + 34.0
    } else {
        tip.y - by
    };
    let x = if room.width() > 240.0 {
        tip.x.clamp(room.left() + 90.0, room.right() - 90.0)
    } else {
        tip.x
    };
    Pos2::new(x, y)
}

/// A right click's little menu.
fn menu(p: &egui::Painter, tip: Pos2, k: f32) {
    let (size, a) = (pop((k - 0.18) * 4.0), fade(k, 0.65));
    if k < 0.18 {
        return;
    }
    let rect = egui::Rect::from_min_size(tip + Vec2::new(-52.0, 6.0), Vec2::new(44.0, 36.0) * size);
    card(p, rect, 6.0, a);
    for i in 0..3 {
        let y = rect.top() + rect.height() * (0.24 + 0.26 * i as f32);
        let color = if i == 0 { ACCENT_LIGHT } else { CARD_EDGE };
        p.line_segment(
            [
                Pos2::new(rect.left() + 8.0, y),
                Pos2::new(rect.right() - 8.0 - 6.0 * i as f32, y),
            ],
            Stroke::new(3.0 * size, color.gamma_multiply(a)),
        );
    }
}

/// The letters line up as a word over the cursor, then drop into the text one
/// after the other.
fn falling(p: &egui::Painter, tip: Pos2, pose: &Pose, text: &str, t: f32) {
    let from = tip + tail_of(pose);
    let caret = tip + Vec2::new(-3.0, 0.0);
    let n = letters(text).count() as f32;
    let row = above(p, tip, 38.0);
    let wide = 19.0;
    // The whole word stays on the screen.
    let room = p.clip_rect();
    let half = n * wide * 0.5;
    let middle = if room.width() > 2.0 * half + 20.0 {
        row.x.clamp(room.left() + half + 8.0, room.right() - half - 8.0)
    } else {
        row.x
    };
    // The caret where they go, under the letters.
    let blink = ((t * 7.0).sin() * 0.3 + 0.7) * (t * 8.0).min(1.0);
    twice(
        p,
        vec![caret + Vec2::new(0.0, -9.0), caret + Vec2::new(0.0, 9.0)],
        1.8,
        blink * 0.9,
    );
    for (i, letter) in letters(text).enumerate() {
        let i = i as f32;
        let up = (t - i * 0.016) / 0.20;
        let down = ((t - HANG as f32 - i * LETTER as f32) / 0.25).clamp(0.0, 1.0);
        if up <= 0.0 || down >= 1.0 {
            continue;
        }
        let place = Pos2::new(middle + (i - (n - 1.0) * 0.5) * wide, row.y);
        let at = from + (place - from) * pop(up);
        // It jumps up a little, then falls faster and faster.
        let fall = down * down * down;
        let at = at + (caret - at) * fall - Vec2::new(0.0, 15.0 * (4.0 * down * (1.0 - down)));
        let size = (0.4 + 0.6 * pop(up)) * (1.0 - 0.55 * fall);
        let alpha = (up * 4.0).min(1.0) * fade(down, 0.80);
        card(
            p,
            egui::Rect::from_center_size(at, Vec2::new(17.0, 19.0) * size),
            5.0,
            alpha,
        );
        word(p, at, &letter.to_string(), 12.5 * size, DEEP, alpha);
    }
}

/// Keys go down after they have popped up.
const KEY_DOWN: f64 = 0.24;

fn keycaps(p: &egui::Painter, tip: Pos2, keys: &[String], t: f32, k: f32) {
    let widths: Vec<f32> = keys
        .iter()
        .map(|key| {
            let w = p.layout_no_wrap(key.clone(), FontId::proportional(12.5), DEEP).size().x;
            (w + 16.0).max(27.0)
        })
        .collect();
    let gap = 5.0;
    let all = widths.iter().sum::<f32>() + gap * keys.len().saturating_sub(1) as f32;
    let at = above(p, tip, 34.0);
    let mut x = at.x - all * 0.5;
    let since = t - KEY_DOWN as f32;
    let down = if (0.0..0.2).contains(&since) {
        (since / 0.2 * std::f32::consts::PI).sin()
    } else {
        0.0
    };
    let a = fade(k, 0.72);
    for (i, (key, w)) in keys.iter().zip(&widths).enumerate() {
        let size = pop((t - i as f32 * 0.045) / 0.16);
        if t > i as f32 * 0.045 {
            let mid = Pos2::new(x + w * 0.5, at.y);
            let base = egui::Rect::from_center_size(mid + Vec2::new(0.0, 3.0), Vec2::new(*w, 26.0) * size);
            p.rect_filled(base, CornerRadius::same(7), EDGE.gamma_multiply(a));
            let top = egui::Rect::from_center_size(mid + Vec2::new(0.0, 3.0 * down), Vec2::new(*w, 25.0) * size);
            card(p, top, 7.0, a);
            p.rect_filled(
                top.shrink(1.0),
                CornerRadius::same(6),
                ACCENT_LIGHT.gamma_multiply(a * 0.45 * down),
            );
            word(p, top.center(), key, 12.5 * size, DEEP, a);
        }
        x += w + gap;
    }
}

/// Three arrows run the way the page goes.
fn chevrons(p: &egui::Painter, tip: Pos2, way: f32, sideways: bool, k: f32) {
    let turn = |v: Vec2| if sideways { Vec2::new(v.y, v.x) } else { v };
    let from = tip + turn(Vec2::new(-20.0, 0.0));
    for i in 0..3 {
        let own = (k * 1.5 - i as f32 * 0.16).clamp(0.0, 1.0);
        let a = (own * 5.0).min(1.0) * fade(own, 0.55);
        let y = way * (-20.0 + 44.0 * own + 11.0 * i as f32 - 11.0);
        let points = [(-6.5, -5.0 * way), (0.0, 0.0), (6.5, -5.0 * way)];
        twice(
            p,
            points
                .iter()
                .map(|(px, py)| from + turn(Vec2::new(*px, y + py)))
                .collect(),
            2.4,
            a,
        );
    }
}

/// It holds something and takes it along: a line of dots that way.
fn dragged(p: &egui::Painter, tip: Pos2, by: Vec2, k: f32) {
    let way = by.normalized() * by.length().clamp(30.0, 150.0);
    let a = (k * 8.0).min(1.0) * fade(k, 0.7);
    p.circle_stroke(tip, 9.0, Stroke::new(4.0_f32, ACCENT.gamma_multiply(a * 0.8)));
    p.circle_stroke(tip, 9.0, Stroke::new(2.0_f32, Color32::WHITE.gamma_multiply(a)));
    let reach = 1.0 - (1.0 - (k * 1.5).min(1.0)).powi(3);
    let n = (way.length() / 12.0) as usize;
    for i in 1..=n {
        let s = i as f32 / n as f32;
        if s <= reach {
            let at = tip + way * s;
            let r = if i == n { 4.2 } else { 2.2 };
            p.circle_filled(at, r + 1.1, ACCENT.gamma_multiply(a * 0.8));
            p.circle_filled(at, r, Color32::WHITE.gamma_multiply(a));
        }
    }
}

/// A small window, with its bar and three dots, for opening and closing.
fn little_window(p: &egui::Painter, rect: egui::Rect, a: f32) {
    card(p, rect, 8.0, a);
    let bar = egui::Rect::from_min_size(rect.min, Vec2::new(rect.width(), (rect.height() * 0.24).min(15.0)));
    let round = CornerRadius {
        nw: 8,
        ne: 8,
        sw: 0,
        se: 0,
    };
    p.rect_filled(bar.shrink(1.0), round, SKY.gamma_multiply(a));
    if rect.width() > 40.0 {
        for (i, c) in [DANGER, WARN, OK].into_iter().enumerate() {
            let at = bar.left_center() + Vec2::new(9.0 + 7.0 * i as f32, 0.0);
            p.circle_filled(at, 2.0, c.gamma_multiply(a * 0.9));
        }
    }
}

/// A window grows out of the tip, with the app's name.
fn window(p: &egui::Painter, tip: Pos2, name: &str, t: f32, k: f32) {
    let size = pop((t - 0.08) / 0.30);
    if t < 0.08 {
        return;
    }
    let a = fade(k, 0.70);
    let up = 6.0 * (k - 0.7).max(0.0) / 0.3;
    let full = Vec2::new(118.0, 76.0);
    let home = above(p, tip, 54.0);
    let at = tip + (home - tip) * size.min(1.0) - Vec2::new(0.0, up);
    let rect = egui::Rect::from_center_size(at, full * size);
    little_window(p, rect, a);
    let mut name = short(name.split('/').next().unwrap_or(name), 14);
    if let Some(first) = name.get(0..1) {
        name = first.to_uppercase() + &name[1..];
    }
    word(
        p,
        rect.center() + Vec2::new(0.0, 7.0 * size),
        &name,
        13.0 * size,
        DEEP,
        a,
    );
}

/// A window folds into the tip; the puffs of `begin` do the rest.
fn closing(p: &egui::Painter, tip: Pos2, t: f32) {
    let k = (t / 0.24).clamp(0.0, 1.0);
    if k >= 1.0 {
        return;
    }
    let left = 1.0 - k * k;
    let size = Vec2::new(120.0, 78.0) * left;
    // Its close button is where the cursor stands: the top right corner.
    let rect = egui::Rect::from_min_size(tip + Vec2::new(8.0 * left - size.x, -8.0 * left), size);
    little_window(p, rect, (t / 0.05).min(1.0) * (0.35 + 0.65 * left));
}

/// The screens slide by, and the one it goes to stops in the middle.
fn workspace(p: &egui::Painter, tip: Pos2, name: &str, t: f32, k: f32) {
    let a = (t / 0.10).min(1.0) * fade(k, 0.75);
    let s = (t / 0.42).clamp(0.0, 1.0);
    let slide = 1.0 - pop(s);
    let at = above(p, tip, 44.0);
    for i in -2..=1 {
        let x = i as f32 + slide * 2.0;
        let near = 1.0 - (x.abs() * 0.62).min(1.0);
        if near <= 0.0 {
            continue;
        }
        let size = Vec2::new(58.0, 38.0) * (0.78 + 0.22 * near);
        let rect = egui::Rect::from_center_size(at + Vec2::new(x * 64.0, 0.0), size);
        card(p, rect, 7.0, a * near);
        if i == 0 {
            p.rect_stroke(
                rect,
                CornerRadius::same(7),
                Stroke::new(2.2_f32, ACCENT_LIGHT.gamma_multiply(a * s)),
                egui::StrokeKind::Outside,
            );
            word(p, rect.center(), &short(name, 6), 17.0, DEEP, a * near);
        }
    }
}

/// A copy lifts off the original.
fn cards(p: &egui::Painter, tip: Pos2, t: f32, k: f32) {
    let a = (t / 0.06).min(1.0) * fade(k, 0.65);
    let at = above(p, tip, 34.0);
    let off = 9.0 * pop((t - 0.08) / 0.24).max(0.0);
    for d in [-off * 0.5, off * 0.5] {
        card(
            p,
            egui::Rect::from_center_size(at + Vec2::new(d, -d), Vec2::new(30.0, 36.0)),
            5.0,
            a,
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_action_has_its_gesture() {
        let of = |l: &str| Act::of(l).unwrap();
        assert_eq!(of("click 10 20"), Act::Click);
        assert_eq!(of("click 10 20 right"), Act::Right);
        assert_eq!(of("click 10, 20 left x2"), Act::Double);
        assert_eq!(of("press #12"), Act::Click);
        assert_eq!(of("double 3 4"), Act::Double);
        assert_eq!(of(r#"type "hello you""#), Act::Type("hello you".into()));
        assert_eq!(of(r#"type #7 "hello""#), Act::Type("hello".into()));
        assert!(matches!(of("press ctrl+l"), Act::Keys(k) if k.len() == 2));
        assert_eq!(of("drag 0 0 30 40"), Act::Drag(Vec2::new(30.0, 40.0)));
        assert_eq!(
            of(r#"open "https://www.youtube.com/watch""#),
            Act::Open("youtube.com/watch".into())
        );
        assert_eq!(of("move 5 5"), Act::Point);
        for nothing in ["wait 200", r#"say "hi""#, "done", ""] {
            assert_eq!(Act::of(nothing), None, "{nothing}");
        }
        assert_eq!(Act::of_label("Closing Blender"), Some(Act::Close));
        assert_eq!(Act::of_label("Workspace 4"), Some(Act::Workspace("4".into())));
        assert_eq!(Act::of_label("Thinking"), None);
    }

    fn there(tip: Pos2) -> Pose {
        Pose {
            tip,
            scale: 1.0,
            alpha: 1.0,
            moving: false,
            speed: Vec2::ZERO,
            lean: 0.0,
            stretch: 0.0,
            along: Vec2::ZERO,
            lift: 0.0,
        }
    }

    fn moment<'a>(at: f64, pose: Option<&'a Pose>, landed: bool, state: pointer::State) -> Now<'a> {
        Now {
            at,
            pose,
            landed,
            state,
            since: at as f32,
            cloud: Pos2::new(960.0, 31.0),
        }
    }

    #[test]
    fn gestures_wait_for_the_landing_and_play_one_after_the_other() {
        let mut s = Stage::default();
        let pose = there(Pos2::new(400.0, 400.0));
        s.cue(Act::Click, 0.0);
        s.cue(Act::Type("hi".into()), 0.0);
        s.step(moment(0.1, Some(&pose), false, pointer::State::Working));
        assert!(s.playing.is_empty() && s.busy(0.1));
        assert!(s.step(moment(0.2, Some(&pose), true, pointer::State::Working)) > 0.0);
        assert_eq!((s.playing.len(), s.waiting.len()), (1, 1));
        s.step(moment(0.3, Some(&pose), true, pointer::State::Working));
        assert_eq!(s.waiting.len(), 1, "the click is still going down");
        s.step(moment(0.6, Some(&pose), true, pointer::State::Working));
        assert_eq!(s.waiting.len(), 0);
        s.step(moment(3.0, Some(&pose), true, pointer::State::Working));
        assert!(!s.busy(3.0));
    }

    #[test]
    fn everything_ends_and_nothing_piles_up() {
        let mut s = Stage::default();
        let mut pose = there(Pos2::new(100.0, 100.0));
        for i in 0..400 {
            let t = f64::from(i) / 144.0;
            pose.tip.x += 12.0;
            pose.speed.x = 1700.0;
            s.cue(Act::Close, t);
            s.step(moment(t, Some(&pose), i % 2 == 0, pointer::State::Error));
        }
        assert!(s.puffs.len() <= 300 && s.waiting.len() <= 6, "{}", s.puffs.len());
        assert!(!s.empty());
        for i in 0..200 {
            s.step(moment(6.0 + f64::from(i) * 0.02, None, false, pointer::State::Idle));
        }
        assert!(s.empty() && s.beads.is_empty());
    }

    #[test]
    fn every_gesture_can_be_drawn_at_any_moment_and_at_any_edge() {
        let ctx = egui::Context::default();
        let _ = ctx.run(Default::default(), |ctx| {
            let p = ctx.debug_painter();
            let acts = [
                Act::Point,
                Act::Click,
                Act::Double,
                Act::Right,
                Act::Type("héllo wörld, this is long enough".into()),
                Act::Keys(vec!["Ctrl".into(), "Shift".into(), "T".into()]),
                Act::Scroll(1.0, false),
                Act::Scroll(-1.0, true),
                Act::Drag(Vec2::new(0.0, 0.0)),
                Act::Drag(Vec2::new(-900.0, 20.0)),
                Act::Open("écran/x".into()),
                Act::Open(String::new()),
                Act::Close,
                Act::Workspace("4".into()),
                Act::Copy,
            ];
            for tip in [Pos2::new(0.0, 0.0), Pos2::new(1919.0, 1079.0), Pos2::new(700.0, 400.0)] {
                for act in &acts {
                    for i in 0..60 {
                        let now = 5.0 + f64::from(i) * 0.03;
                        let mut s = Stage::default();
                        s.playing.push((act.clone(), 5.0));
                        s.over(&p, &there(tip), now, Vec2::ZERO);
                        let (size, nod) = s.touch(now);
                        assert!(
                            (0.6..1.3).contains(&size) && nod.length() < 20.0,
                            "{act:?} {size} {nod:?}"
                        );
                    }
                }
            }
        });
    }
}
