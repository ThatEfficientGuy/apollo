//! The companion: an arrow pointer whose bottom edge is a cloud (the design
//! the user chose), and its states. Each state has one motion of its own and
//! a label pill to its right; colour only where it means something (blue
//! working, amber waiting or paused, red error, green done).
//!
//! The outline is the design's SVG path, in its own units with the tip at
//! (7, 3): `M7 3 L38 34 A6.5 6.5 0 0 1 31 45 A7.5 7.5 0 0 1 17 48.5
//! A6.5 6.5 0 0 1 7 42 Z`.

use super::*;
use egui::epaint::{Mesh, PathShape, Vertex};

/// How big the pointer is drawn: design units to points.
pub(super) const SCALE: f32 = 0.92;
/// The tip, in design units: everything is placed relative to it.
const TIP: Vec2 = Vec2::new(7.0, 3.0);
/// The middle of the cloud, where rings and badges are centred.
const CLOUD: Vec2 = Vec2::new(22.0, 40.0);

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) enum State {
    Idle,
    Listening,
    /// Speech is being heard right now; the level is 0..1.
    Hearing(f32),
    Thinking,
    Working,
    /// Waiting for the user's OK; the part of the countdown left, 0..1.
    Needs(f32),
    Paused,
    Error,
    Done,
    /// Speech was judged as not meant for Freefall.
    Ignored,
    /// Told to go to sleep: it hears only its wake words.
    Asleep,
}

impl State {
    fn colors(self) -> (Color32, Color32) {
        match self {
            State::Working => (ACCENT, Color32::from_rgb(4, 44, 83)),
            State::Paused => (WARN, Color32::from_rgb(99, 56, 6)),
            State::Error => (DANGER, Color32::from_rgb(121, 31, 31)),
            State::Done => (OK, Color32::from_rgb(23, 80, 40)),
            State::Asleep => (Color32::from_rgb(158, 178, 200), Color32::from_rgb(74, 94, 118)),
            _ => (ACCENT_LIGHT, Color32::from_rgb(12, 68, 124)),
        }
    }

    /// The label pill's dot and text colours.
    pub(super) fn tone(self) -> (Color32, Color32, Color32) {
        match self {
            State::Needs(_) | State::Paused => (WARN, Color32::from_rgb(99, 56, 6), Color32::from_rgb(250, 199, 117)),
            State::Error => (DANGER, Color32::from_rgb(121, 31, 31), Color32::from_rgb(247, 193, 193)),
            State::Done => (OK, Color32::from_rgb(23, 80, 40), Color32::from_rgb(192, 221, 151)),
            State::Ignored | State::Asleep => (
                Color32::from_rgb(179, 179, 179),
                Color32::from_rgb(94, 94, 94),
                Color32::from_rgb(209, 209, 209),
            ),
            _ => (
                ACCENT_LIGHT,
                Color32::from_rgb(12, 68, 124),
                Color32::from_rgb(181, 212, 244),
            ),
        }
    }
}

/// Points along an SVG arc from `a` to `b` with radius `r` (sweep flag 1,
/// small arc), without `a`.
fn arc(a: Vec2, b: Vec2, r: f32, out: &mut Vec<Vec2>) {
    let mid = (a + b) * 0.5;
    let half = (b - a).length() * 0.5;
    let r = r.max(half);
    let h = (r * r - half * half).max(0.0).sqrt();
    let dir = (b - a).normalized();
    // Sweep 1 (clockwise on screen, y down): the centre is to the right of a→b.
    let normal = Vec2::new(-dir.y, dir.x);
    let c = mid + normal * h;
    let a0 = (a - c).angle();
    let mut a1 = (b - c).angle();
    while a1 < a0 {
        a1 += std::f32::consts::TAU;
    }
    let steps = 10;
    for i in 1..=steps {
        let t = a0 + (a1 - a0) * i as f32 / steps as f32;
        out.push(c + Vec2::angled(t) * r);
    }
}

