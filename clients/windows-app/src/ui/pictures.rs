//! Every screen, drawn without a window: egui's own triangles, filled in here.
//! It shows that each page draws at any size and moment, and, with
//! `FREEFALL_PICTURES=<folder>`, leaves a picture (.ppm) of each to look at.

use super::*;
use crate::memory::{Entry, Memory};
use egui::epaint::{ImageDelta, Primitive, TextureId};

struct Canvas {
    ctx: egui::Context,
    size: [usize; 2],
    scale: f32,
    fonts: ([usize; 2], Vec<Color32>),
    time: f64,
    /// The pointer, and whether it was pressed.
    mouse: Option<Pos2>,
}

impl Canvas {
    fn new(size: [usize; 2]) -> Self {
        let ctx = egui::Context::default();
        style(&ctx);
        Canvas {
            ctx,
            size,
            scale: 1.0,
            fonts: ([1, 1], vec![Color32::WHITE]),
            time: 100.0,
            mouse: None,
        }
    }

    fn take(&mut self, delta: &ImageDelta) {
        let egui::ImageData::Color(image) = &delta.image;
        let [w, h] = image.size;
        match delta.pos {
            None => self.fonts = (image.size, image.pixels.clone()),
            Some([x, y]) => {
                let full = self.fonts.0[0];
                for row in 0..h {
                    self.fonts.1[(y + row) * full + x..][..w].copy_from_slice(&image.pixels[row * w..][..w]);
                }
            }
        }
    }

    /// Run frames for `secs`, then return what the last one draws.
    fn play(&mut self, secs: f64, mut draw: impl FnMut(&egui::Context)) -> Vec<egui::ClippedPrimitive> {
        let mut last = Vec::new();
        let frames = (secs * 20.0).ceil().max(2.0) as usize;
        for _ in 0..frames {
            self.time += secs / frames as f64;
            let mut events = Vec::new();
            if let Some(at) = self.mouse {
                events.push(egui::Event::PointerMoved(at));
            }
            let input = egui::RawInput {
                screen_rect: Some(egui::Rect::from_min_size(
                    Pos2::ZERO,
                    Vec2::new(self.size[0] as f32, self.size[1] as f32),
                )),
                time: Some(self.time),
                events,
                focused: true,
                ..Default::default()
            };
            self.ctx.set_pixels_per_point(self.scale);
            let out = self.ctx.clone().run(input, &mut draw);
            for (_, delta) in &out.textures_delta.set {
                self.take(delta);
            }
            last = self.ctx.tessellate(out.shapes, out.pixels_per_point);
        }
        last
    }

    fn pixels(&self, shapes: &[egui::ClippedPrimitive]) -> Vec<[f32; 3]> {
        let (w, h) = (
            (self.size[0] as f32 * self.scale) as usize,
            (self.size[1] as f32 * self.scale) as usize,
        );
        let mut out = vec![[0.0f32; 3]; w * h];
        let ([fw, fh], font) = &self.fonts;
        for shape in shapes {
            let Primitive::Mesh(mesh) = &shape.primitive else {
                continue;
            };
            assert_eq!(mesh.texture_id, TextureId::default());
            let clip = shape.clip_rect * self.scale;
            for t in mesh.indices.chunks_exact(3) {
                let v = [0, 1, 2].map(|n| mesh.vertices[t[n] as usize]);
                let q = v.map(|v| v.pos * self.scale);
                let area = (q[1] - q[0]).x * (q[2] - q[0]).y - (q[1] - q[0]).y * (q[2] - q[0]).x;
                if area.abs() < 1e-6 {
                    continue;
                }
                let low = |f: fn(&Pos2) -> f32, edge: f32| {
                    q.iter().map(f).fold(f32::MAX, f32::min).max(edge).max(0.0) as usize
                };
                let high = |f: fn(&Pos2) -> f32, edge: f32, most: usize| {
                    (q.iter().map(f).fold(f32::MIN, f32::max).min(edge).ceil().max(0.0) as usize).min(most)
                };
                for y in low(|p| p.y, clip.top())..high(|p| p.y, clip.bottom(), h) {
                    for x in low(|p| p.x, clip.left())..high(|p| p.x, clip.right(), w) {
                        let c = Pos2::new(x as f32 + 0.5, y as f32 + 0.5);
                        if !clip.contains(c) {
                            continue;
                        }
                        let side = |a: Pos2, b: Pos2| ((b - a).x * (c - a).y - (b - a).y * (c - a).x) / area;
                        let part = [side(q[1], q[2]), side(q[2], q[0]), side(q[0], q[1])];
                        if part.iter().any(|p| *p < 0.0) {
                            continue;
                        }
                        let sum = |f: &dyn Fn(&egui::epaint::Vertex) -> f32| -> f32 {
                            v.iter().zip(part).map(|(v, p)| f(v) * p).sum()
                        };
                        let u = (sum(&|v| v.uv.x) * *fw as f32) as usize;
                        let r = (sum(&|v| v.uv.y) * *fh as f32) as usize;
                        let ink = font[(r.min(fh - 1)) * fw + u.min(fw - 1)].to_array();
                        let alpha = sum(&|v| f32::from(v.color.a())) * f32::from(ink[3]) / 65025.0;
                        let to = &mut out[y * w + x];
                        for (n, to) in to.iter_mut().enumerate() {
                            let color = sum(&|v| f32::from(v.color.to_array()[n])) * f32::from(ink[n]) / 255.0;
                            *to = color + *to * (1.0 - alpha);
                        }
                    }
                }
            }
        }
        out
    }

