use serde::Deserialize;

/// The caller or the callee of a phone-number participant.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct CallParty {
    /// The caller-id name; a hidden caller's is `Anonymous`.
    pub name: Option<String>,
    /// The number in E.164; a hidden caller's is `Anonymous`.
    pub number: Option<String>,
}
