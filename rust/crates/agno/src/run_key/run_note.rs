use std::time::{Duration, SystemTime, UNIX_EPOCH};

use serde::Serialize;

/// Agno's id of the Hub's AgentOS: it refuses a note for another one.
const AUDIENCE: &str = "hub-agno";

/// A run a Hub program starts for a visitor or a caller, with the agent's own rights.
const KIND: &str = "program";

/// The claims of a run note: the names of OAuth token exchange (RFC 8693), as the ERP's notes
/// use them.
#[derive(Debug, Serialize)]
pub(crate) struct RunNote<'a> {
    /// The session's user. Agno makes it the run's user.
    sub: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    act: Option<Actor<'a>>,
    kind: &'static str,
    aud: &'static str,
    scopes: Vec<String>,
    exp: u64,
}

/// The agent or workflow the note lets the program run.
#[derive(Debug, Serialize)]
struct Actor<'a> {
    sub: &'a str,
}

impl<'a> RunNote<'a> {
    /// A note of `user` for `actor`, with `scopes`, good for `lifetime` from now.
    pub(crate) fn new(
        user: &'a str,
        actor: Option<&'a str>,
        scopes: Vec<String>,
        lifetime: Duration,
    ) -> Self {
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default();
        Self {
            sub: user,
            act: actor.map(|sub| Actor { sub }),
            kind: KIND,
            aud: AUDIENCE,
            scopes,
            exp: (now + lifetime).as_secs(),
        }
    }

    /// A note with no scope that has already run out, signed only to check a key.
    pub(crate) fn probe() -> Self {
        Self {
            sub: "probe",
            act: None,
            kind: KIND,
            aud: AUDIENCE,
            scopes: Vec::new(),
            exp: 0,
        }
    }
}
