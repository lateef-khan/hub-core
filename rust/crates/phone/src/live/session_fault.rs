use std::fmt;

use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

/// The `error` of a live session's `error` event. Every part may be missing, and a part that is
/// not text is read as missing, so an odd fault is still told.
#[serde_as]
#[derive(Debug, Clone, Default, PartialEq, Eq, Deserialize)]
pub struct SessionFault {
    #[serde(rename = "type", default)]
    #[serde_as(as = "DefaultOnError")]
    pub kind: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    pub code: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    pub message: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    pub param: Option<String>,
    /// The program's event that caused the fault, as the live session names it.
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    pub client_event_id: Option<String>,
    /// The same, as the older realtime API names it.
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    pub event_id: Option<String>,
}

impl SessionFault {
    /// The program's event that caused the fault.
    pub fn cause(&self) -> Option<&str> {
        self.client_event_id.as_deref().or(self.event_id.as_deref())
    }
}

impl fmt::Display for SessionFault {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.message.as_deref().unwrap_or("no message"))?;
        let parts: Vec<String> = [
            ("type", &self.kind),
            ("code", &self.code),
            ("param", &self.param),
            ("event", &self.cause().map(str::to_owned)),
        ]
        .into_iter()
        .filter_map(|(name, value)| value.as_ref().map(|value| format!("{name} {value}")))
        .collect();
        if !parts.is_empty() {
            write!(f, " ({})", parts.join(", "))?;
        }
        Ok(())
    }
}
