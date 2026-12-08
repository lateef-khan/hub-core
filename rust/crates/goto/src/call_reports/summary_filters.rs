use crate::models::{CallerOutcome, ConversationScope};

/// What narrows GoTo's call list besides the time range. The default narrows nothing.
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct SummaryFilters {
    /// Only staff-to-staff calls, or only calls with a party outside; `None` for both.
    pub scope: Option<ConversationScope>,
    /// Only calls that ended this way for the caller; empty for every way.
    pub caller_outcomes: Vec<CallerOutcome>,
}
