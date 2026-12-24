//! What Windows itself knows how to do exactly: pause what is playing, set
//! the volume, minimize the window in front. The brain asks through
//! `Apollo.exe --control ...` (it runs on the same PC) for something the
//! user said in so many words, instead of guessing a button on a picture.
//! Every answer is what Windows reports afterwards, not what was asked.

use std::time::{Duration, Instant};

use serde_json::{Value, json};
use windows::Media::Control::{
    GlobalSystemMediaTransportControlsSession as Session, GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
};
use windows::Win32::Foundation::{HWND, LPARAM, PROPERTYKEY};
use windows::Win32::Graphics::Dwm::{DWMWA_CLOAKED, DwmGetWindowAttribute};
use windows::Win32::Media::Audio::Endpoints::IAudioEndpointVolume;
use windows::Win32::Media::Audio::{
    AudioSessionStateActive, DEVICE_STATE_ACTIVE, EDataFlow, ERole, IAudioSessionControl2, IAudioSessionManager2,
    IMMDevice, IMMDeviceEnumerator, ISimpleAudioVolume, MMDeviceEnumerator, eCapture, eCommunications, eConsole,
    eMultimedia, eRender,
};
use windows::Win32::System::Com::{
    CLSCTX_ALL, COINIT_MULTITHREADED, CoCreateInstance, CoInitializeEx, CoTaskMemFree, STGM_READ,
};
use windows::Win32::UI::WindowsAndMessaging::{
    EnumWindows, GWL_EXSTYLE, GetClassNameW, GetWindowLongPtrW, GetWindowTextLengthW, GetWindowThreadProcessId,
    IsIconic, IsWindowVisible, IsZoomed, SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE, ShowWindowAsync, WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW,
};
use windows::core::{BOOL, GUID, HRESULT, IUnknown, Interface, PCWSTR};

/// Runs one request and returns the JSON line to print:
/// `{"ok": true, ...}` or `{"ok": false, "error": "a_code"}`.
pub fn run(args: &[&str]) -> String {
    let _ = unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) };
    let done = match args {
        ["media", what] => media(what),
        ["volume", what] => speakers()
            .map_err(|_| "no_speakers".into())
            .and_then(|v| volume(&v, what)),
        ["mic", what] => microphone()
            .map_err(|_| "no_microphone".into())
            .and_then(|v| volume(&v, what)),
        ["device", kind @ ("out" | "in"), "list"] => devices(kind).map(|all| json!({"devices": all})),
        ["device", kind @ ("out" | "in"), "use", id] => use_device(kind, id),
        ["window", what] => window(what),
        ["text", rest @ ..] => super::text::run(rest),
        ["menu", rest @ ..] => super::menu::run(rest),
        ["sound", programs, what] => sound(programs, what),
        _ => Err("unknown_request".into()),
    };
    match done {
        Ok(mut value) => {
            value["ok"] = json!(true);
            value
        }
        Err(error) => json!({"ok": false, "error": error}),
    }
    .to_string()
}

fn why(e: windows::core::Error) -> String {
    format!("windows_error: {}", e.message())
}

fn status(s: &Session) -> Option<Status> {
    s.GetPlaybackInfo().ok()?.PlaybackStatus().ok()
}

fn media(what: &str) -> Result<Value, String> {
    let manager = Manager::RequestAsync().and_then(|r| r.join()).map_err(why)?;
    let current = manager.GetCurrentSession().ok();
    let all: Vec<Session> = manager
        .GetSessions()
        .map(|v| v.into_iter().collect())
        .unwrap_or_default();
    // The one Windows puts first when it fits, else any other that does.
    let pick = |wanted: Status| {
        current
            .iter()
            .chain(all.iter())
            .find(|s| status(s) == Some(wanted))
            .cloned()
    };
    let playing = pick(Status::Playing);
    if what == "state" {
        return Ok(json!({"playing": playing.is_some(), "players": all.len()}));
    }
    let (session, goal) = match what {
        "pause" => match playing {
            Some(s) => (s, Some(Status::Paused)),
            None if all.is_empty() => return Err("nothing_playing".into()),
            None => return Ok(json!({"already": true})),
        },
        "play" => match (playing, pick(Status::Paused).or(current)) {
            (Some(_), _) => return Ok(json!({"already": true})),
            (None, Some(s)) => (s, Some(Status::Playing)),
            (None, None) => return Err("nothing_to_play".into()),
        },
        "next" | "previous" => (playing.or(current).ok_or("nothing_playing")?, None),
        _ => return Err("unknown_request".into()),
    };
    let sent = match what {
        "pause" => session.TryPauseAsync(),
        "play" => session.TryPlayAsync(),
        "next" => session.TrySkipNextAsync(),
        _ => session.TrySkipPreviousAsync(),
    };
    if !sent.and_then(|r| r.join()).map_err(why)? {
        return Err("player_refused".into());
    }
    if let Some(goal) = goal {
        let until = Instant::now() + Duration::from_millis(1500);
        while status(&session) != Some(goal) {
            if Instant::now() > until {
                return Err("not_confirmed".into());
            }
            std::thread::sleep(Duration::from_millis(30));
        }
    }
    Ok(json!({}))
}

