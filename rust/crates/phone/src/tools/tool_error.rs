/// Why a tool could not run. The model reads the text, so it says what went wrong.
#[derive(Debug, thiserror::Error)]
pub enum ToolError {
    #[error("the call has ended")]
    CallEnded,
    #[error("this session is not a call")]
    NotACall,
    #[error("{0} is missing")]
    MissingArgument(&'static str),
    #[error(
        "the plan has {0} characters; a plan holds at most {limit}, so send a shorter one",
        limit = super::utils::plan_text::PLAN_LIMIT
    )]
    PlanTooLong(usize),
    #[error("could not read the extensions of the phone system: {0}")]
    PhoneSystem(String),
    #[error(transparent)]
    Assistant(#[from] crate::assistant::AssistantError),
    #[error(transparent)]
    Chatwoot(#[from] chatwoot::Error),
    #[error(transparent)]
    Json(#[from] serde_json::Error),
}
