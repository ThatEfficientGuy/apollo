//! Brave in the background: one explicitly started, per-session pairing.
use super::*;
use freefall_windows::win::bridge::{self, Pair};
use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};

enum Event {
    Ready(Pair),
    Status(bool),
    Closed,
}

#[derive(Default)]
pub(super) struct Browser {
    process: Option<Child>,
    events: Option<Receiver<Event>>,
    paired: bool,
    error: Option<String>,
}

impl Browser {
    fn start(&mut self, ctx: egui::Context) -> Result<(), String> {
        let python = engine::brain_python().ok_or("Cannot find Apollo's Python runtime.")?;
        let root = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent()?.parent().map(PathBuf::from))
            .filter(|p| p.join("scripts/paired_brave.py").is_file())
            .ok_or("Browser components missing. Use the installer with Brave support.")?;
        let state = PathBuf::from(std::env::var_os("LOCALAPPDATA").ok_or("Missing local app folder.")?);
        let state = crate::moved::folder(&state).join("PairedBrave");
        let mut child = Command::new(python)
            .args(["-I", "-B"])
            .arg(root.join("scripts/paired_brave.py"))
            .args(["--desktop", "--state"])
            .arg(state)
            .creation_flags(0x08000000)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|e| format!("Cannot start Brave pairing ({e})."))?;
        let stdout = child.stdout.take().ok_or("Missing pairing channel.")?;
        let (tx, rx) = channel();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                let event = match line.trim() {
                    "paired" => Event::Status(true),
                    "waiting" => Event::Status(false),
                    "closed" => break,
                    _ => {
                        let Ok(config) = serde_json::from_str::<Session>(&line) else {
                            break;
                        };
                        let Ok(pair) = Pair::new(config.pid, config.port, config.key) else {
                            break;
                        };
                        Event::Ready(pair)
                    }
                };
                if tx.send(event).is_err() {
                    return;
                }
                ctx.request_repaint();
            }
            let _ = tx.send(Event::Closed);
            ctx.request_repaint();
        });
        self.process = Some(child);
        self.events = Some(rx);
        Ok(())
    }

    pub(super) fn poll(&mut self, ctx: &egui::Context) {
        while let Some(event) = self.events.as_ref().and_then(|rx| rx.try_recv().ok()) {
            match event {
                Event::Ready(pair) => {
                    if let Err(e) = bridge::desktop(Some(pair)) {
                        self.stop();
                        self.error = Some(e);
                    }
                }
                Event::Status(paired) => self.paired = paired,
                Event::Closed => {
                    self.stop();
                    self.error = Some("Pairing ended. Close the isolated Brave window before starting another session. Check that Brave is installed and no other native host is registered.".into());
                }
            }
            ctx.request_repaint();
        }
    }

    fn stop(&mut self) {
        self.events = None;
        self.paired = false;
        if let Err(e) = bridge::desktop(None) {
            self.error = Some(e);
        }
        if let Some(mut child) = self.process.take() {
            drop(child.stdin.take());
            std::thread::spawn(move || {
                let _ = child.wait();
            });
        }
    }
}

impl Drop for Browser {
    fn drop(&mut self) {
        self.stop();
    }
}

#[derive(serde::Deserialize)]
struct Session {
    pid: u32,
    port: u16,
    key: String,
}

impl App {
    pub(super) fn browser_ui(&mut self, ui: &mut egui::Ui) {
        use kit::{Feel, icons as i};
        let started = self.browser.process.is_some();
        let (color, line) = match (started, self.browser.paired) {
            (false, _) => (
                ACCENT_LIGHT,
                "Lets me work in a separate Brave window while you use your mouse.",
            ),
            (true, false) => (
                WARN,
                "In that window, open the extensions menu and click “Apollo local browser bridge”.",
            ),
            (true, true) => (OK, "Connected. Click the extension to take it back."),
        };
        let (mut open, mut take, mut end) = (false, false, false);
        kit::row(ui, i::GLOBE, color, "Brave in the background", line, |ui| {
            if !started {
                open = kit::button(ui, None, "Open", Feel::Plain).clicked();
                return;
            }
            if self.browser.paired {
                take = kit::button(ui, None, "Use it", Feel::Main).clicked();
            }
            end = kit::button(ui, None, "End", Feel::Plain).clicked();
        });
        if open {
            self.browser.error = self.browser.start(ui.ctx().clone()).err();
        }
        if take {
            let mut settings = self.settings.clone();
            settings.mode = Mode::Background.as_str().into();
            settings.private_app = "brave".into();
            settings.require_brave_pair = true;
            self.models.private_draft = "brave".into();
            self.apply(settings);
        }
        if end {
            self.browser.stop();
            if self.settings.mode() == Mode::Background && self.settings.private_app.eq_ignore_ascii_case("brave") {
                self.set_mode(Mode::DryRun);
            }
        }
        if self.settings.require_brave_pair && !started {
            let mut stop = false;
            kit::row(
                ui,
                i::WARNING,
                WARN,
                "Brave waits for this window",
                "Open it, or stop using Brave this way.",
                |ui| {
                    stop = kit::button(ui, None, "Stop", Feel::Plain).clicked();
                },
            );
            if stop {
                let mut s = self.settings.clone();
                s.require_brave_pair = false;
                s.mode = Mode::DryRun.as_str().into();
                self.apply(s);
            }
        }
        if let Some(error) = &self.browser.error {
            ui.colored_label(WARN, error);
        }
    }
}
