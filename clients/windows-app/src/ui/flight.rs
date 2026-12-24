//! The Freefall cursor's flights: it drops out of the cloud at the top of the
//! screen, swoops over to where an action happens, goes from one target to
//! the next, and dives back in. Only numbers here (where, how big, how far it
//! leans at a given time), so every motion can be tested without a window.
//! All places are screen points.

use super::*;

/// How long the cursor stays where it last acted before it goes home.
const LINGER: f64 = 1.1;
/// Popping out of the cloud, and folding back in.
const POP: f64 = 0.20;
const FOLD: f64 = 0.15;
/// It crouches a little, away from where it will jump, before it goes.
const CROUCH: f64 = 0.075;
const CROUCH_BACK: f32 = 5.0;
/// The swing after it lands: how fast it swings and how fast that dies out.
const SWING: f64 = 24.0;
const DAMP: f64 = 13.0;
const SETTLE: f64 = 0.40;
/// The label fades in as it leaves the cloud.
const LABEL: f64 = 0.16;
/// The longest slice of time a spring is moved by.
const SLICE: f64 = 0.004;

/// A value that is pulled to a target and swings past it a little.
#[derive(Clone, Copy, Debug, Default)]
pub(super) struct Spring {
    pub at: f32,
    speed: f32,
}

impl Spring {
    /// `rate` is how fast it answers, `calm` how little it swings (1: not at all).
    pub fn pull(&mut self, to: f32, rate: f32, calm: f32, dt: f32) {
        self.speed += ((to - self.at) * rate * rate - 2.0 * calm * rate * self.speed) * dt;
        self.at += self.speed * dt;
    }

