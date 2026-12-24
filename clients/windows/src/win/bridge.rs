//! Session-scoped Brave bridge. Credentials never go in settings, logs or command arguments.
use super::probe;
use freefall_client_core::privacy::TargetBinding;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{Ipv4Addr, TcpStream};
use std::sync::Mutex;
use std::time::Duration;

#[derive(Clone)]
pub struct Pair {
    pub pid: u32,
    port: u16,
    key: String,
}

static DESKTOP: Mutex<Option<Pair>> = Mutex::new(None);
// A session already in flight must never fall back to posted keys or UIA
// when the user revokes the browser connection.
static REVOKED: Mutex<Vec<TargetBinding>> = Mutex::new(Vec::new());

pub fn restricted(binding: TargetBinding) -> Result<bool, String> {
    if current()?.is_some_and(|p| p.pid == binding.pid) {
        return Ok(true);
    }
    if REVOKED.lock().map_err(|_| "pairing unavailable")?.contains(&binding) {
        return Err("browser_not_paired".into());
    }
    Ok(false)
}

pub fn desktop(pair: Option<Pair>) -> Result<(), String> {
    let mut slot = DESKTOP.lock().map_err(|_| "pairing unavailable")?;
    if let Some(old) = slot.take()
        && let Some(start_time) = probe::start_time(old.pid)
    {
        let mut revoked = REVOKED.lock().map_err(|_| "pairing unavailable")?;
        revoked.retain(|b| probe::start_time(b.pid) == Some(b.start_time));
        revoked.push(TargetBinding {
            pid: old.pid,
            start_time,
        });
    }
    *slot = pair;
    Ok(())
}

impl Pair {
    pub fn new(pid: u32, port: u16, key: String) -> Result<Self, String> {
        if pid == 0 || port == 0 || key.len() != 64 || !key.bytes().all(|b| b.is_ascii_hexdigit()) {
            return Err("invalid pairing".into());
        }
        Ok(Self { pid, port, key })
    }
}

pub fn current() -> Result<Option<Pair>, String> {
    if let Some(pair) = DESKTOP.lock().map_err(|_| "pairing unavailable")?.clone() {
        return Ok(Some(pair));
    }
    if std::env::var_os("FREEFALL_PAIR_PORT").is_none() {
        return Ok(None);
    }
    let get = |key| std::env::var(key).map_err(|_| "browser_not_paired");
    Pair::new(
        get("FREEFALL_PAIR_PID")?.parse().map_err(|_| "browser_not_paired")?,
        get("FREEFALL_PAIR_PORT")?.parse().map_err(|_| "browser_not_paired")?,
        get("FREEFALL_PAIR_KEY")?,
    )
    .map(Some)
}

pub fn control(binding: TargetBinding, label: &str, text: Option<&str>) -> Result<&'static str, String> {
    fn encode(s: &str) -> String {
        s.bytes().map(|b| format!("{b:02x}")).collect()
    }
    if label.trim().is_empty() || label.len() > 512 || text.is_some_and(|s| s.len() > 4096) {
        return Err("unsupported_browser_control".into());
    }
    let kind = if text.is_some() { "fill" } else { "press" };
    let request = format!("{kind}\t{}\t{}", encode(label), encode(text.unwrap_or("")));
    if !exchange(&request, binding)? {
        return Err("browser_control_unverified".into());
    }
    Ok(if text.is_some() {
        "ax-value-verified"
    } else {
        "ax-press"
    })
}

pub fn exchange(request: &str, binding: TargetBinding) -> Result<bool, String> {
    let Pair { pid, port, key } = current()?.ok_or("browser_not_paired")?;
    if pid != binding.pid || request.contains(['\r', '\n']) {
        return Err("off_target_app".into());
    }
    let timeout = Duration::from_secs(2);
    let mut stream =
        TcpStream::connect_timeout(&(Ipv4Addr::LOCALHOST, port).into(), timeout).map_err(|_| "browser_not_paired")?;
    stream
        .set_read_timeout(Some(timeout))
        .map_err(|_| "browser_not_paired")?;
    stream
        .set_write_timeout(Some(timeout))
        .map_err(|_| "browser_not_paired")?;
    writeln!(stream, "{}", &key[..32]).map_err(|_| "browser_not_paired")?;
    let mut response = String::new();
    BufReader::new(&stream)
        .take(128)
        .read_line(&mut response)
        .map_err(|_| "browser_not_paired")?;
    if response != format!("{} {} {}\n", &key[32..], binding.pid, binding.start_time)
        || probe::start_time(binding.pid) != Some(binding.start_time)
    {
        return Err("off_target_app".into());
    }
    stream
        .set_read_timeout(Some(Duration::from_secs(12)))
        .map_err(|_| "browser_not_paired")?;
    writeln!(stream, "{request}").map_err(|_| "navigation_unverified")?;
    let mut receipt = [0];
    stream.read_exact(&mut receipt).map_err(|_| "navigation_unverified")?;
    Ok(&receipt == b"1")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pairing_rejects_empty_or_malformed_credentials() {
        assert!(Pair::new(10, 0, "a".repeat(64)).is_err());
        assert!(Pair::new(0, 8000, "a".repeat(64)).is_err());
        assert!(Pair::new(10, 8000, "a".repeat(63)).is_err());
        assert!(Pair::new(10, 8000, "z".repeat(64)).is_err());
    }

    #[test]
    fn ending_a_session_blocks_in_flight_fallback() {
        let pid = std::process::id();
        let binding = TargetBinding {
            pid,
            start_time: probe::start_time(pid).unwrap(),
        };
        desktop(Some(Pair::new(pid, 8000, "0".repeat(64)).unwrap())).unwrap();
        assert!(restricted(binding).unwrap());
        desktop(None).unwrap();
        assert_eq!(restricted(binding).unwrap_err(), "browser_not_paired");
    }
}