/// The outline, in design units, clockwise from the tip.
pub(crate) fn outline() -> Vec<Vec2> {
    let mut p = vec![Vec2::new(7.0, 3.0), Vec2::new(38.0, 34.0)];
    arc(Vec2::new(38.0, 34.0), Vec2::new(31.0, 45.0), 6.5, &mut p);
    arc(Vec2::new(31.0, 45.0), Vec2::new(17.0, 48.5), 7.5, &mut p);
    arc(Vec2::new(17.0, 48.5), Vec2::new(7.0, 42.0), 6.5, &mut p);
    p
}

/// How the pointer is bent and turned while it flies.
#[derive(Clone, Copy, Debug)]
pub(super) struct Look {
    /// Radians round the tip.
    lean: f32,
    /// How much longer along `along` (and thinner across it).
    stretch: f32,
    along: Vec2,
    /// Radians round its own middle: the turn it makes when it is done.
    spin: f32,
    /// How high it is, 0 to 1. None: no shadow at all (the badge, the mark).
    lift: Option<f32>,
    /// The state before this one: the colour changes over, it does not jump.
    before: Option<State>,
}

const STILL: Look = Look {
    lean: 0.0,
    stretch: 0.0,
    along: Vec2::ZERO,
    spin: 0.0,
    lift: None,
    before: None,
};

/// How much of the flight's lean is shown.
pub(super) const LEAN: f32 = 1.0;

/// Design units to screen points, with the tip at `tip`.
fn place(tip: Pos2, scale: f32, look: Look) -> impl Fn(Vec2) -> Pos2 {
    let turn = |v: Vec2, a: f32| {
        let (s, c) = a.sin_cos();
        Vec2::new(v.x * c - v.y * s, v.x * s + v.y * c)
    };
    move |v| {
        let mut v = v;
        if look.spin != 0.0 {
            v = MIDDLE + turn(v - MIDDLE, look.spin);
        }
        let mut v = turn((v - TIP) * SCALE * scale, look.lean * LEAN);
        if look.stretch != 0.0 {
            let on = look.along * v.dot(look.along);
            v = on * (1.0 + look.stretch) + (v - on) / (1.0 + look.stretch * 0.7);
        }
        tip + v
    }
}

/// The middle of the whole pointer: it turns round this.
const MIDDLE: Vec2 = Vec2::new(19.0, 29.0);

/// A soft shadow, farther away and softer the higher the pointer is.
fn shadow(painter: &egui::Painter, pts: &[Pos2], centre: Pos2, lift: f32, alpha: f32, s: f32) {
    let off = Vec2::new(1.5 + 7.0 * lift, 2.5 + 13.0 * lift) * s;
    let blur = (4.0 + 9.0 * lift) * s;
    let dark = Color32::from_rgb(14, 34, 56).gamma_multiply(alpha * (0.34 - 0.16 * lift));
    let mut mesh = Mesh::default();
    let mut add = |pos: Pos2, color: Color32| {
        mesh.vertices.push(Vertex {
            pos: pos + off,
            uv: egui::epaint::WHITE_UV,
            color,
        });
    };
    add(centre, dark);
    for &p in pts {
        let out = (p - centre).normalized();
        add(p - out * blur * 0.45, dark);
        add(p + out * blur * 0.75, Color32::TRANSPARENT);
    }
    let n = pts.len() as u32;
    for i in 0..n {
        let (a, b) = (1 + 2 * i, 1 + 2 * ((i + 1) % n));
        mesh.add_triangle(0, a, b);
        mesh.add_triangle(a, a + 1, b);
        mesh.add_triangle(b, a + 1, b + 1);
    }
    painter.add(egui::Shape::mesh(mesh));
}

