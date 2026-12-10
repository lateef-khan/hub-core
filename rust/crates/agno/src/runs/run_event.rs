/// What one event of a run's stream means to the caller.
#[derive(Debug, Clone, PartialEq, Eq)]
pub(crate) enum RunEvent {
    /// The run began, with Agno's id for it.
    Started(String),
    /// A tool call began, by its call id.
    ToolStarted {
        call_id: String,
        name: String,
    },
    /// The run ended well with this answer.
    Done(String),
    /// The run ended well with no answer.
    Empty,
    /// The run, or a step of the workflow, failed.
    Failed(String),
    Cancelled(String),
    Paused,
    /// Nothing the caller needs: text as it streams, a step, a nested run.
    Ignored,
}