    fn keep(&self, name: &str, shapes: &[egui::ClippedPrimitive]) {
        use std::io::Write;
        assert!(!shapes.is_empty(), "{name} drew nothing");
        let Some(dir) = std::env::var_os("FREEFALL_PICTURES") else {
            return;
        };
        let only = std::env::var("ONLY").unwrap_or_default();
        if !only.is_empty() && !only.split(',').any(|n| name.starts_with(n)) {
            return;
        }
        let bytes: Vec<u8> = self
            .pixels(shapes)
            .into_iter()
            .flatten()
            .map(|c| c.round().clamp(0.0, 255.0) as u8)
            .collect();
        let path = std::path::Path::new(&dir).join(format!("{name}.ppm"));
        let mut f = std::fs::File::create(path).unwrap();
        let size = self.size.map(|s| (s as f32 * self.scale) as usize);
        writeln!(f, "P6 {} {} 255", size[0], size[1]).unwrap();
        f.write_all(&bytes).unwrap();
    }
}

fn known() -> skills::SkillsState {
    let entry = |text: &str, outcome: &str| Entry {
        text: text.into(),
        at: 0,
        outcome: Some(outcome.into()),
    };
    skills::SkillsState::for_pictures(Memory {
        tasks: vec![entry("Open Discord", "done"), entry("Close the game", "stopped")],
        preferences: vec![entry("I like short answers.", "")],
        ..Default::default()
    })
}

fn app(ctx: &egui::Context) -> App {
    let settings = Settings {
        provider: "ollama".into(),
        model: "qwen3.5:9b".into(),
        mode: "drive".into(),
        drive_consent: true,
        onboarded: true,
        stt: "parakeet:v3".into(),
        ..Settings::default()
    };
    let mut app = App::with(ctx.clone(), settings, channel().0, channel().1, channel().1, false);
    app.models = models::ModelsState::for_pictures(&app.settings);
    app.skills = known();
    app.brain = BrainState::Ready {
        verified: true,
        notes: Vec::new(),
    };
    app
}

fn working(app: &mut App) {
    app.begin("Write a story in Notes".into());
    app.status = "Working: Typing".into();
    let step = |doing: &str, text: &str, took| Step {
        text: text.into(),
        doing: doing.into(),
        began: Instant::now(),
        took,
        failed: false,
    };
    app.current.as_mut().unwrap().steps = vec![
        step("Opening Discord", "Opened Discord", Some(0.4)),
        step("Clicking Notes", "Clicked Notes", Some(0.2)),
        step("Typing the story", "Typed the story", None),
    ];
}

fn shot(name: &str, size: [usize; 2], prepare: impl FnOnce(&mut App)) {
    let mut c = Canvas::new(size);
    // SCALE=2: twice the pixels, for the pictures of the README.
    c.scale = std::env::var("SCALE").ok().and_then(|s| s.parse().ok()).unwrap_or(1.0);
    let mut app = app(&c.ctx);
    prepare(&mut app);
    // At its first instant, while it moves, and at rest.
    let first = c.play(0.02, |ctx| app.panel(ctx));
    c.pixels(&first);
    let rest = c.play(1.2, |ctx| app.panel(ctx));
    c.keep(name, &rest);
}

const FULL: [usize; 2] = [900, 660];