/// The pointer's body: a fan from inside the cloud (every edge point can be
/// seen from there), each vertex lit by `light` (the thinking shimmer).
fn body(painter: &egui::Painter, pts: &[Pos2], centre: Pos2, fill: Color32, light: impl Fn(Pos2) -> f32) {
    let mut mesh = Mesh::default();
    let lit = |p: Pos2| {
        let l = light(p).clamp(0.0, 1.0);
        fill.lerp_to_gamma(Color32::from_rgb(230, 243, 252), l * 0.75)
    };
    mesh.vertices.push(Vertex {
        pos: centre,
        uv: egui::epaint::WHITE_UV,
        color: lit(centre),
    });
    for &p in pts {
        mesh.vertices.push(Vertex {
            pos: p,
            uv: egui::epaint::WHITE_UV,
            color: lit(p),
        });
    }
    let n = pts.len() as u32;
    for i in 0..n {
        mesh.add_triangle(0, 1 + i, 1 + (i + 1) % n);
    }
    painter.add(egui::Shape::mesh(mesh));
}

/// Draw the pointer with its tip at `tip`. `since` is how long the state has
/// lasted (one-shot motions: the error's shake, the done check), `t` the
/// running clock (loops), `alpha` its fade in or out.
pub(super) fn paint(painter: &egui::Painter, tip: Pos2, state: State, since: f32, t: f32, alpha: f32) {
    paint_sized(painter, tip, state, since, t, alpha, 0.84, STILL);
}

/// A new state's colour takes this long to come in.
const BLEND: f32 = 0.18;

/// Freefall's mark: the pointer, still, at `size` times the companion's size.
pub(super) fn mark(painter: &egui::Painter, tip: Pos2, size: f32) {
    paint_sized(painter, tip, State::Idle, 9.0, 0.0, 1.0, size, STILL);
}

/// The pointer in a state, with its middle at `c` (the cloud on Home, which
/// draws the rings itself).
pub(super) fn face(painter: &egui::Painter, c: Pos2, state: State, since: f32, t: f32, size: f32) {
    let state = match state {
        State::Listening | State::Hearing(_) | State::Needs(_) => State::Idle,
        s => s,
    };
    paint_sized(
        painter,
        c - Vec2::new(14.0, 23.0) * size,
        state,
        since,
        t,
        1.0,
        size,
        STILL,
    );
}

