//! The window while it moves, for Apollo's video: sixty pictures a second, from
//! the app's own drawing. Nothing is shown and nothing is pressed.
//! `FREEFALL_FILM=<folder> ONLY=home SCALE=2 cargo test film -- --ignored`

use super::*;
use std::sync::atomic::Ordering;

type Frame = (Vec<egui::ClippedPrimitive>, usize);
type Atlas = ([usize; 2], Vec<Color32>);

/// The app's clocks are real ones, so the window is played at its own speed
/// and drawn afterwards, by several threads.
fn film(name: &str, secs: f64, prepare: impl FnOnce(&mut App), mut act: impl FnMut(&mut App, f64) -> Option<Pos2>) {
    let Some(dir) = std::env::var_os("FREEFALL_FILM") else {
        return;
    };
    let only = std::env::var("ONLY").unwrap_or_default();
    if !only.is_empty() && !only.split(',').any(|n| n == name) {
        return;
    }
    let scale = std::env::var("SCALE").ok().and_then(|s| s.parse().ok()).unwrap_or(1.0);
    let mut c = Canvas::new(FULL);
    c.scale = scale;
    let mut app = app(&c.ctx);
    prepare(&mut app);
    c.play(0.6, |ctx| app.panel(ctx));
    let (mut frames, mut fonts): (Vec<Frame>, Vec<Atlas>) = (Vec::new(), vec![c.fonts.clone()]);
    let (began, zero) = (Instant::now(), c.time);
    for n in 0..(secs * 60.0) as usize {
        let t = n as f64 / 60.0;
        while began.elapsed().as_secs_f64() < t {
            std::thread::yield_now();
        }
        let mouse = act(&mut app, t);
        c.time = zero + t;
        let input = egui::RawInput {
            screen_rect: Some(egui::Rect::from_min_size(
                Pos2::ZERO,
                Vec2::new(FULL[0] as f32, FULL[1] as f32),
            )),
            time: Some(c.time),
            events: mouse.map(egui::Event::PointerMoved).into_iter().collect(),
            focused: true,
            ..Default::default()
        };
        c.ctx.set_pixels_per_point(scale);
        let out = c.ctx.clone().run(input, |ctx| app.panel(ctx));
        for (_, delta) in &out.textures_delta.set {
            c.take(delta);
        }
        if !out.textures_delta.set.is_empty() {
            fonts.push(c.fonts.clone());
        }
        frames.push((c.ctx.tessellate(out.shapes, out.pixels_per_point), fonts.len() - 1));
    }
    let late = began.elapsed().as_secs_f64() - secs;
    let to = std::path::Path::new(&dir).join(name);
    std::fs::create_dir_all(&to).unwrap();
    let next = std::sync::atomic::AtomicUsize::new(0);
    std::thread::scope(|s| {
        for _ in 0..8 {
            s.spawn(|| {
                use std::io::Write;
                let mut brush = Canvas::new(FULL);
                brush.scale = scale;
                loop {
                    let n = next.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    let Some((shapes, font)) = frames.get(n) else { break };
                    brush.fonts = fonts[*font].clone();
                    let bytes: Vec<u8> = brush
                        .pixels(shapes)
                        .into_iter()
                        .flatten()
                        .map(|v| v.round().clamp(0.0, 255.0) as u8)
                        .collect();
                    let mut f = std::fs::File::create(to.join(format!("f{n:04}.ppm"))).unwrap();
                    let size = FULL.map(|s| (s as f32 * scale) as usize);
                    writeln!(f, "P6 {} {} 255", size[0], size[1]).unwrap();
                    f.write_all(&bytes).unwrap();
                }
            });
        }
    });
    println!("{name}: {} pictures, {late:.2} s late", frames.len());
}

/// Once, at its moment.
fn at(done: &mut u32, n: u32, t: f64, when: f64) -> bool {
    let now = *done == n && t >= when;
    if now {
        *done += 1;
    }
    now
}

fn step(a: &mut App, doing: &str, text: &str) {
    let task = a.current.as_mut().unwrap();
    if let Some(last) = task.steps.last_mut() {
        last.took = Some(last.began.elapsed().as_secs_f32());
    }
    a.status = format!("Working: {doing}");
    a.current.as_mut().unwrap().steps.push(Step {
        text: text.into(),
        doing: doing.into(),
        began: Instant::now(),
        took: None,
        failed: false,
    });
}

