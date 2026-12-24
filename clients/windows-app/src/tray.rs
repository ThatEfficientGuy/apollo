//! The notification-area icon and its menu. Built on the UI thread (it needs
//! that thread's message loop); clicks arrive through handlers that forward
//! them to the app and wake it.

use freefall_client_core::protocol::Mode;
use tray_icon::menu::{CheckMenuItem, Menu, MenuEvent, MenuId, MenuItem, PredefinedMenuItem, Submenu};
use tray_icon::{Icon, MouseButton, MouseButtonState, TrayIcon, TrayIconBuilder, TrayIconEvent};

use crate::settings::{MODES, mode_label};

pub enum TrayMsg {
    Open,
    Ask,
    Stop,
    Mode(Mode),
    Settings,
    Quit,
}

pub struct Tray {
    _icon: TrayIcon,
    open: MenuId,
    ask: MenuId,
    stop: MenuId,
    settings: MenuId,
    quit: MenuId,
    modes: Vec<(Mode, CheckMenuItem)>,
}

impl Tray {
    pub fn build(mode: Mode) -> Result<Tray, String> {
        let open = MenuItem::new("Open Apollo", true, None);
        let ask = MenuItem::new("Ask…", true, None);
        let stop = MenuItem::new("Stop (Esc twice)", true, None);
        let settings = MenuItem::new("Settings", true, None);
        let quit = MenuItem::new("Quit Apollo", true, None);
        let modes: Vec<(Mode, CheckMenuItem)> = MODES
            .iter()
            .map(|&m| (m, CheckMenuItem::new(mode_label(m), true, m == mode, None)))
            .collect();
        let mode_items: Vec<&dyn tray_icon::menu::IsMenuItem> = modes
            .iter()
            .map(|(_, i)| i as &dyn tray_icon::menu::IsMenuItem)
            .collect();
        let mode_menu = Submenu::with_items("Mode", true, &mode_items).map_err(|e| e.to_string())?;
        let menu = Menu::new();
        menu.append_items(&[
            &open,
            &ask,
            &stop,
            &PredefinedMenuItem::separator(),
            &mode_menu,
            &settings,
            &PredefinedMenuItem::separator(),
            &quit,
        ])
        .map_err(|e| e.to_string())?;
        let icon = TrayIconBuilder::new()
            .with_menu(Box::new(menu))
            .with_menu_on_left_click(false)
            .with_tooltip("Apollo")
            .with_icon(icon(32).map_err(|e| e.to_string())?)
            .build()
            .map_err(|e| format!("cannot add the tray icon: {e}"))?;
        Ok(Tray {
            _icon: icon,
            open: open.id().clone(),
            ask: ask.id().clone(),
            stop: stop.id().clone(),
            settings: settings.id().clone(),
            quit: quit.id().clone(),
            modes,
        })
    }

    /// Route menu and icon events to `send`, which also wakes the UI.
    pub fn listen(send: impl Fn(TrayEvent) + Send + Sync + Clone + 'static) {
        let menu_send = send.clone();
        MenuEvent::set_event_handler(Some(move |e: MenuEvent| menu_send(TrayEvent::Menu(e.id))));
        TrayIconEvent::set_event_handler(Some(move |e: TrayIconEvent| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = e
            {
                send(TrayEvent::LeftClick);
            }
        }));
    }

    pub fn translate(&self, e: TrayEvent) -> Option<TrayMsg> {
        let id = match e {
            TrayEvent::LeftClick => return Some(TrayMsg::Open),
            TrayEvent::Menu(id) => id,
        };
        if id == self.open {
            Some(TrayMsg::Open)
        } else if id == self.ask {
            Some(TrayMsg::Ask)
        } else if id == self.stop {
            Some(TrayMsg::Stop)
        } else if id == self.settings {
            Some(TrayMsg::Settings)
        } else if id == self.quit {
            Some(TrayMsg::Quit)
        } else {
            self.modes
                .iter()
                .find(|(_, i)| *i.id() == id)
                .map(|(m, _)| TrayMsg::Mode(*m))
        }
    }

    /// Show `mode` as the checked one.
    pub fn set_mode(&self, mode: Mode) {
        for (m, item) in &self.modes {
            item.set_checked(*m == mode);
        }
    }
}