#[allow(clippy::too_many_arguments)]
fn paint_sized(
    painter: &egui::Painter,
    tip: Pos2,
    state: State,
    since: f32,
    t: f32,
    alpha: f32,
    size: f32,
    look: Look,
) {
    let still = !motion(painter.ctx());
    let anim = if still { 0.0 } else { 1.0 };
    // Motions that move the whole pointer.
    let mut offset = Vec2::ZERO;
    let mut scale = size;
    let mut alpha = alpha;
    match state {
        State::Idle => offset.y = (t * std::f32::consts::TAU / 3.2).sin() * 1.6 * anim * size,
        State::Error if since < 0.5 => {
            offset.x = (since * 40.0).sin() * 4.0 * (1.0 - since / 0.5) * anim;
        }
        State::Done if since < 0.45 => {
            let k = (since / 0.45 * std::f32::consts::PI).sin();
            scale = size * (1.0 + 0.12 * k * anim);
        }
        State::Paused => alpha *= 0.9 + 0.1 * (t * std::f32::consts::TAU / 2.4).cos() * anim,
        State::Ignored => alpha *= 0.4,
        // Slow, deep breaths.
        State::Asleep => {
            let breath = (t * std::f32::consts::TAU / 5.0).sin() * anim;
            scale = size * (1.0 + 0.03 * breath);
            alpha *= 0.86;
        }
        _ => {}
    }
    let tip = tip + offset;
    let at = place(tip, scale, look);
    let pts: Vec<Pos2> = outline().into_iter().map(&at).collect();
    let centre = at(Vec2::new(19.0, 34.0));
    let cloud = at(CLOUD);
    let (mut fill, mut edge) = state.colors();
    if let Some(before) = look.before.filter(|_| since < BLEND) {
        let k = since / BLEND;
        let (f, e) = before.colors();
        fill = f.lerp_to_gamma(fill, k);
        edge = e.lerp_to_gamma(edge, k);
    }
    let fill = if size < 0.6 && fill == ACCENT_LIGHT {
        ACCENT
    } else {
        fill
    };
    let fill = fill.gamma_multiply(alpha);
    let edge = edge.gamma_multiply(alpha);
    let s = SCALE * scale;

    // Behind the pointer: listening rings and the countdown ring.
    match state {
        State::Listening | State::Hearing(_) => {
            let speed = if matches!(state, State::Hearing(_)) { 1.6 } else { 2.4 };
            for k in 0..2 {
                let phase = ((t / speed + k as f32 * 0.5) % 1.0) * anim;
                let r = (14.0 + 26.0 * phase) * s;
                let a = (1.0 - phase) * 0.7 * alpha;
                painter.circle_stroke(
                    cloud,
                    r,
                    Stroke::new(1.5_f32, Color32::from_rgb(133, 183, 235).gamma_multiply(a)),
                );
            }
        }
        State::Needs(left) => {
            let left = if still { 1.0 } else { left };
            let r = 14.0 * s;
            painter.circle_stroke(
                tip,
                r,
                Stroke::new(3.0_f32, Color32::from_rgb(250, 238, 218).gamma_multiply(alpha)),
            );
            let mut arc_pts = Vec::new();
            let steps = 40;
            for i in 0..=steps {
                let a = -std::f32::consts::FRAC_PI_2
                    + std::f32::consts::TAU * left.clamp(0.0, 1.0) * i as f32 / steps as f32;
                arc_pts.push(tip + Vec2::angled(a) * r);
            }
            painter.add(PathShape::line(
                arc_pts,
                Stroke::new(3.0_f32, WARN.gamma_multiply(alpha)),
            ));
        }
        _ => {}
    }

    if let Some(lift) = look.lift {
        shadow(painter, &pts, centre, lift, alpha, s);
    }
    // The body, with a white rim so it shows on any background.
    painter.add(PathShape::closed_line(
        pts.clone(),
        Stroke::new(3.2_f32 * s, Color32::WHITE.gamma_multiply(alpha)),
    ));
    let band = (t / 1.6 % 1.0) * 1.6 - 0.3; // the shimmer's place, left to right
    let left = at(Vec2::new(4.0, 0.0)).x;
    let width = 40.0 * s;
    let thinking = matches!(state, State::Thinking) && !still;
    body(painter, &pts, centre, fill, |p| {
        if !thinking {
            return 0.0;
        }
        // A slanted band of light moving across the pointer.
        let x = (p.x - left + (p.y - tip.y) * 0.45) / width;
        1.0 - ((x - band).abs() * 5.0).min(1.0)
    });
    painter.add(PathShape::closed_line(pts, Stroke::new(1.1_f32 * s, edge)));
    // A soft highlight on the long edge.
    if !matches!(state, State::Error | State::Done | State::Paused | State::Asleep) {
        painter.line_segment(
            [at(Vec2::new(12.0, 15.0)), at(Vec2::new(12.0, 33.0))],
            Stroke::new(2.0_f32 * s, Color32::from_rgb(181, 212, 244).gamma_multiply(alpha)),
        );
    }

    // Badges in the middle puff.
    let white = Color32::WHITE.gamma_multiply(alpha);
    match state {
        State::Paused => {
            for dx in [-2.4, 2.4] {
                let c = cloud + Vec2::new(dx * s, 1.5 * s);
                painter.rect_filled(egui::Rect::from_center_size(c, Vec2::new(2.8, 8.5) * s), 1.2, white);
            }
        }
        State::Error => {
            painter.rect_filled(
                egui::Rect::from_center_size(cloud + Vec2::new(0.0, 0.5) * s, Vec2::new(2.6, 6.5) * s),
                1.3,
                white,
            );
            painter.circle_filled(cloud + Vec2::new(0.0, 6.0) * s, 1.4 * s, white);
        }
        State::Done => {
            // The check draws itself in its first 0.4 s.
            let k = if still { 1.0 } else { (since / 0.4).clamp(0.0, 1.0) };
            let a = cloud + Vec2::new(-5.0, 1.0) * s;
            let b = cloud + Vec2::new(-1.5, 4.5) * s;
            let c = cloud + Vec2::new(5.0, -3.5) * s;
            let stroke = Stroke::new(2.4_f32 * s, white);
            if k < 0.4 {
                painter.line_segment([a, a + (b - a) * (k / 0.4)], stroke);
            } else {
                painter.line_segment([a, b], stroke);
                painter.line_segment([b, b + (c - b) * ((k - 0.4) / 0.6)], stroke);
            }
            // A small pop of puffs.
            if since < 0.8 && !still {
                let f = since / 0.8;
                for (dx, dy) in [(14.0, -10.0), (12.0, 8.0), (-12.0, 9.0)] {
                    let p = cloud + Vec2::new(dx, dy) * s * (0.6 + f);
                    painter.circle_filled(
                        p,
                        1.8 * s,
                        Color32::from_rgb(151, 196, 89).gamma_multiply((1.0 - f) * alpha),
                    );
                }
            }
        }
        State::Asleep => {
            // Closed eyes, and letters that rise and fade.
            for dx in [-4.6, 4.6] {
                let eye: Vec<Pos2> = (0..=6)
                    .map(|i| {
                        let a = i as f32 / 6.0 * std::f32::consts::PI;
                        cloud + Vec2::new(dx + 2.6 * a.cos(), 1.0 + 1.6 * a.sin()) * s
                    })
                    .collect();
                let ink = Color32::from_rgb(74, 94, 118).gamma_multiply(alpha);
                painter.add(PathShape::line(eye, Stroke::new(1.6_f32 * s, ink)));
            }
            for k in 0..3 {
                let life = if still {
                    0.25 + 0.25 * k as f32
                } else {
                    (t / 3.6 + k as f32 / 3.0) % 1.0
                };
                let sway = (life * std::f32::consts::TAU).sin() * 2.0;
                let at = cloud + Vec2::new(15.0 + 10.0 * life + sway, -8.0 - 20.0 * life) * s;
                let faint = (life * std::f32::consts::PI).sin() * alpha;
                painter.text(
                    at,
                    egui::Align2::CENTER_CENTER,
                    "z",
                    FontId::proportional((9.0 + 6.0 * life) * s.max(0.9)),
                    Color32::from_rgb(74, 94, 118).gamma_multiply(faint),
                );
            }
        }
        _ => {}
    }
}

