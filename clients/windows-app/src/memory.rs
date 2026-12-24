//! A small local memory of the user's recent requests and stated preferences,
//! as in the macOS app (`MemoryStore`). Kept only in
//! `%APPDATA%\Apollo\memory.json`, under the user's own profile. It leaves
//! the PC only inside the planner prompt sent to the model the user chose
//! (`memory.set`). Viewable and clearable on the Skills page.
//!
//! Unlike the Mac app, each request also keeps how it ended (done or
//! stopped), so the model can see what did not work last time.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

pub const MAX_TASKS: usize = 12;
pub const MAX_PREFERENCES: usize = 24;
pub const MAX_ENTRY_CHARS: usize = 200;
/// Well under the brain's 2000-character limit for `memory.set`.
pub const MAX_CONTEXT_CHARS: usize = 1500;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Entry {
    pub text: String,
    /// Seconds since 1970.
    pub at: u64,
    /// `done` or `stopped` once the request ended; tasks only.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub outcome: Option<String>,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Memory {
    pub version: u32,
    pub tasks: Vec<Entry>,
    pub preferences: Vec<Entry>,
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

impl Memory {
    pub fn path() -> Option<PathBuf> {
        let base = std::env::var_os("APPDATA").map(PathBuf::from)?;
        Some(crate::moved::folder(&base).join("memory.json"))
    }

    pub fn load() -> Memory {
        Self::path()
            .and_then(|p| std::fs::read_to_string(p).ok())
            .and_then(|t| serde_json::from_str(&t).ok())
            .unwrap_or_default()
    }

    pub fn save(&self) -> Result<(), String> {
        let path = Self::path().ok_or("no APPDATA folder")?;
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
        }
        let tmp = path.with_extension("json.tmp");
        let text = serde_json::to_string_pretty(&Memory {
            version: 1,
            ..self.clone()
        })
        .map_err(|e| e.to_string())?;
        std::fs::write(&tmp, text).map_err(|e| e.to_string())?;
        std::fs::rename(&tmp, &path).map_err(|e| e.to_string())
    }

    pub fn clear() -> Result<(), String> {
        match Self::path() {
            Some(p) if p.exists() => std::fs::remove_file(p).map_err(|e| e.to_string()),
            _ => Ok(()),
        }
    }

    pub fn is_empty(&self) -> bool {
        self.tasks.is_empty() && self.preferences.is_empty()
    }

    /// Record a request the user made, plus the preference it states, if any.
    pub fn record(&mut self, task: &str) {
        // Corrections belong only to the review queue. Don't leak a pending
        // or rejected draft through preference extraction or follow-up recall.
        let lower = task.to_lowercase();
        if [
            "remember this for ",
            "remember that for ",
            "remember for ",
            "lesson for ",
            "correction for ",
        ]
        .iter()
        .any(|pattern| lower.contains(pattern))
        {
            return;
        }
        let Some(t) = clean(task) else { return };
        self.tasks.retain(|e| !e.text.eq_ignore_ascii_case(&t));
        self.tasks.insert(
            0,
            Entry {
                text: t,
                at: now(),
                outcome: None,
            },
        );
        self.tasks.truncate(MAX_TASKS);
        if let Some(p) = stated_preference(task) {
            self.prefer(&p);
        }
    }

    /// Something to know about the user, from now on.
    pub fn prefer(&mut self, fact: &str) {
        let Some(p) = clean(fact) else { return };
        let same = |a: &str, b: &str| {
            a.trim_end_matches(['.', '!'])
                .eq_ignore_ascii_case(b.trim_end_matches(['.', '!']))
        };
        self.preferences.retain(|e| !same(&e.text, &p));
        self.preferences.insert(
            0,
            Entry {
                text: p,
                at: now(),
                outcome: None,
            },
        );
        self.preferences.truncate(MAX_PREFERENCES);
    }

    /// How the newest request ended.
    pub fn finish(&mut self, done: bool) {
        if let Some(e) = self.tasks.first_mut()
            && e.outcome.is_none()
        {
            e.outcome = Some(if done { "done" } else { "stopped" }.into());
        }
    }

    pub fn forget_preference(&mut self, i: usize) {
        if i < self.preferences.len() {
            self.preferences.remove(i);
        }
    }

    /// "This is the wrong name, forget it": the fact with these words.
    pub fn forget(&mut self, fact: &str) {
        let plain = |s: &str| {
            s.chars()
                .filter(|c| c.is_alphanumeric())
                .flat_map(char::to_lowercase)
                .collect::<String>()
        };
        let gone = plain(fact);
        self.preferences.retain(|e| plain(&e.text) != gone);
    }

    /// The short context the planner gets ("" when empty).
    pub fn context(&self) -> String {
        let mut lines = Vec::new();
        if !self.preferences.is_empty() {
            let p: Vec<&str> = self.preferences.iter().map(|e| e.text.as_str()).collect();
            lines.push(format!("Stated preferences: {}", p.join(" | ")));
        }
        if !self.tasks.is_empty() {
            let t: Vec<String> = self
                .tasks
                .iter()
                .map(|e| match &e.outcome {
                    Some(o) => format!("{} ({o})", e.text),
                    None => e.text.clone(),
                })
                .collect();
            lines.push(format!("Recent requests (newest first): {}", t.join(" | ")));
        }
        lines.join("\n").chars().take(MAX_CONTEXT_CHARS).collect()
    }
}

