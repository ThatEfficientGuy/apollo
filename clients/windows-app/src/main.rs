//! Freefall for Windows: a tray app with push to talk, the on-screen
//! companion and a panel to ask, review and set up.
//!
//! Windows:
//! - the root viewport is the companion: a small transparent window that
//!   flies to where the agent acts and parks off screen otherwise.
//!   Click-through, always on top, never focused, left out of Apollo's own picture.
//!   It also keeps egui's loop alive while the panel is closed.
//! - the answer card, a small window at the bottom right.
//! - the panel (Ask, History, Settings) opens from the tray.
//! - the consent and confirmation windows, always on top.
//!
//! The engine thread ([`engine`]) owns the brain and the sessions.

#![cfg_attr(not(test), windows_subsystem = "windows")]
// Elsewhere only the OS-neutral parts build (the workspace builds and tests
// everywhere); they are unused there.
#![cfg_attr(not(windows), allow(dead_code, unused_imports, unused_variables))]

mod audio;
mod connect;
mod credentials;
mod engine;
mod http;
mod identity;
mod look;
mod memory;
mod moved;
mod settings;
#[cfg(windows)]
mod tray;
#[cfg(windows)]
mod ui;
mod update;
mod winutil;

#[cfg(not(windows))]
fn main() {
    eprintln!("Freefall's app runs on Windows. On Linux use freefall-linux; on a Mac, Freefall.app.");
    std::process::exit(2);
}

#[cfg(windows)]
fn main() -> eframe::Result<()> {
    use eframe::egui;

    if std::env::args().any(|a| a == "--quit") {
        winutil::request_quit();
        return Ok(());
    }
    // One exact thing Windows does itself, asked by the brain (control.rs).
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|a| a == "--control") {
        use std::io::Write;
        let rest: Vec<&str> = args[1..].iter().map(String::as_str).collect();
        let _ = writeln!(std::io::stdout(), "{}", freefall_windows::win::control::run(&rest));
        return Ok(());
    }
    // The copy that puts the new version in place while the app is closed.
    if args.first().is_some_and(|a| a == "--finish-update") {
        update::finish(&args[1..]);
        return Ok(());
    }
    // Already running: that Apollo shows its window; this launch ends.
    let event = match winutil::single_instance() {
        winutil::Instance::Second => return Ok(()),
        winutil::Instance::First(event) => event,
    };
    ui::LAUNCH_EVENT.store(event, std::sync::atomic::Ordering::Relaxed);
    // Before anything reads a setting: Freefall's folders become Apollo's.
    let _ = ui::MOVED.set(moved::settle());

    // A windowed app has no console: a panic would end it without a word.
    // Keep what happened in %APPDATA%\\Apollo\\panic.log.
    let default_hook = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        if let Some(path) = settings::Settings::path().map(|p| p.with_file_name("panic.log")) {
            let thread = std::thread::current().name().unwrap_or("unnamed").to_string();
            let trace = std::backtrace::Backtrace::force_capture();
            // The first of several says why: each is added, not written over.
            let long = std::fs::metadata(&path).is_ok_and(|m| m.len() > 200_000);
            let mut file = std::fs::OpenOptions::new();
            let file = file.create(true).write(true).append(!long).truncate(long).open(path);
            if let Ok(mut file) = file {
                let at = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH);
                let at = at.map_or(0, |d| d.as_secs());
                let _ =
                    std::io::Write::write_all(&mut file, format!("{at} thread {thread}: {info}\n{trace}\n").as_bytes());
            }
        }
        default_hook(info);
    }));
    winutil::dpi_aware();
    winutil::full_speed();
    winutil::watch_emergency_exit();
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_title("Apollo companion")
            .with_position(ui::PARKED)
            .with_inner_size(ui::COMPANION_SIZE)
            .with_min_inner_size(ui::COMPANION_SIZE)
            .with_max_inner_size(ui::COMPANION_SIZE)
            .with_maximize_button(false)
            .with_fullscreen(false)
            .with_decorations(false)
            .with_transparent(true)
            .with_mouse_passthrough(true)
            .with_window_level(egui::WindowLevel::AlwaysOnTop)
            .with_taskbar(false)
            .with_active(false)
            .with_resizable(false),
        // `winutil::next_refresh` paces the frames instead: the graphics
        // driver keeps a whole processor core busy while it waits.
        vsync: false,
        ..Default::default()
    };
    eframe::run_native("Apollo", options, Box::new(|cc| Ok(Box::new(ui::App::new(cc)))))
}