/// The cursor, out of the cloud. `shift` turns screen points into this
/// window's; `touch` is how the action it is doing moves it (effects.rs).
#[allow(clippy::too_many_arguments)]
pub(super) fn fly(
    p: &egui::Painter,
    pose: &flight::Pose,
    shift: Vec2,
    (state, before): (State, State),
    since: f32,
    t: f32,
    (size, nod): (f32, Vec2),
) {
    let mut look = Look {
        lean: pose.lean,
        stretch: pose.stretch,
        along: pose.along,
        spin: 0.0,
        lift: Some(pose.lift),
        before: Some(before),
    };
    let mut tip = pose.tip + shift + nod;
    let mut size = size;
    if motion(p.ctx()) && !pose.moving {
        use std::f32::consts::PI;
        match state {
            // A happy hop with a full turn (`hop` has moved the tip already).
            State::Done if since < HOP => {
                let (up, turn) = hop(state, since);
                look.spin = turn;
                look.lift = Some(up);
            }
            // It taps its foot, once a second.
            State::Needs(_) => {
                size *= 1.0 - 0.08 * ((since % 1.0) / 0.24 * PI).sin().max(0.0) * f32::from(since % 1.0 < 0.24)
            }
            // It drifts a little while it thinks.
            State::Thinking => tip += Vec2::new((t * 1.7).cos() * 2.6, (t * 2.3).sin() * 2.2) * (since / 0.5).min(1.0),
            _ => {}
        }
    }
    paint_sized(p, tip, state, since, t, pose.alpha, 0.84 * pose.scale * size, look);
}

/// How long the hop of a finished task takes.
const HOP: f32 = 0.62;