/// "Remember that I use Arc", "I prefer dark mode", "always reply in French",
/// and "remember" later in a sentence: "...but what I want you to remember is
/// that you should focus on Blender first" (user report: that was lost).
pub fn stated_preference(text: &str) -> Option<String> {
    let t = text.trim();
    let lower = t.to_lowercase();
    // "You should remember what I just said" names no fact: the brain knows
    // which one is meant and says so. "Do you remember…" is a question.
    if [
        "remember what i",
        "remember when",
        "you remember",
        "remember everything",
        "i remember",
        "remember this",
        "remember these",
    ]
    .iter()
    .any(|w| lower.contains(w))
        && !lower.contains("you to remember")
        && !lower.contains("remember this:")
        && !lower.contains("should remember that")
    {
        return None;
    }
    for p in ["remember that ", "remember: ", "remember "] {
        if lower.starts_with(p) {
            return Some(t[p.len()..].to_string());
        }
    }
    // Later in the sentence: what follows "remember (is) (that)". ASCII
    // lowercase keeps byte offsets the same as in the original text.
    let ascii = t.to_ascii_lowercase();
    if let Some(i) = ascii.find(" remember") {
        let rest = &t[i + " remember".len()..];
        let rest = rest.trim_start_matches([' ', ',', ':']);
        let rest = ["is that ", "that ", "is ", "this: ", "this "]
            .iter()
            .find_map(|p| {
                rest.get(..p.len())
                    .filter(|s| s.eq_ignore_ascii_case(p))
                    .map(|_| &rest[p.len()..])
            })
            .unwrap_or(rest)
            .trim();
        if rest.split_whitespace().count() >= 3 {
            return Some(rest.to_string());
        }
    }
    let starts = [
        "i prefer ",
        "i always ",
        "i never ",
        "i like ",
        "i use ",
        "call me ",
        "i live in ",
        "i play ",
        "i study ",
        "i speak ",
        "i'm learning ",
        "i am learning ",
        "i work ",
        "i'm called ",
        "my favorite ",
        "my favourite ",
        "my browser is ",
        "my email is ",
        "je m'appelle ",
        "je préfère ",
        "j'utilise ",
        "always ",
        "never ",
        "my name is ",
    ];
    starts.iter().any(|p| lower.starts_with(p)).then(|| t.to_string())
}

/// One line, capped, with anything that looks like a key or password dropped.
pub fn clean(text: &str) -> Option<String> {
    let lower = text.to_lowercase();
    if ["password", "passcode", "api key", "secret", "token"]
        .iter()
        .any(|w| lower.contains(w))
    {
        return None;
    }
    let t: Vec<&str> = text.split_whitespace().filter(|w| !looks_secret(w)).collect();
    let t = t.join(" ");
    if t.is_empty() {
        return None;
    }
    Some(t.chars().take(MAX_ENTRY_CHARS).collect())
}