#[test]
fn home_draws_in_every_state() {
    shot("home", FULL, |_| {});
    shot("home-small", [720, 500], |_| {});
    shot("home-listening", FULL, |a| {
        a.listening = true;
        a.record_heard("I should call my sister".into(), "ignored".into());
    });
    shot("home-working", FULL, working);
    shot("home-done", FULL, |a| {
        working(a);
        let task = a.current.as_mut().unwrap();
        task.started -= Duration::from_millis(2400);
        task.steps[2].took = Some(1.8);
        a.note(
            LineKind::Said,
            "Written. I did not send it. Say undo to take it back.".into(),
        );
        a.finish(Ok("done".into()));
        a.pointer = (pointer::State::Done, Instant::now());
    });
    shot("home-error", FULL, |a| {
        working(a);
        a.finish(Err("max_turns: Stopped after 8 turns without finishing".into()));
    });
    shot("home-consent", FULL, |a| {
        a.consent = Some(Pending {
            text: "Your screen goes to Ollama on this PC. Nothing leaves it.".into(),
            why: String::new(),
            kind: String::new(),
            seconds: 0.0,
            since: Instant::now(),
            reply: channel().0,
        });
    });
    shot("home-failed", FULL, |a| {
        a.brain = BrainState::Failed("Python stopped".into());
        a.error = Some("The microphone is used by another app.".into());
    });
}

#[test]
fn every_page_draws() {
    for page in Page::ALL {
        for (suffix, size) in [("", FULL), ("-small", [720, 500])] {
            shot(&format!("page-{page:?}{suffix}").to_lowercase(), size, |a| {
                working(a);
                a.finish(Ok("done".into()));
                a.skills = known();
                a.page = page;
                a.page_shown = (page, 0.0, 0);
            });
        }
    }
    for (name, state) in [
        ("latest", crate::update::State::Latest),
        ("getting", crate::update::State::Getting("Version 0.6.0: 43%".into())),
    ] {
        shot(&format!("page-update-{name}"), FULL, |a| {
            a.page = Page::About;
            *a.update.lock().unwrap() = state;
        });
    }
    shot("home-updated", FULL, |a| {
        a.updated = Some(crate::update::outcome("0", "0.6.0"))
    });
    shot("page-activity-empty", FULL, |a| {
        a.skills = skills::SkillsState::for_pictures(Memory::default());
        a.page = Page::History;
    });
    shot("page-safety-ask", FULL, |a| {
        a.settings.mode = "dry-run".into();
        a.settings.drive_consent = false;
        a.drive_ask = true;
        a.page = Page::Safety;
    });
}

#[test]
fn the_first_run_draws() {
    for step in 0..5 {
        shot(&format!("setup-{step}"), FULL, |a| {
            a.wizard = Some(wizard::Wizard { step });
            a.setup = setup::Setup::for_pictures(Vec::new(), &[]);
        });
    }
    let now = |line: &str, k| setup::Stage::Now(line.into(), k);
    shot("setup-fetching", FULL, |a| {
        a.wizard = Some(wizard::Wizard { step: 4 });
        a.setup = setup::Setup::for_pictures(
            vec![
                ("parakeet:v3", setup::Stage::Done),
                ("ollama", setup::Stage::Done),
                ("qwen3.5:9b", now("Downloading 43% of 6.6 GB", Some(0.43))),
            ],
            &["parakeet:v3", "ollama"],
        );
    });
    shot("setup-failed", FULL, |a| {
        a.setup = setup::Setup::for_pictures(
            vec![
                ("ollama", setup::Stage::Failed("no answer from github.com".into())),
                ("qwen3.5:9b", setup::Stage::Waiting),
            ],
            &[],
        );
    });
}

#[test]
fn a_question_draws_whatever_it_is_about() {
    for (n, (kind, text, why)) in [
        ("type", "Type this in “Message #notes”? “Once upon a time, there was a brave knight who rode into the dark forest to save the princess.”", "Nothing is sent, only typed."),
        ("send", "Press Enter in Discord?", "In a chat, Enter sends the message."),
        ("delete", "Click “Delete message” in Discord?", "I ask before buttons that send, delete, pay or save."),
        ("", "Press Enter here? It may send something.", ""),
    ]
    .into_iter()
    .enumerate()
    {
        let mut c = Canvas::new([CONFIRM_SIZE[0] as usize, CONFIRM_SIZE[1] as usize]);
        let mut app = app(&c.ctx);
        app.listening = n % 2 == 0;
        app.confirm = Some(Pending {
            text: text.into(),
            why: why.into(),
            kind: kind.into(),
            seconds: 60.0,
            since: Instant::now(),
            reply: channel().0,
        });
        let shapes = c.play(0.8, |ctx| {
            app.confirm_card(ctx, 0.7);
        });
        c.keep(&format!("ask-{n}"), &shapes);
    }
}