/// The label beside the cursor: it trails a little behind it in flight, and
/// changes sides where the screen ends: `side` is 0 on its right, 1 on its
/// left. Returns whether it has to be on the left.
#[allow(clippy::too_many_arguments)]
pub(super) fn tag(
    p: &egui::Painter,
    pose: &flight::Pose,
    shift: Vec2,
    state: State,
    text: &str,
    t: f32,
    alpha: f32,
    side: f32,
) -> bool {
    if text.is_empty() || alpha <= 0.0 {
        return false;
    }
    let tip = pose.tip + shift;
    let drag = Vec2::new(
        (-pose.speed.x * 0.010).clamp(-15.0, 15.0),
        (-pose.speed.y * 0.008).clamp(-9.0, 9.0),
    );
    let size = pill_size(p, state, text);
    let room = p.clip_rect();
    let right = 38.0 - 6.0 * (1.0 - alpha);
    let left = -14.0 - size.x;
    let mut at = tip + Vec2::new(right + (left - right) * side, 14.0) + drag;
    at.y = at.y.min(room.bottom() - size.y - 6.0);
    // Faint while it passes behind the cursor to the other side.
    pill(p, at, state, text, t, alpha * (0.15 + 0.85 * (2.0 * side - 1.0).abs()));
    tip.x + 44.0 + size.x > room.right()
}

/// How high the hop of a finished task is now, and how far it has turned.
pub(super) fn hop(state: State, since: f32) -> (f32, f32) {
    if !matches!(state, State::Done) || since >= HOP {
        return (0.0, 0.0);
    }
    let k = since / HOP;
    let up = (k * std::f32::consts::PI).sin();
    (up, std::f32::consts::TAU * k * k * (3.0 - 2.0 * k))
}
/// In points.
pub(super) const HOP_HEIGHT: f32 = 26.0;

fn pill_size(p: &egui::Painter, state: State, text: &str) -> Vec2 {
    let words = p.layout_no_wrap(text.to_string(), FontId::proportional(12.5), Color32::BLACK);
    let lead = if matches!(state, State::Hearing(_)) { 26.0 } else { 16.0 };
    Vec2::new(lead + words.size().x + 12.0, 22.0)
}

/// A fixed cloud badge with the same animated mark as the pointer gallery.
/// `gulp` (0..1) swells it as the cursor leaves or comes back; the mark is
/// not drawn while the cursor is `out`.
#[allow(clippy::too_many_arguments)]
pub(super) fn dock(p: &egui::Painter, state: State, label: &str, since: f32, t: f32, mid: f32, gulp: f32, out: bool) {
    let pace = if matches!(state, State::Asleep) { 0.9 } else { 1.9 };
    let float = if motion(p.ctx()) { (t * pace).sin() * 1.7 } else { 0.0 };
    let c = Pos2::new(mid, 31.0 + float);
    let pulse = if motion(p.ctx()) && !matches!(state, State::Idle) {
        (t * if matches!(state, State::Asleep) { 1.25 } else { 3.0 }).sin() * 0.8
    } else {
        0.0
    } + gulp * 2.6;
    let spread = 14.0 + gulp * 1.6;
    for (offset, radius, color) in [
        (1.5, 13.5, Color32::from_black_alpha(32)),
        (0.0, 13.0, Color32::from_rgb(151, 178, 202)),
        (0.0, 12.0, Color32::WHITE),
    ] {
        for j in 0..7 {
            let a = j as f32 * std::f32::consts::TAU / 7.0;
            p.circle_filled(
                // It bulges sideways and flattens, then swings back.
                c + Vec2::angled(a) * spread * Vec2::new(1.0 + 0.13 * gulp, 1.0 - 0.15 * gulp) + Vec2::new(0.0, offset),
                radius + pulse,
                color,
            );
        }
        p.circle_filled(c, 16.0, color);
    }
    if !out {
        // It grows back in place as the cloud settles.
        let gulp = gulp.max(0.0);
        let size = 0.56 * (1.0 - 0.5 * gulp);
        paint_sized(p, c - Vec2::new(7.0, 12.0), state, since, t, 1.0 - gulp, size, STILL);
    }
    let width = p
        .layout_no_wrap(label.to_string(), FontId::proportional(12.5), Color32::BLACK)
        .size()
        .x
        + if matches!(state, State::Hearing(_)) { 38.0 } else { 28.0 };
    pill(p, Pos2::new(mid - width * 0.5, 60.0), state, label, t, 1.0);
}

