/// What a model spec does with the model's terminal (`meta.terminalId`), the terminal Open WebUI
/// picks for a chat with the model.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub enum ModelTerminal {
    /// Leaves the saved terminal as it is.
    #[default]
    Keep,
    /// Makes this connection id the model's terminal.
    Use(String),
    /// Removes the model's terminal when it is this connection id. Another one, such as a terminal
    /// a person chose in the model editor, stays.
    Drop(String),
}
