//! Model-scoped Markdown profiles. Only enabled fields cross the session boundary.
use crate::settings::Settings;
use serde::{Deserialize, Serialize};
use std::{collections::BTreeMap, fs, io, path::Path};

#[cfg(any(windows, test))]
const KEYS: [&str; 4] = ["soul", "agents", "user", "memory"];

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Profile {
    pub notes: [String; 4],
    pub enabled: [bool; 4],
    pub skills: bool,
    pub recall: bool,
    pub budget: u32,
}

impl Default for Profile {
    fn default() -> Self {
        Self {
            notes: [
                include_str!("../identity/SOUL.md"),
                include_str!("../identity/AGENTS.md"),
                include_str!("../identity/USER.md"),
                include_str!("../identity/MEMORY.md"),
            ]
            .map(|s| s.trim().to_owned()),
            enabled: [true, true, false, false],
            skills: true,
            recall: true,
            budget: 32768,
        }
    }
}

pub fn key(s: &Settings) -> String {
    format!("{}\n{}", s.provider_spec(), s.base_url().unwrap_or_default())
}

type Profiles = BTreeMap<String, Profile>;
fn read(path: &Path) -> io::Result<Profiles> {
    match fs::read(path) {
        Ok(bytes) => Ok(serde_json::from_slice(&bytes)?),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(Profiles::new()),
        Err(e) => Err(e),
    }
}

fn path() -> io::Result<std::path::PathBuf> {
    Settings::path()
        .map(|p| p.with_file_name("identity.json"))
        .ok_or_else(|| io::Error::other("Apollo data folder unavailable"))
}

impl Profile {
    pub fn load(s: &Settings) -> io::Result<Self> {
        Ok(read(&path()?)?.remove(&key(s)).unwrap_or_default())
    }

    pub fn save(&self, s: &Settings) -> io::Result<()> {
        self.store(&path()?, key(s))
    }

    fn store(&self, path: &Path, id: String) -> io::Result<()> {
        let mut entries = read(path)?;
        entries.insert(id, self.clone());
        if let Some(dir) = path.parent() {
            fs::create_dir_all(dir)?;
        }
        let tmp = path.with_extension("json.tmp");
        fs::write(&tmp, serde_json::to_vec_pretty(&entries)?)?;
        fs::rename(tmp, path)
    }

    pub fn payload(&self, s: &Settings) -> serde_json::Value {
        let mut value = serde_json::json!({"model":s.provider_spec(),"budget":self.budget,"skills":self.skills});
        for (i, k) in KEYS.iter().enumerate() {
            if self.enabled[i] && (i < 2 || s.memory) && !self.notes[i].trim().is_empty() {
                value[*k] = self.notes[i].trim().into();
            }
        }
        value
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn routing_and_master_switch() {
        let mut s = Settings::default();
        let id = key(&s);
        s.model = "another".into();
        assert_ne!(id, key(&s));
        let mut p = Profile::default();
        p.notes[3] = "private fact".into();
        assert!(p.payload(&s).get("memory").is_none());
        p.enabled[3] = true;
        s.memory = true;
        assert_eq!(p.payload(&s)["memory"], "private fact");
        s.memory = false;
        assert!(p.payload(&s).get("memory").is_none());
        assert!(p.payload(&s).get("soul").is_some());
    }
}