    pub fn kick(&mut self, speed: f32) {
        self.speed += speed;
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Leg {
    from: Pos2,
    to: Pos2,
    /// How fast it goes at each end, points per second.
    leave: Vec2,
    land: Vec2,
    /// How far the middle of the way is pushed aside.
    bend: Vec2,
    crouch: f64,
    start: f64,
    time: f64,
    /// It ends inside the cloud.
    home: bool,
}

impl Leg {
    fn new(from: Pos2, to: Pos2, speed: Vec2, now: f64, home: bool) -> Self {
        let way = to - from;
        let far = way.length();
        let ahead = if far > 0.1 { way / far } else { Vec2::ZERO };
        let resting = speed.length() < 40.0;
        // Small hops need no run-up.
        let crouch = if resting && !home && far > 60.0 { CROUCH } else { 0.0 };
        let leave = if crouch > 0.0 {
            ahead * CROUCH_BACK * (std::f64::consts::PI / CROUCH) as f32
        } else {
            speed
        };
        // Long flights are faster, never long.
        let time = (0.25 + f64::from(far) / 3600.0).clamp(0.24, 0.56);
        // It arrives with a little speed left, so it swings past and settles.
        let land = if home {
            Vec2::new(0.0, -520.0)
        } else {
            ahead * (far * 0.45).clamp(30.0, 210.0)
        };
        // An arc like a throw: over the straight line, never under it.
        let mut side = Vec2::new(ahead.y, -ahead.x);
        if side.y > 0.0 {
            side = -side;
        }
        let bend = if home { 0.0 } else { (far * 0.11).min(80.0) };
        Leg {
            from,
            to,
            leave,
            land,
            bend: side * bend,
            crouch,
            start: now + crouch,
            time,
            home,
        }
    }

    fn end(&self) -> f64 {
        self.start + self.time
    }

    fn at(&self, now: f64) -> Pos2 {
        if now < self.start {
            if self.crouch == 0.0 {
                return self.from;
            }
            let k = ((now - (self.start - self.crouch)) / self.crouch).clamp(0.0, 1.0);
            let back = self.leave.normalized() * CROUCH_BACK;
            return self.from - back * (k * std::f64::consts::PI).sin() as f32;
        }
        let after = now - self.end();
        if after >= 0.0 {
            if self.home || after >= SETTLE {
                return self.to;
            }
            // Fades to nothing exactly at the end of the swing.
            let k = (-DAMP * after).exp() * (SWING * after).sin() / SWING * (1.0 - after / SETTLE);
            return self.to + self.land * k as f32;
        }
        let s = ((now - self.start) / self.time) as f32;
        let (s2, s3) = (s * s, s * s * s);
        let t = self.time as f32;
        let way = self.to - self.from;
        self.from
            + way * (3.0 * s2 - 2.0 * s3)
            + self.leave * t * (s3 - 2.0 * s2 + s)
            + self.land * t * (s3 - s2)
            + self.bend * (16.0 * s2 * (1.0 - s) * (1.0 - s))
    }

    fn speed(&self, now: f64) -> Vec2 {
        const H: f64 = 0.001;
        (self.at(now + H) - self.at(now - H)) / (2.0 * H) as f32
    }
}

/// How to draw the cursor now.
#[derive(Clone, Debug, PartialEq)]
pub(super) struct Pose {
    pub tip: Pos2,
    pub scale: f32,
    pub alpha: f32,
    pub moving: bool,
    /// Points per second.
    pub speed: Vec2,
    /// How far it leans, in radians, and how much longer it is along `along`.
    pub lean: f32,
    pub stretch: f32,
    pub along: Vec2,
    /// How high it is above the screen, 0 to 1: its shadow.
    pub lift: f32,
}

#[derive(Default)]
pub(super) struct Flight {
    leg: Option<Leg>,
    /// When it left the cloud, and when it was last sent anywhere.
    out_at: f64,
    sent_at: f64,
    /// When it last came home (the cloud gulps).
    home_at: Option<f64>,
    clock: f64,
    lean: Spring,
    stretch: Spring,
    lift: Spring,
    along: Vec2,
}

impl Flight {
    /// Fly to `to`, from the cloud or from wherever it is now.
    pub fn go(&mut self, to: Pos2, cloud: Pos2, now: f64) {
        self.sent_at = now;
        let (from, speed) = match self.leg {
            Some(leg) if !leg.home && (leg.to - to).length() < 3.0 => return, // on its way, or there
            Some(leg) => (leg.at(now), leg.speed(now)),
            None => {
                self.out_at = now;
                self.clock = now;
                (self.lean, self.stretch, self.lift) = Default::default();
                (cloud, Vec2::new(0.0, 560.0)) // it falls out
            }
        };
        self.leg = Some(Leg::new(from, to, speed, now, false));
    }

    /// Go home once nothing has happened for a while. `stay` holds it at the
    /// target (a question about that very spot is open, a task still runs).
    /// `glance` is how far it leans while it stands still.
    pub fn tick(&mut self, cloud: Pos2, stay: bool, glance: f32, now: f64) {
        let Some(leg) = self.leg else { return };
        if leg.home {
            if now >= leg.end() {
                self.leg = None;
                self.home_at = Some(now);
                return;
            }
        } else if stay {
            self.sent_at = now;
        } else if now > leg.end().max(self.sent_at) + LINGER {
            self.leg = Some(Leg::new(leg.at(now), cloud, leg.speed(now), now, true));
        }
        self.swing(glance, now);
    }

    /// Move the springs up to `now`.
    fn swing(&mut self, glance: f32, now: f64) {
        let Some(leg) = self.leg else { return };
        // After a pause (a blocked window) only the last moment matters.
        self.clock = self.clock.max(now - 0.25);
        while self.clock < now {
            let dt = (now - self.clock).min(SLICE);
            self.clock += dt;
            let speed = leg.speed(self.clock);
            let fast = speed.length();
            if fast > 60.0 {
                self.along = speed / fast;
            }
            let dt = dt as f32;
            let lean = (speed.x / 3000.0).clamp(-0.5, 0.5) + glance;
            self.lean.pull(lean, 21.0, 0.42, dt);
            self.stretch.pull((fast / 6500.0).min(0.26), 32.0, 0.5, dt);
            let lift = if self.clock < leg.end() { 1.0 } else { 0.0 };
            self.lift.pull(lift, 18.0, 0.9, dt);
        }
    }

    /// Something touched it: it rocks.
    pub fn nudge(&mut self, amount: f32) {
        self.lean.kick(amount);
    }

    /// The cloud is empty: the cursor is out.
    pub fn out(&self) -> bool {
        self.leg.is_some()
    }

    /// It stands on its target.
    pub fn landed(&self, now: f64) -> bool {
        self.leg.is_some_and(|l| !l.home && now >= l.end())
    }

    /// How visible the label beside it is.
    pub fn label(&self, now: f64, animate: bool) -> f32 {
        match self.leg {
            Some(l) if l.home => ((l.end() - now) / l.time * 2.0 - 1.0).clamp(0.0, 1.0) as f32,
            Some(_) if !animate => 1.0,
            Some(_) => ((now - self.out_at - 0.10) / LABEL).clamp(0.0, 1.0) as f32,
            None => 0.0,
        }
    }

    /// The cloud's squash as the cursor leaves or comes back: 0 at rest, up
    /// to 1, and a little below 0 as it swings back.
    pub fn gulp(&self, now: f64) -> f32 {
        let bump = |since: f64| {
            if (0.0..0.7).contains(&since) {
                ((-6.5 * since).exp() * (since * 15.0).sin() * 1.75 * (1.0 - since / 0.7)) as f32
            } else {
                0.0
            }
        };
        let left = if self.out() { bump(now - self.out_at) } else { 0.0 };
        let back = self.home_at.map_or(0.0, |t| bump(now - t));
        if left.abs() > back.abs() { left } else { back }
    }

    /// `animate` false (Windows animations are off): it is simply there.
    pub fn pose(&self, now: f64, animate: bool) -> Option<Pose> {
        let leg = self.leg?;
        let still = Pose {
            tip: leg.to,
            scale: 1.0,
            alpha: 1.0,
            moving: false,
            speed: Vec2::ZERO,
            lean: 0.0,
            stretch: 0.0,
            along: Vec2::ZERO,
            lift: 0.0,
        };
        if !animate {
            return (!leg.home).then_some(still);
        }
        let pop = ((now - self.out_at) / POP).clamp(0.0, 1.0) as f32;
        let fold = if leg.home {
            ((leg.end() - now) / FOLD).clamp(0.0, 1.0) as f32
        } else {
            1.0
        };
        let grown = pop.min(fold);
        let smooth = grown * grown * (3.0 - 2.0 * grown);
        // It gathers itself in the crouch.
        let gather = if now < leg.start && leg.crouch > 0.0 {
            let k = (now - (leg.start - leg.crouch)) / leg.crouch;
            0.07 * (k * std::f64::consts::PI).sin() as f32
        } else {
            0.0
        };
        Some(Pose {
            tip: leg.at(now),
            scale: (0.45 + 0.55 * smooth) * (1.0 - gather) * (1.0 + 0.06 * self.lift.at.clamp(0.0, 1.2)),
            alpha: smooth,
            moving: now < leg.end(),
            speed: leg.speed(now),
            lean: self.lean.at,
            stretch: self.stretch.at.clamp(-0.12, 0.3),
            along: self.along,
            lift: self.lift.at.clamp(0.0, 1.0),
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const CLOUD: Pos2 = Pos2::new(960.0, 31.0);

    fn walk(f: &mut Flight, from: f64, to: f64, stay: bool) -> Vec<Pose> {
        let mut seen = Vec::new();
        let mut t = from;
        while t < to {
            f.tick(CLOUD, stay, 0.0, t);
            seen.extend(f.pose(t, true));
            t += 1.0 / 144.0;
        }
        seen
    }

    #[test]
    fn it_drops_out_of_the_cloud_lands_on_the_target_and_comes_home() {
        let mut f = Flight::default();
        assert!(f.pose(0.0, true).is_none() && !f.out());
        let target = Pos2::new(300.0, 900.0);
        f.go(target, CLOUD, 10.0);
        let first = f.pose(10.0, true).unwrap();
        assert_eq!((first.tip, first.alpha), (CLOUD, 0.0));
        let out = walk(&mut f, 10.0, 11.05, false);
        // Down first, even though the target is far to the left.
        let early = &out[8];
        assert!(early.tip.y - CLOUD.y > (early.tip.x - CLOUD.x).abs(), "{early:?}");
        assert!(f.landed(11.05));
        let there = f.pose(11.05, true).unwrap();
        assert!((there.tip - target).length() < 0.01 && there.alpha == 1.0 && !there.moving);
        walk(&mut f, 11.05, 13.5, false);
        assert!(!f.out() && f.pose(13.5, true).is_none());
    }

    #[test]
    fn it_never_jumps_and_keeps_its_speed_when_it_changes_its_mind() {
        let mut f = Flight::default();
        f.go(Pos2::new(1800.0, 1000.0), CLOUD, 0.0);
        let mut seen = walk(&mut f, 0.0, 0.2, false);
        let before = f.pose(0.2, true).unwrap().speed;
        f.go(Pos2::new(100.0, 700.0), CLOUD, 0.2);
        let after = f.pose(0.202, true).unwrap().speed;
        assert!(
            (after - before).length() < before.length() * 0.15,
            "{before:?} {after:?}"
        );
        seen.extend(walk(&mut f, 0.2, 4.0, false));
        for w in seen.windows(2) {
            assert!((w[1].tip - w[0].tip).length() < 60.0, "{w:?}");
        }
    }

    #[test]
    fn it_swings_past_a_little_and_ends_exactly_there() {
        for far in [40.0, 300.0, 1700.0] {
            let from = Pos2::new(100.0, 500.0);
            let leg = Leg::new(from, from + Vec2::new(far, 0.0), Vec2::ZERO, 0.0, false);
            let past = (0..400)
                .map(|i| leg.at(leg.end() + f64::from(i) * 0.001).x - leg.to.x)
                .fold(0.0, f32::max);
            assert!(past > 0.2 && past < 7.0, "{far}: {past}");
            assert_eq!(leg.at(leg.end() + SETTLE), leg.to);
            // The speed does not break where the flight turns into the swing.
            let (a, b) = (leg.speed(leg.end() - 0.002), leg.speed(leg.end() + 0.002));
            assert!((a - b).length() < 20.0 + far * 0.08, "{a:?} {b:?}"); // 4 ms of braking
        }
    }

    #[test]
    fn it_leans_into_the_flight_and_stands_straight_after() {
        let mut f = Flight::default();
        f.go(Pos2::new(1800.0, 600.0), CLOUD, 0.0);
        let seen = walk(&mut f, 0.0, 1.4, true);
        let most = seen.iter().map(|p| p.lean).fold(0.0, f32::max);
        assert!(most > 0.15 && most < 0.8, "{most}");
        assert!(seen.iter().any(|p| p.stretch > 0.08));
        let last = seen.last().unwrap();
        assert!(
            last.lean.abs() < 0.02 && last.stretch.abs() < 0.02 && last.lift < 0.05,
            "{last:?}"
        );
    }

    #[test]
    fn a_blocked_window_does_not_make_the_springs_explode() {
        let mut f = Flight::default();
        f.go(Pos2::new(1800.0, 600.0), CLOUD, 0.0);
        for t in [0.01, 0.3, 9.0, 9.001, 60.0] {
            f.tick(CLOUD, true, 0.0, t);
            let p = f.pose(t, true).unwrap();
            assert!(p.lean.abs() < 1.0 && p.stretch.abs() <= 0.3, "{t}: {p:?}");
        }
    }

    #[test]
    fn a_question_holds_it_there_and_the_same_target_does_not_restart_it() {
        let mut f = Flight::default();
        let target = Pos2::new(500.0, 500.0);
        f.go(target, CLOUD, 0.0);
        walk(&mut f, 0.0, 20.0, true);
        assert!(f.landed(20.0));
        f.go(target, CLOUD, 20.0);
        assert!(f.landed(20.0));
    }

    #[test]
    fn with_animations_off_it_is_there_at_once() {
        let mut f = Flight::default();
        let target = Pos2::new(500.0, 500.0);
        f.go(target, CLOUD, 0.0);
        let p = f.pose(0.0, false).unwrap();
        assert_eq!(
            (p.tip, p.scale, p.alpha, p.lean, p.stretch),
            (target, 1.0, 1.0, 0.0, 0.0)
        );
    }
}