/// A page of text over a screen, in a look that was asked for in words.
fn message_picture(name: &str, look: &str, text: &str, page: usize, back: Color32) -> usize {
    use crate::look::{Look, Said};
    let mut canvas = Canvas::new([1920, 1040]);
    let look = match Look::default().after(look) {
        Some(Said::Look(l)) => l,
        other => panic!("{look}: {other:?}"),
    };
    canvas.ctx.set_fonts(system_fonts(&look));
    let screen = egui::Rect::from_min_size(Pos2::ZERO, Vec2::new(1920.0, 1040.0));
    let mut pages = 0;
    let shapes = canvas.play(0.2, |ctx| {
        let p = ctx.debug_painter();
        p.rect_filled(screen, 0.0, back);
        let sheet = message::Sheet::new(ctx, &look, text, screen);
        pages = sheet.pages();
        for n in 0..pages {
            assert!(
                screen.expand(1.0).contains_rect(sheet.covers(n).shrink(15.0)),
                "{name}: page {n} leaves the screen"
            );
        }
        sheet.paint(&p, &look, page, Pos2::ZERO, 30.0, name.contains("failed"));
    });
    canvas.keep(name, &shapes);
    pages
}

const SUMMARY: &str = "# What is on your screen\nBrave shows a page about **mechanical engineering** with three results.\n\n- Mechanical engineering is the study of machines, forces and movement.\n- The page from Wikipedia explains its history and the main fields.\n- The third one is about careers: what to study, and what one earns.\n\n1. Open the first result\n2. Read the part about jobs\n\nSay “open the first one” and I will.";

#[test]
fn his_messages_can_be_read_in_every_look() {
    let long = format!("{SUMMARY}\n\n{}", "Engineers design, build and test machines. They work with people from other fields, and they learn all their life. It is a broad job. ".repeat(17));
    let light = Color32::from_rgb(236, 238, 241);
    let dark = Color32::from_rgb(24, 26, 33);
    assert_eq!(message_picture("message-short", "", "Opened Steam.", 0, light), 1);
    assert_eq!(message_picture("message-summary", "", SUMMARY, 0, light), 1);
    assert_eq!(message_picture("message-long", "", &long, 0, dark), 1);
    assert_eq!(
        message_picture("message-paper", "colors #000000 #ffffff; size +", SUMMARY, 0, light),
        1
    );
    assert_eq!(
        message_picture(
            "message-blue-left",
            "colors - #1e5ab4; place left; font comic",
            SUMMARY,
            0,
            light
        ),
        1
    );
    assert_eq!(
        message_picture(
            "message-big-right",
            "size ++; place right; colors #ffd75e #202020",
            SUMMARY,
            0,
            dark
        ),
        1
    );
    assert_eq!(
        message_picture(
            "message-failed",
            "place bottom-right",
            "I could not find “Stork” on this page. Say it another way?",
            0,
            light
        ),
        1
    );
    let pages = message_picture("message-pages", "size 30; font georgia", &long, 0, light);
    assert!(pages > 1, "{pages}");
    message_picture("message-pages-last", "size 30; font georgia", &long, pages - 1, light);
    // No word is lost, whatever the size.
    for look in ["size 11", "size 44", "width 240", "size 24; place left"] {
        message_picture("message-any", look, &long, 0, light);
    }
}

#[test]
fn numbers_and_the_grid_can_be_read_on_any_page() {
    let screen = Vec2::new(1920.0, 1080.0);
    let many = (0..120).map(|n| format!("{} {} {}", n + 1, 300 + (n % 10) * 950, 500 + (n / 10) * 700));
    let close = [
        "200 3000 9900",
        "201 3040 9900",
        "202 3080 9900",
        "203 0 0",
        "204 9999 9999",
    ];
    let numbers = format!(
        "numbers {}",
        many.chain(close.map(String::from)).collect::<Vec<_>>().join(";")
    );
    for (name, words) in [
        ("marks-numbers", numbers.as_str()),
        ("marks-grid", "grid 0 0 10000 10000 16 9"),
        ("marks-near", "grid 3000 3000 940 1660 4 4"),
    ] {
        let mut canvas = Canvas::new([1920, 1080]);
        let m = marks::Marks::read(words).unwrap();
        let shapes = canvas.play(0.2, |ctx| {
            let p = ctx.debug_painter();
            p.rect_filled(
                egui::Rect::from_min_size(Pos2::ZERO, screen),
                0.0,
                Color32::from_rgb(236, 238, 241),
            );
            p.rect_filled(
                egui::Rect::from_min_size(Pos2::new(960.0, 0.0), screen),
                0.0,
                Color32::from_rgb(24, 26, 33),
            );
            m.paint(&p, screen, 1.0);
        });
        canvas.keep(name, &shapes);
    }
}

/// Sixty pictures a second of the real window, for the video (video/).
#[path = "film.rs"]
mod film;
