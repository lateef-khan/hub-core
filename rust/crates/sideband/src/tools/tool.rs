/// A phone tool of the model, with its arguments.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Tool {
    /// Whether the office is open, and its hours.
    BusinessHours,
    /// A plan for the voice.
    Plan {
        text: Option<String>,
    },
    /// Put the caller through to a department.
    TransferToStaff {
        department: Option<String>,
        summary: Option<String>,
    },
    EndCall,
    /// A tool this program does not have, by its name.
    Unknown(String),
}