fn output() -> windows::core::Result<IMMDevice> {
    chosen(eRender, eMultimedia)
}

/// The device Windows uses now, for one kind and one use.
fn chosen(flow: EDataFlow, role: ERole) -> windows::core::Result<IMMDevice> {
    // SAFETY: COM is started by `run`.
    unsafe {
        let devices: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL)?;
        devices.GetDefaultAudioEndpoint(flow, role)
    }
}

fn microphone() -> windows::core::Result<IAudioEndpointVolume> {
    // SAFETY: as above.
    unsafe { chosen(eCapture, eMultimedia)?.Activate(CLSCTX_ALL, None) }
}

fn id_of(device: &IMMDevice) -> windows::core::Result<String> {
    // SAFETY: the text is Windows' own, copied and then given back to it.
    unsafe {
        let text = device.GetId()?;
        let id = text.to_string().unwrap_or_default();
        CoTaskMemFree(Some(text.0.cast()));
        Ok(id)
    }
}

/// "Speakers (Realtek Audio)": the name Windows shows for it.
const NAME: PROPERTYKEY = PROPERTYKEY {
    fmtid: GUID::from_u128(0xa45c254e_df1c_4efd_8020_67d146a850e0),
    pid: 14,
};

/// The speakers or microphones that are plugged in, and which is in use.
fn devices(kind: &str) -> Result<Vec<Value>, String> {
    let flow = if kind == "in" { eCapture } else { eRender };
    let now = chosen(flow, eMultimedia).and_then(|d| id_of(&d)).unwrap_or_default();
    let talk = chosen(flow, eCommunications)
        .and_then(|d| id_of(&d))
        .unwrap_or_default();
    let mut out = Vec::new();
    // SAFETY: plain COM calls; each result is checked before it is used.
    unsafe {
        let all: IMMDeviceEnumerator = CoCreateInstance(&MMDeviceEnumerator, None, CLSCTX_ALL).map_err(why)?;
        let all = all.EnumAudioEndpoints(flow, DEVICE_STATE_ACTIVE).map_err(why)?;
        for i in 0..all.GetCount().map_err(why)? {
            let Ok(device) = all.Item(i) else { continue };
            let Ok(id) = id_of(&device) else { continue };
            let name = device
                .OpenPropertyStore(STGM_READ)
                .and_then(|s| s.GetValue(&NAME))
                .map(|v| v.to_string())
                .unwrap_or_default();
            out.push(json!({"id": id, "name": name, "default": id == now, "calls": id == talk}));
        }
    }
    Ok(out)
}

/// What Windows' own sound settings call to choose a device. It has no public
/// name; every tool that switches the sound uses it, unchanged since Windows 7.
const POLICY: GUID = GUID::from_u128(0x870af99c_171d_4f9e_af0d_e63df40c2bc9);
const POLICY_CONFIG: GUID = GUID::from_u128(0xf8679f50_850a_41cf_9c72_430f290290c8);
const SET_DEFAULT_ENDPOINT: usize = 13; // 3 of every COM object, then the 11th of its own

fn choose(id: &str, role: ERole) -> windows::core::Result<()> {
    let wide: Vec<u16> = id.encode_utf16().chain([0]).collect();
    // SAFETY: the interface is asked for by its id and released by `it`; the
    // place of the function in it is fixed by that id.
    unsafe {
        let any: IUnknown = CoCreateInstance(&POLICY, None, CLSCTX_ALL)?;
        let mut found = std::ptr::null_mut();
        any.query(&POLICY_CONFIG, &mut found).ok()?;
        let it = IUnknown::from_raw(found);
        let table = *(it.as_raw() as *const *const usize);
        let set: unsafe extern "system" fn(*mut std::ffi::c_void, PCWSTR, ERole) -> HRESULT =
            std::mem::transmute(*table.add(SET_DEFAULT_ENDPOINT));
        set(it.as_raw(), PCWSTR(wide.as_ptr()), role).ok()
    }
}

