use super::ApiType;

/// What a model spec does with the model's reasoning effort.
///
/// Open WebUI sends the effort on to the provider in the form that the model's AI connection
/// takes: `reasoning_effort` for chat completions and `reasoning: {effort}` for responses. The
/// provider refuses the other form.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub enum ModelReasoningEffort {
    /// Leaves the saved effort as it is.
    #[default]
    Keep,
    /// Makes this the model's effort, such as `low`, in the form `api_type` takes. The saved
    /// effort of the other form is removed.
    Set { effort: String, api_type: ApiType },
    /// Removes the saved effort, so the provider's default applies.
    Clear,
}