/// The ripple at the tip when an action lands.
pub(super) fn ripple(painter: &egui::Painter, tip: Pos2, age: f32) {
    if motion(painter.ctx()) && (0.0..0.45).contains(&age) {
        let k = age / 0.45;
        painter.circle_stroke(
            tip,
            4.0 + 12.0 * k,
            Stroke::new(1.5_f32, Color32::from_rgb(55, 138, 221).gamma_multiply(1.0 - k)),
        );
    }
}

/// The label pill to the right of the pointer: a dot, or live bars while
/// speech is heard, then the text.
pub(super) fn pill(painter: &egui::Painter, at: Pos2, state: State, text: &str, t: f32, alpha: f32) {
    if text.is_empty() {
        return;
    }
    let animate = motion(painter.ctx());
    let t = if animate { t } else { 0.0 };
    let (dot, ink, edge) = state.tone();
    let galley = painter.layout_no_wrap(text.to_string(), FontId::proportional(12.5), ink.gamma_multiply(alpha));
    let lead = if matches!(state, State::Hearing(_)) { 26.0 } else { 16.0 };
    let size = Vec2::new(lead + galley.size().x + 12.0, 22.0);
    let rect = egui::Rect::from_min_size(at, size);
    painter.rect_filled(rect, CornerRadius::same(11), Color32::WHITE.gamma_multiply(alpha));
    painter.rect_stroke(
        rect,
        CornerRadius::same(11),
        Stroke::new(1.0_f32, edge.gamma_multiply(alpha)),
        egui::StrokeKind::Inside,
    );
    let mid = rect.left_center();
    if let State::Hearing(level) = state {
        let level = if animate { level } else { 0.5 };
        for i in 0..4 {
            let wave = ((t * 9.0 + i as f32 * 1.3).sin() * 0.5 + 0.5) * 0.6 + level * 0.4;
            let h = 3.0 + 9.0 * wave;
            let x = mid.x + 8.0 + i as f32 * 4.5;
            painter.rect_filled(
                egui::Rect::from_center_size(Pos2::new(x, mid.y), Vec2::new(2.6, h)),
                1.3,
                dot.gamma_multiply(alpha),
            );
        }
    } else {
        let breathe = if matches!(state, State::Thinking) {
            0.6 + 0.4 * (t * 4.0).cos()
        } else {
            1.0
        };
        painter.circle_filled(mid + Vec2::new(10.0, 0.0), 3.2, dot.gamma_multiply(alpha * breathe));
    }
    painter.galley(
        Pos2::new(rect.left() + lead, mid.y - galley.size().y / 2.0),
        galley,
        ink,
    );
}