/// Every program's sound goes to (or comes from) this device: only one that
/// `devices` lists, for music and for calls.
fn use_device(kind: &str, id: &str) -> Result<Value, String> {
    let is = |d: &Value| d["id"].as_str() == Some(id);
    let before = devices(kind)?;
    let one = before.iter().find(|d| is(d)).ok_or("no_device")?;
    if one["default"] == true && one["calls"] == true {
        return Ok(json!({"already": true, "name": one["name"]}));
    }
    for role in [eConsole, eMultimedia, eCommunications] {
        choose(id, role).map_err(why)?;
    }
    let after = devices(kind)?;
    match after.iter().find(|d| is(d)) {
        Some(d) if d["default"] == true => Ok(json!({"name": d["name"]})),
        _ => Err("not_confirmed".into()),
    }
}

fn speakers() -> windows::core::Result<IAudioEndpointVolume> {
    // SAFETY: as above.
    unsafe { output()?.Activate(CLSCTX_ALL, None) }
}

/// One program's own line in Windows' volume mixer.
struct Line {
    program: String,
    active: bool,
    volume: ISimpleAudioVolume,
}

fn mixer() -> windows::core::Result<Vec<Line>> {
    let mut out = Vec::new();
    // SAFETY: plain COM calls; each result is checked before it is used.
    unsafe {
        let manager: IAudioSessionManager2 = output()?.Activate(CLSCTX_ALL, None)?;
        let all = manager.GetSessionEnumerator()?;
        for i in 0..all.GetCount()? {
            let Ok(one) = all.GetSession(i) else { continue };
            let (Ok(control), Ok(volume)) = (one.cast::<IAudioSessionControl2>(), one.cast::<ISimpleAudioVolume>())
            else {
                continue;
            };
            let program = control
                .GetProcessId()
                .ok()
                .and_then(super::probe::image_path)
                .and_then(|p| Some(std::path::Path::new(&p).file_stem()?.to_string_lossy().to_lowercase()));
            if let Some(program) = program {
                out.push(Line {
                    program,
                    active: one.GetState().is_ok_and(|s| s == AudioSessionStateActive),
                    volume,
                });
            }
        }
    }
    Ok(out)
}

/// The volume of one program: `programs` are its process names, "discord" or
/// "msedge|msedgewebview2"; "*" lists all of them. A program that has made no
/// sound yet has no line there.
fn sound(programs: &str, what: &str) -> Result<Value, String> {
    let wanted: Vec<String> = programs.split('|').map(str::to_lowercase).collect();
    let lines = mixer().map_err(|_| "no_speakers")?;
    let mine: Vec<&Line> = lines
        .iter()
        .filter(|l| programs == "*" || wanted.contains(&l.program))
        .collect();
    if programs != "*" && mine.is_empty() {
        return Err("no_sound".into());
    }
    if programs == "*" && what != "state" {
        return Err("unknown_request".into());
    }
    let mut shown = Vec::new();
    // SAFETY: plain COM calls.
    unsafe {
        for l in &mine {
            let now = l.volume.GetMasterVolume().map_err(why)? * 100.0;
            match what {
                "state" => {}
                "mute" | "unmute" => l.volume.SetMute(what == "mute", std::ptr::null()).map_err(why)?,
                _ => {
                    let goal = level(what, now).ok_or("unknown_request")?;
                    l.volume.SetMasterVolume(goal / 100.0, std::ptr::null()).map_err(why)?;
                    // "Discord at 30" is said by someone who wants to hear it.
                    if goal > now || goal > 0.0 && !what.starts_with(['+', '-']) {
                        l.volume.SetMute(false, std::ptr::null()).map_err(why)?;
                    }
                }
            }
            shown.push(json!({
                "program": l.program,
                "active": l.active,
                "level": (l.volume.GetMasterVolume().map_err(why)? * 100.0).round(),
                "muted": l.volume.GetMute().map_err(why)?.as_bool(),
            }));
        }
    }
    Ok(json!({"lines": shown}))
}

/// The level to set for `what` from `now` (percent): a number is a level,
/// `+10` and `-10` are steps.
pub fn level(what: &str, now: f32) -> Option<f32> {
    let n: f32 = what.trim_start_matches('+').parse().ok()?;
    let goal = if what.starts_with(['+', '-']) { now + n } else { n };
    n.is_finite().then_some(goal.clamp(0.0, 100.0))
}

fn volume(out: &IAudioEndpointVolume, what: &str) -> Result<Value, String> {
    // SAFETY: plain COM calls.
    unsafe {
        let now = out.GetMasterVolumeLevelScalar().map_err(why)? * 100.0;
        match what {
            "state" => {}
            "mute" | "unmute" => out.SetMute(what == "mute", std::ptr::null()).map_err(why)?,
            _ => {
                let goal = level(what, now).ok_or("unknown_request")?;
                out.SetMasterVolumeLevelScalar(goal / 100.0, std::ptr::null())
                    .map_err(why)?;
                // Louder is asked for by someone who wants to hear it.
                if goal > now {
                    out.SetMute(false, std::ptr::null()).map_err(why)?;
                }
            }
        }
        Ok(json!({
            "level": (out.GetMasterVolumeLevelScalar().map_err(why)? * 100.0).round(),
            "muted": out.GetMute().map_err(why)?.as_bool(),
        }))
    }
}

