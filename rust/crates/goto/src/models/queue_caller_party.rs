use serde::Deserialize;

/// The caller of a queue visit. The caller-id name is not read.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct QueueCallerParty {
    /// In E.164, or an extension.
    pub number: Option<String>,
}
