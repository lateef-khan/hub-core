use std::time::Instant;

use agno::models::Session;

use super::SeedLine;

/// A conversation's open session in Agno.
#[derive(Debug, Clone)]
pub(super) struct AgnoSession {
    pub(super) session: Session,
    /// What was said before the session opened, told with its first question.
    pub(super) seed: Vec<SeedLine>,
    pub(super) used: Instant,
}
