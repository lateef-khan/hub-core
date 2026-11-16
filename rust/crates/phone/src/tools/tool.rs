/// A phone tool of the model, with its arguments.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Tool {
    /// A plan for the voice.
    Plan {
        text: Option<String>,
    },
    /// Put the caller through to an extension.
    TransferToStaff {
        extension: Option<String>,
        note: Option<String>,
        team: Option<String>,
    },
    EndCall,
    /// A tool this program does not have, by its name.
    Unknown(String),
}
