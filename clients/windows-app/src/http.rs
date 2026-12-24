//! A small HTTP(S) client on Windows' own WinHTTP (the pinned `windows`
//! crate; no new dependency). Used for three things only: asking local model
//! servers (Ollama, LM Studio) what they have, checking a pasted API key with
//! its company before it is saved, and listing that account's models.
//!
//! Requests carry exactly the headers given; nothing is logged. TLS
//! certificates are checked by Windows as for any other app.

use std::time::Duration;

#[derive(Debug, Clone, PartialEq)]
pub struct Url {
    pub https: bool,
    pub host: String,
    pub port: u16,
    /// Path and query, starting with `/`.
    pub path: String,
}

/// `http(s)://host[:port][/path]`. No user name or password in the URL (a
/// key never travels in a URL), IPv6 literals in brackets.
pub fn parse(url: &str) -> Result<Url, String> {
    let (https, rest) = if let Some(r) = url.strip_prefix("https://") {
        (true, r)
    } else if let Some(r) = url.strip_prefix("http://") {
        (false, r)
    } else {
        return Err(format!("not an http or https URL: {url}"));
    };
    let (authority, path) = match rest.find('/') {
        Some(i) => (&rest[..i], &rest[i..]),
        None => (rest, "/"),
    };
    if authority.is_empty() || authority.contains('@') {
        return Err(format!("bad server in {url}"));
    }
    let (host, port) = if let Some(v6) = authority.strip_prefix('[') {
        let end = v6.find(']').ok_or_else(|| format!("bad server in {url}"))?;
        let port = v6[end + 1..].strip_prefix(':');
        (v6[..end].to_string(), port)
    } else {
        match authority.rsplit_once(':') {
            Some((h, p)) => (h.to_string(), Some(p)),
            None => (authority.to_string(), None),
        }
    };
    let port = match port {
        Some(p) => p.parse::<u16>().map_err(|_| format!("bad port in {url}"))?,
        None if https => 443,
        None => 80,
    };
    if host.is_empty() {
        return Err(format!("bad server in {url}"));
    }
    Ok(Url {
        https,
        host,
        port,
        path: path.to_string(),
    })
}

/// Whether a URL points at this computer (cleartext http is allowed only there).
pub fn is_loopback(u: &Url) -> bool {
    let h = u.host.to_ascii_lowercase();
    h == "localhost" || h == "::1" || h.starts_with("127.")
}

#[derive(Debug)]
pub struct Response {
    pub status: u16,
    pub body: Vec<u8>,
}

impl Response {
    pub fn json(&self) -> Option<serde_json::Value> {
        serde_json::from_slice(&self.body).ok()
    }
}

/// One request. `body`, when given, is sent as JSON. The reply is read up to
/// `limit` bytes.
pub fn request(
    method: &str,
    url: &str,
    headers: &[(&str, &str)],
    body: Option<&[u8]>,
    timeout: Duration,
    limit: usize,
) -> Result<Response, String> {
    let mut out = Vec::new();
    let status = stream(method, url, headers, body, timeout, |chunk| {
        out.extend_from_slice(chunk);
        out.len() < limit
    })?;
    out.truncate(limit);
    Ok(Response { status, body: out })
}

pub fn get(url: &str, headers: &[(&str, &str)], timeout: Duration) -> Result<Response, String> {
    request("GET", url, headers, None, timeout, 8 << 20)
}