#[test]
#[ignore = "only for the video"]
fn film_the_window() {
    let mut d = 0;
    film(
        "home",
        7.0,
        |_| {},
        |a, t| {
            if at(&mut d, 0, t, 0.7) {
                a.listening = true;
            }
            if at(&mut d, 1, t, 1.3) {
                a.speaking = true;
            }
            if a.speaking {
                let v = (0.35 + 0.30 * (t * 19.0).sin() + 0.22 * (t * 31.0).sin()).clamp(0.05, 1.0) as f32;
                a.level.store(v.to_bits(), Ordering::Relaxed);
            }
            if at(&mut d, 2, t, 2.6) {
                a.speaking = false;
                a.begin("Write a shopping list in Notepad".into());
                a.status = "Thinking".into();
            }
            if at(&mut d, 3, t, 3.1) {
                step(a, "Opening Notepad", "Opened Notepad");
            }
            if at(&mut d, 4, t, 3.5) {
                step(a, "Typing the list", "Typed the list");
            }
            if at(&mut d, 5, t, 4.3) {
                a.note(LineKind::Said, "Written. Say undo to take it back.".into());
                a.finish(Ok("done".into()));
            }
            None
        },
    );
    let mut d = 0;
    film(
        "pages",
        6.0,
        |a| a.page = Page::Settings,
        |a, t| {
            for (n, (when, page)) in [
                (1.0, Page::Voice),
                (2.0, Page::Models),
                (3.0, Page::Safety),
                (4.0, Page::Memory),
                (5.0, Page::Settings),
            ]
            .into_iter()
            .enumerate()
            {
                if at(&mut d, n as u32, t, when) {
                    a.page = page;
                }
            }
            None
        },
    );
    let mut d = 0;
    film(
        "detail",
        6.0,
        |a| a.wizard = Some(wizard::Wizard { step: 2 }),
        |a, t| {
            for (n, (when, edge)) in [(2.0, 1024), (4.0, 768)].into_iter().enumerate() {
                if at(&mut d, n as u32, t, when) {
                    a.settings.local_image_edge = edge;
                }
            }
            None
        },
    );
    let mut d = 0;
    film(
        "modes",
        5.0,
        |a| a.page = Page::Safety,
        |a, t| {
            for (n, (when, mode)) in [(1.0, "guide"), (2.0, "dry-run"), (3.0, "drive")]
                .into_iter()
                .enumerate()
            {
                if at(&mut d, n as u32, t, when) {
                    a.settings.mode = mode.into();
                }
            }
            None
        },
    );
    let mut d = 0;
    let part = |all: &[(&'static str, f32)]| -> Vec<(&'static str, setup::Stage)> {
        all.iter()
            .map(|(n, k)| {
                (
                    *n,
                    if *k >= 1.0 {
                        setup::Stage::Done
                    } else if *k <= 0.0 {
                        setup::Stage::Waiting
                    } else {
                        let size = if *n == "qwen3.5:9b" {
                            "6.6 GB"
                        } else if *n == "ollama" {
                            "1.4 GB"
                        } else {
                            "660 MB"
                        };
                        setup::Stage::Now(format!("Downloading {}% of {size}", (k * 100.0) as u32), Some(*k))
                    },
                )
            })
            .collect()
    };
    film(
        "setup",
        6.0,
        |a| {
            a.wizard = Some(wizard::Wizard { step: 1 });
            a.setup = setup::Setup::for_pictures(Vec::new(), &[]);
        },
        |a, t| {
            if at(&mut d, 0, t, 1.8) {
                a.wizard = Some(wizard::Wizard { step: 4 });
            }
            if t >= 1.8 {
                let k = |from: f64, long: f64| ((t - from) / long).clamp(0.0, 1.0) as f32;
                a.setup = setup::Setup::for_pictures(
                    part(&[
                        ("parakeet:v3", k(1.9, 0.9)),
                        ("ollama", k(2.8, 0.8)),
                        ("qwen3.5:9b", k(3.6, 1.4)),
                    ]),
                    &[],
                );
            }
            None
        },
    );
}