fn looks_secret(word: &str) -> bool {
    let core = word.trim_matches(|c: char| c.is_ascii_punctuation());
    core.chars().count() >= 20
        && core.chars().all(|c| c.is_ascii_alphanumeric() || "-_./+=".contains(c))
        && core.chars().any(|c| c.is_ascii_digit())
        && core.chars().any(|c| c.is_ascii_alphabetic())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn facts_are_kept_and_talk_about_remembering_is_not() {
        for (said, fact) in [
            ("My name is Alex.", Some("My name is Alex.")),
            ("I live in Lyon", Some("I live in Lyon")),
            ("Remember that I use Brave", Some("I use Brave")),
            ("Okay, you should remember what I just said before.", None),
            ("Do you remember what I told you?", None),
            ("Remember these windows as work", None),
        ] {
            assert_eq!(stated_preference(said).as_deref(), fact, "{said}");
        }
        let mut m = Memory::default();
        m.prefer("I use Brave");
        m.prefer("i use brave.");
        assert_eq!(m.preferences.len(), 1);
        m.prefer("my password is hunter2");
        assert_eq!(m.preferences.len(), 1);
    }

    #[test]
    fn a_wrong_fact_is_forgotten_and_the_others_stay() {
        let mut m = Memory::default();
        m.prefer("My name is Sam.");
        m.prefer("my editor is Notepad++");
        m.forget("my name is sam");
        assert_eq!(m.preferences.len(), 1);
        assert_eq!(m.preferences[0].text, "my editor is Notepad++");
        m.forget("nothing like that");
        assert_eq!(m.preferences.len(), 1);
    }

    #[test]
    fn requests_and_preferences_are_kept_newest_first_with_outcomes() {
        let mut m = Memory::default();
        m.record("Open blender");
        m.finish(true);
        m.record("Put blender in Alt+5");
        m.finish(false);
        m.record("Remember that my window manager is GlazeWM");
        assert_eq!(m.tasks[0].text, "Remember that my window manager is GlazeWM");
        assert_eq!(m.preferences[0].text, "my window manager is GlazeWM");
        let ctx = m.context();
        assert!(ctx.starts_with("Stated preferences: my window manager is GlazeWM\n"));
        assert!(ctx.contains("Put blender in Alt+5 (stopped) | Open blender (done)"));
        // The same request again moves to the top instead of repeating.
        m.record("open blender");
        assert_eq!(
            m.tasks
                .iter()
                .filter(|e| e.text.eq_ignore_ascii_case("open blender"))
                .count(),
            1
        );
    }

    #[test]
    fn remember_later_in_a_sentence_is_kept_too() {
        // The user's words, as transcribed.
        let said = "Okay, so close Blender, then go on Alt + 5, then reopen Blender. But what I want you to \
                    remember is that you should focus on Blender and then click on Shift + Alt + 5.";
        assert_eq!(
            stated_preference(said).as_deref(),
            Some("you should focus on Blender and then click on Shift + Alt + 5.")
        );
        assert_eq!(
            stated_preference("Please remember: my files are in D:\\Work").as_deref(),
            Some("my files are in D:\\Work")
        );
        // Too short to mean anything, or no "remember" at all.
        assert_eq!(stated_preference("do you remember it"), None);
        assert_eq!(stated_preference("open blender"), None);
    }

    #[test]
    fn pending_lessons_do_not_become_preferences() {
        let mut memory = Memory::default();
        memory.record("Okay, remember this for Blender: choose a sphere");
        assert!(memory.is_empty());
    }

    #[test]
    fn secrets_never_enter_memory() {
        let mut m = Memory::default();
        m.record("type my password hunter2 into the login");
        m.record("use key sk-abcdef1234567890ABCDEF in the settings");
        assert_eq!(m.tasks.len(), 1);
        assert_eq!(m.tasks[0].text, "use key in the settings");
        assert!(clean("my api key is x").is_none());
    }

    #[test]
    fn it_stays_short() {
        let mut m = Memory::default();
        for i in 0..40 {
            m.record(&format!("always do thing number {i} {}", "x".repeat(300)));
        }
        assert_eq!(m.tasks.len(), MAX_TASKS);
        assert_eq!(m.preferences.len(), MAX_PREFERENCES);
        assert!(m.tasks.iter().all(|e| e.text.chars().count() <= MAX_ENTRY_CHARS));
        assert!(m.context().chars().count() <= MAX_CONTEXT_CHARS);
    }

    #[test]
    fn old_and_broken_files_load_empty_or_as_they_are() {
        let m: Memory = serde_json::from_str(r#"{"tasks":[{"text":"a","at":1}]}"#).unwrap();
        assert_eq!(m.tasks[0].outcome, None);
        assert!(serde_json::from_str::<Memory>("{not json").is_err());
    }
}