/// `--pointer-gallery` (a developer check): every state side by side,
/// animated, in a window of its own, without a microphone or a task.
pub(super) fn gallery(ctx: &egui::Context) {
    let builder = egui::ViewportBuilder::default()
        .with_title("Apollo pointer gallery")
        .with_inner_size([960.0, 330.0]);
    ctx.show_viewport_immediate(egui::ViewportId::from_hash_of("pointer-gallery"), builder, |ctx, _| {
        egui::CentralPanel::default().show(ctx, |ui| {
            let t = ui.input(|i| i.time) as f32;
            let since = t % 2.5; // one-shot motions replay
            let states = [
                (State::Idle, ""),
                (State::Listening, "Listening"),
                (State::Hearing(0.6), "Hearing you"),
                (State::Thinking, "Thinking"),
                (State::Working, "Opened Blender"),
                (State::Needs(1.0 - (t % 5.0) / 5.0), "Press Send in 3 s"),
                (State::Paused, "Paused"),
                (State::Error, "Can't find Search"),
                (State::Done, "Done"),
                (State::Ignored, "Not for me"),
                (State::Asleep, "Asleep"),
            ];
            let painter = ui.painter();
            let origin = ui.min_rect().left_top();
            let cols = ((ui.available_width() - 20.0) / 190.0).floor().max(1.0) as usize;
            for (i, (state, label)) in states.iter().enumerate() {
                let col = i % cols;
                let row = i / cols;
                let tip = origin + Vec2::new(40.0 + col as f32 * 190.0, 40.0 + row as f32 * 110.0);
                paint(painter, tip, *state, since, t, 1.0);
                if matches!(state, State::Working) {
                    ripple(painter, tip, since % 1.2);
                }
                pill(painter, tip + Vec2::new(40.0, 12.0), *state, label, t, 1.0);
            }
            if motion(ctx) {
                ctx.request_repaint_after(std::time::Duration::from_millis(16));
            }
        });
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reduced_motion_keeps_every_state_still() {
        fn frame(t: f32, animate: bool) -> Vec<egui::epaint::ClippedShape> {
            let ctx = egui::Context::default();
            style(&ctx); // the fonts of his messages
            if !animate {
                ctx.all_styles_mut(|s| s.animation_time = 0.0);
            }
            let output = ctx.run(Default::default(), |ctx| {
                let painter = ctx.debug_painter();
                let states = [
                    State::Idle,
                    State::Listening,
                    State::Hearing(t),
                    State::Thinking,
                    State::Working,
                    State::Needs(t),
                    State::Paused,
                    State::Error,
                    State::Done,
                    State::Ignored,
                    State::Asleep,
                ];
                dock(&painter, State::Idle, "", t, t, 212.0, 0.0, false);
                let (look, screen) = (
                    Default::default(),
                    egui::Rect::from_min_size(Pos2::ZERO, Vec2::new(900.0, 700.0)),
                );
                message::Sheet::new(ctx, &look, "How are you today?", screen).paint(
                    &painter,
                    &look,
                    0,
                    Pos2::ZERO,
                    t,
                    false,
                );
                for (i, state) in states.into_iter().enumerate() {
                    let pos = Pos2::new(40.0, 40.0 + 90.0 * i as f32);
                    paint(&painter, pos, state, t, t, 1.0);
                    pill(&painter, pos + Vec2::new(45.0, 0.0), state, "Status", t, 1.0);
                    ripple(&painter, pos, t);
                }
            });
            assert!(output.shapes.len() > 30);
            output.shapes
        }
        assert!(frame(0.1, false) == frame(0.9, false));
        assert!(frame(0.1, true) != frame(0.9, true));
    }

    #[test]
    fn the_outline_is_the_designs_and_closes_round_the_cloud() {
        let p = outline();
        assert_eq!(p[0], Vec2::new(7.0, 3.0));
        assert_eq!(p[1], Vec2::new(38.0, 34.0));
        let last = *p.last().unwrap();
        assert!((last - Vec2::new(7.0, 42.0)).length() < 0.01, "{last:?}");
        // The puffs bulge below the straight line from the right edge to the left one.
        let lowest = p.iter().map(|v| v.y).fold(0.0, f32::max);
        assert!(lowest > 48.5 && lowest < 57.0, "{lowest}");
        // Every point lies inside the drawing's 48 x 60 box.
        assert!(
            p.iter()
                .all(|v| (0.0..=48.0).contains(&v.x) && (0.0..=60.0).contains(&v.y))
        );
    }

    #[test]
    fn the_fan_centre_sees_every_edge_point() {
        // A fan from (19, 34) fills the shape only if no edge crosses back
        // over it: the angle from the centre grows monotonically round the outline.
        let c = Vec2::new(19.0, 34.0);
        let mut points = outline();
        points.push(points[0]); // the straight left edge closes it
        let angles: Vec<f32> = points.iter().map(|p| (*p - c).angle()).collect();
        let mut total = 0.0;
        for w in angles.windows(2) {
            let mut d = w[1] - w[0];
            while d > std::f32::consts::PI {
                d -= std::f32::consts::TAU;
            }
            while d < -std::f32::consts::PI {
                d += std::f32::consts::TAU;
            }
            assert!(d > -0.05, "the outline turns back as seen from the centre");
            total += d;
        }
        assert!((total - std::f32::consts::TAU).abs() < 0.01, "{total}");
    }
}