/// A request whose reply is handed over chunk by chunk as it arrives (Ollama's
/// pull progress). `on_chunk` returns false to stop reading. Returns the status.
#[cfg(windows)]
pub fn stream(
    method: &str,
    url: &str,
    headers: &[(&str, &str)],
    body: Option<&[u8]>,
    timeout: Duration,
    mut on_chunk: impl FnMut(&[u8]) -> bool,
) -> Result<u16, String> {
    use std::ffi::c_void;
    use windows::Win32::Networking::WinHttp::*;
    use windows::core::{HSTRING, PCWSTR};

    struct Handle(*mut c_void);
    impl Drop for Handle {
        fn drop(&mut self) {
            if !self.0.is_null() {
                // SAFETY: a handle WinHTTP returned, closed once.
                unsafe {
                    let _ = WinHttpCloseHandle(self.0);
                }
            }
        }
    }
    let fail = |what: &str| format!("{what} failed: {}", windows::core::Error::from_thread());

    let u = parse(url)?;
    let ms = timeout.as_millis().min(i32::MAX as u128) as i32;
    // SAFETY: every pointer passed lives until the call returns; handles are
    // closed by `Handle` in reverse order.
    unsafe {
        let session = Handle(WinHttpOpen(
            &HSTRING::from("Apollo"),
            WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
            PCWSTR::null(),
            PCWSTR::null(),
            0,
        ));
        if session.0.is_null() {
            return Err(fail("WinHttpOpen"));
        }
        let _ = WinHttpSetTimeouts(session.0, ms, ms, ms, ms);
        let connect = Handle(WinHttpConnect(session.0, &HSTRING::from(u.host.as_str()), u.port, 0));
        if connect.0.is_null() {
            return Err(fail("connect"));
        }
        let flags = if u.https {
            WINHTTP_FLAG_SECURE
        } else {
            WINHTTP_OPEN_REQUEST_FLAGS(0)
        };
        let req = Handle(WinHttpOpenRequest(
            connect.0,
            &HSTRING::from(method),
            &HSTRING::from(u.path.as_str()),
            PCWSTR::null(),
            PCWSTR::null(),
            std::ptr::null(),
            flags,
        ));
        if req.0.is_null() {
            return Err(fail("request"));
        }
        let mut head: String = headers.iter().map(|(k, v)| format!("{k}: {v}\r\n")).collect();
        if body.is_some() {
            head.push_str("Content-Type: application/json\r\n");
        }
        let head: Vec<u16> = head.encode_utf16().collect();
        let (ptr, len) = match body {
            Some(b) => (Some(b.as_ptr() as *const c_void), b.len() as u32),
            None => (None, 0),
        };
        WinHttpSendRequest(req.0, (!head.is_empty()).then_some(&head[..]), ptr, len, len, 0)
            .map_err(|e| format!("could not reach {}: {}", u.host, e.message()))?;
        WinHttpReceiveResponse(req.0, std::ptr::null_mut())
            .map_err(|e| format!("no answer from {}: {}", u.host, e.message()))?;
        let mut status: u32 = 0;
        let mut size = std::mem::size_of::<u32>() as u32;
        WinHttpQueryHeaders(
            req.0,
            WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
            PCWSTR::null(),
            Some(&mut status as *mut u32 as *mut c_void),
            &mut size,
            std::ptr::null_mut(),
        )
        .map_err(|e| format!("bad reply from {}: {}", u.host, e.message()))?;
        let mut buf = vec![0u8; 16 * 1024];
        loop {
            let mut read = 0u32;
            WinHttpReadData(req.0, buf.as_mut_ptr() as *mut c_void, buf.len() as u32, &mut read)
                .map_err(|e| format!("reading from {} failed: {}", u.host, e.message()))?;
            if read == 0 || !on_chunk(&buf[..read as usize]) {
                break;
            }
        }
        Ok(status as u16)
    }
}

#[cfg(not(windows))]
pub fn stream(
    _: &str,
    url: &str,
    _: &[(&str, &str)],
    _: Option<&[u8]>,
    _: Duration,
    _: impl FnMut(&[u8]) -> bool,
) -> Result<u16, String> {
    parse(url)?;
    Err("WinHTTP is on Windows only".into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn urls_split_into_their_parts() {
        let u = parse("https://api.openai.com/v1/models").unwrap();
        assert_eq!(
            (u.https, u.host.as_str(), u.port, u.path.as_str()),
            (true, "api.openai.com", 443, "/v1/models")
        );
        let u = parse("http://127.0.0.1:11434/api/tags").unwrap();
        assert_eq!(
            (u.https, u.host.as_str(), u.port, u.path.as_str()),
            (false, "127.0.0.1", 11434, "/api/tags")
        );
        let u = parse("http://localhost:1234").unwrap();
        assert_eq!((u.port, u.path.as_str()), (1234, "/"));
        let u = parse("http://[::1]:8000/v1/models?x=1").unwrap();
        assert_eq!(
            (u.host.as_str(), u.port, u.path.as_str()),
            ("::1", 8000, "/v1/models?x=1")
        );
    }

    #[test]
    fn credentials_in_a_url_and_other_schemes_are_refused() {
        assert!(parse("https://user:pw@example.com/").is_err());
        assert!(parse("ftp://example.com/").is_err());
        assert!(parse("http://:80/").is_err());
        assert!(parse("http://host:99999/").is_err());
    }

    #[test]
    fn loopback_is_recognized() {
        assert!(is_loopback(&parse("http://localhost:1/").unwrap()));
        assert!(is_loopback(&parse("http://127.0.0.1:1/").unwrap()));
        assert!(is_loopback(&parse("http://[::1]:1/").unwrap()));
        assert!(!is_loopback(&parse("http://192.168.1.2:1/").unwrap()));
    }
}