/// The ordinary windows, front to back: no bar, no overlay, not Freefall's.
fn windows_in_order() -> Vec<HWND> {
    unsafe extern "system" fn each(hwnd: HWND, out: LPARAM) -> BOOL {
        let found = unsafe { &mut *(out.0 as *mut Vec<HWND>) };
        found.push(hwnd);
        true.into()
    }
    let mut all: Vec<HWND> = Vec::new();
    let _ = unsafe { EnumWindows(Some(each), LPARAM(&raw mut all as isize)) };
    all.retain(|h| unsafe {
        let style = GetWindowLongPtrW(*h, GWL_EXSTYLE) as u32;
        let mut cloaked = 0u32;
        let _ = DwmGetWindowAttribute(*h, DWMWA_CLOAKED, (&raw mut cloaked).cast(), 4);
        let mut class = [0u16; 64];
        let n = GetClassNameW(*h, &mut class) as usize;
        let class = String::from_utf16_lossy(&class[..n.min(class.len())]);
        IsWindowVisible(*h).as_bool()
            && GetWindowTextLengthW(*h) > 0
            && cloaked == 0
            && style & (WS_EX_TOOLWINDOW.0 | WS_EX_NOACTIVATE.0) == 0
            && !matches!(class.as_str(), "Progman" | "WorkerW" | "Shell_TrayWnd")
            && !ours(*h)
    });
    all
}

fn ours(hwnd: HWND) -> bool {
    let name = program_of(hwnd).to_lowercase();
    ["apollo", "freefall", "zebar", "glazewm"]
        .iter()
        .any(|own| name.starts_with(own))
}

/// "brave" for a window of brave.exe. "" when Windows does not say.
fn program_of(hwnd: HWND) -> String {
    let mut pid = 0u32;
    unsafe { GetWindowThreadProcessId(hwnd, Some(&mut pid)) };
    super::probe::image_path(pid)
        .and_then(|p| {
            std::path::Path::new(&p)
                .file_stem()
                .map(|s| s.to_string_lossy().into_owned())
        })
        .unwrap_or_default()
}

fn window(what: &str) -> Result<Value, String> {
    let all = windows_in_order();
    let shown = |h: &HWND| !unsafe { IsIconic(*h) }.as_bool();
    let wait = |done: &dyn Fn() -> bool| {
        let until = Instant::now() + Duration::from_millis(1500);
        while !done() {
            if Instant::now() > until {
                return Err("not_confirmed".to_string());
            }
            std::thread::sleep(Duration::from_millis(30));
        }
        Ok(())
    };
    if what == "minimize-all" {
        let open: Vec<HWND> = all.into_iter().filter(shown).collect();
        for h in &open {
            let _ = unsafe { ShowWindowAsync(*h, SW_MINIMIZE) };
        }
        wait(&|| open.iter().all(|h| !shown(h)))?;
        return Ok(json!({"count": open.len()}));
    }
    let front = all.iter().find(|h| shown(h)).copied().ok_or("no_window")?;
    let app = program_of(front);
    let zoomed = || unsafe { IsZoomed(front) }.as_bool();
    let (how, done): (_, Box<dyn Fn() -> bool>) = match what {
        "minimize" => (SW_MINIMIZE, Box::new(|| !shown(&front))),
        "maximize" => (SW_MAXIMIZE, Box::new(zoomed)),
        "restore" => (SW_RESTORE, Box::new(|| !zoomed())),
        _ => return Err("unknown_request".into()),
    };
    if done() {
        return Ok(json!({"app": app, "already": true}));
    }
    let _ = unsafe { ShowWindowAsync(front, how) };
    wait(&*done)?;
    Ok(json!({"app": app}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_level_is_a_number_or_a_step() {
        assert_eq!(level("50", 10.0), Some(50.0));
        assert_eq!(level("+10", 95.0), Some(100.0));
        assert_eq!(level("-10", 4.0), Some(0.0));
        assert_eq!(level("250", 4.0), Some(100.0));
        for bad in ["", "loud", "nan", "+", "inf"] {
            assert_eq!(level(bad, 10.0), None, "{bad}");
        }
    }

    #[test]
    fn an_unknown_request_does_nothing_and_says_so() {
        for args in [
            &["media", "eject"][..],
            &["sound", "*", "mute"],
            &["sound", "no such program at all", "mute"],
            &["window", "close"],
            &["power", "off"],
            &[],
        ] {
            let answer: Value = serde_json::from_str(&run(args)).unwrap();
            assert_eq!(answer["ok"], json!(false), "{args:?} {answer}");
        }
    }
}
