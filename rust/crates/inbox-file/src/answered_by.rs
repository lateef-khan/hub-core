/// Who answers the people who write in an inbox: the third column of the inbox file.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum AnsweredBy {
    /// Only staff; no feature of the program writes there.
    Staff,
    /// The phone writes its calls there, and the call log copies the calls there.
    Phone,
    /// The chat feature answers there with this Open WebUI model, or with the agent of the Hub's
    /// AgentOS that `agno:<agent>` names.
    Chat { model: String },
}