pub enum TrayEvent {
    LeftClick,
    Menu(MenuId),
}

/// Freefall's mark, drawn: the cloud pointer (ui/pointer.rs), sky blue with
/// a darker edge, on a transparent square. Each pixel is the share of 4 x 4
/// sample points inside the outline, so edges are smooth at 16 and 32 px.
pub fn icon_rgba(size: u32) -> Vec<u8> {
    let outline = crate::ui::pointer_outline();
    // The drawing spans x 7..45 and y 3..56 in design units: centre it.
    let (x0, x1, y0, y1) = (5.0_f32, 46.0_f32, 1.5_f32, 56.5_f32);
    let unit = size as f32 / (y1 - y0).max(x1 - x0);
    let dx = (size as f32 - (x1 - x0) * unit) / 2.0;
    let inside = |x: f32, y: f32| {
        // Even-odd rule on the outline (a closed polygon).
        let mut hit = false;
        let n = outline.len();
        for k in 0..n {
            let (a, b) = (outline[k], outline[(k + 1) % n]);
            if (a.y > y) != (b.y > y) && x < a.x + (y - a.y) / (b.y - a.y) * (b.x - a.x) {
                hit = !hit;
            }
        }
        hit
    };
    let mut rgba = Vec::with_capacity((size * size * 4) as usize);
    for py in 0..size {
        for px in 0..size {
            let (mut cover, mut core) = (0u32, 0u32);
            for sy in 0..4 {
                for sx in 0..4 {
                    let ux = (px as f32 + (sx as f32 + 0.5) / 4.0 - dx) / unit + x0;
                    let uy = (py as f32 + (sy as f32 + 0.5) / 4.0) / unit + y0;
                    if inside(ux, uy) {
                        cover += 1;
                        // Well inside: one design unit from every edge.
                        let edge = 1.6 * (32.0 / size as f32).max(1.0);
                        if [(edge, 0.0), (-edge, 0.0), (0.0, edge), (0.0, -edge)]
                            .iter()
                            .all(|(ex, ey)| inside(ux + ex, uy + ey))
                        {
                            core += 1;
                        }
                    }
                }
            }
            let a = cover as f32 / 16.0;
            let fill = if cover == 0 { 0.0 } else { core as f32 / cover as f32 };
            // Sky blue inside, a deep blue rim.
            let mix = |light: f32, dark: f32| (dark + (light - dark) * fill) as u8;
            rgba.extend_from_slice(&[mix(59.0, 12.0), mix(167.0, 68.0), mix(232.0, 124.0), (a * 255.0) as u8]);
        }
    }
    rgba
}

fn icon(size: u32) -> Result<Icon, tray_icon::BadIcon> {
    Icon::from_rgba(icon_rgba(size), size, size)
}

#[cfg(test)]
mod tests {
    #[test]
    fn the_icon_is_square_rgba_with_a_transparent_corner() {
        let px = super::icon_rgba(32);
        assert_eq!(px.len(), 32 * 32 * 4);
        assert_eq!(px[3], 0, "corner is transparent");
        // Inside the pointer's body, under the tip.
        let mid = ((18 * 32 + 9) * 4) as usize;
        assert_eq!(px[mid + 3], 255, "the pointer is opaque");
        assert_eq!(&px[mid..mid + 3], &[59, 167, 232], "sky blue inside");
        // Top right is outside the arrow.
        let away = ((2 * 32 + 29) * 4) as usize;
        assert_eq!(px[away + 3], 0);
    }
}
