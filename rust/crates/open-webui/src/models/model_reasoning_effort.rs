/// What a model spec does with the model's reasoning effort (`params.reasoning_effort`).
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub enum ModelReasoningEffort {
    /// Leaves the saved effort as it is.
    #[default]
    Keep,
    /// Makes this the model's effort, such as `low`.
    Set(String),
    /// Removes the saved effort, so Open WebUI's default applies.
    Clear,
}
