//! Model keys in Windows Credential Manager (generic credentials named
//! `Apollo:<VARIABLE>`, for this user on this PC), never in a file. The app
//! hands them to the brain it starts as environment variables, the way the
//! macOS app hands over the keys it keeps in the login Keychain.

/// The credential name for a key variable.
pub fn target(env: &str) -> String {
    format!("Apollo:{env}")
}

/// Its name up to 0.3.19. A key found there is saved under the new name, and
/// the old one is removed once the new one reads back the same.
fn former(env: &str) -> String {
    format!("Freefall:{env}")
}

#[cfg(windows)]
mod imp {
    use windows::Win32::Foundation::ERROR_NOT_FOUND;
    use windows::Win32::Security::Credentials::{
        CRED_PERSIST_LOCAL_MACHINE, CRED_TYPE_GENERIC, CREDENTIALW, CredDeleteW, CredFree, CredReadW, CredWriteW,
    };
    use windows::core::{HSTRING, PWSTR};

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain(std::iter::once(0)).collect()
    }

    pub fn save(env: &str, key: &str) -> Result<(), String> {
        write(&super::target(env), env, key)?;
        remove(&super::former(env))
    }

    pub fn load(env: &str) -> Option<String> {
        if let Some(key) = read(&super::target(env)) {
            return Some(key);
        }
        let key = read(&super::former(env))?;
        if write(&super::target(env), env, &key).is_ok() && read(&super::target(env)).as_ref() == Some(&key) {
            let _ = remove(&super::former(env));
        }
        Some(key)
    }

    pub fn delete(env: &str) -> Result<(), String> {
        remove(&super::former(env))?;
        remove(&super::target(env))
    }

    pub(super) fn write(target: &str, env: &str, key: &str) -> Result<(), String> {
        let mut name = wide(target);
        let mut user = wide(env);
        let mut blob = key.as_bytes().to_vec();
        let cred = CREDENTIALW {
            Type: CRED_TYPE_GENERIC,
            TargetName: PWSTR(name.as_mut_ptr()),
            UserName: PWSTR(user.as_mut_ptr()),
            CredentialBlobSize: blob.len() as u32,
            CredentialBlob: blob.as_mut_ptr(),
            Persist: CRED_PERSIST_LOCAL_MACHINE,
            ..Default::default()
        };
        // SAFETY: every pointer in `cred` outlives the call.
        unsafe { CredWriteW(&cred, 0) }.map_err(|e| format!("cannot save the key in Credential Manager: {e}"))
    }

    pub(super) fn read(target: &str) -> Option<String> {
        let mut out: *mut CREDENTIALW = std::ptr::null_mut();
        // SAFETY: CredReadW fills `out` on success; it is freed with CredFree.
        unsafe {
            CredReadW(&HSTRING::from(target), CRED_TYPE_GENERIC, None, &mut out).ok()?;
            let cred = &*out;
            let bytes = std::slice::from_raw_parts(cred.CredentialBlob, cred.CredentialBlobSize as usize).to_vec();
            CredFree(out as *const _);
            String::from_utf8(bytes).ok().filter(|k| !k.is_empty())
        }
    }

    fn remove(target: &str) -> Result<(), String> {
        // SAFETY: plain call with an owned string.
        match unsafe { CredDeleteW(&HSTRING::from(target), CRED_TYPE_GENERIC, None) } {
            Ok(()) => Ok(()),
            Err(e) if e.code() == ERROR_NOT_FOUND.to_hresult() => Ok(()),
            Err(e) => Err(format!("cannot remove the key: {e}")),
        }
    }
}

#[cfg(not(windows))]
mod imp {
    pub fn save(_: &str, _: &str) -> Result<(), String> {
        Err("Credential Manager is on Windows only".into())
    }
    pub fn load(_: &str) -> Option<String> {
        None
    }
    pub fn delete(_: &str) -> Result<(), String> {
        Ok(())
    }
}

pub use imp::{delete, load, save};

#[cfg(test)]
mod tests {
    #[test]
    fn credentials_are_named_for_the_app() {
        assert_eq!(super::target("OPENAI_API_KEY"), "Apollo:OPENAI_API_KEY");
    }

    /// With a made-up variable, removed at the end: no real key is read.
    #[cfg(windows)]
    #[test]
    fn a_key_kept_under_the_old_name_is_found_and_moved() {
        let env = format!("APOLLO_TEST_{}", std::process::id());
        super::imp::write(&super::former(&env), &env, "not-a-key").unwrap();
        assert_eq!(super::load(&env).as_deref(), Some("not-a-key"));
        assert_eq!(super::imp::read(&super::former(&env)), None);
        assert_eq!(super::load(&env).as_deref(), Some("not-a-key"));
        super::delete(&env).unwrap();
        assert_eq!(super::load(&env), None);
    }
}
