use std::collections::BTreeMap;

/// What a run carries besides its message.
#[derive(Debug, Clone, Copy, Default)]
pub struct RunOptions<'a> {
    /// Hidden from the model. Agno keeps them on the run, and hands them to the agent's hooks
    /// and tools as the run's `metadata`.
    pub metadata: Option<&'a BTreeMap<String, String>>,
}
