/// One message said before a session was opened.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum SeedLine {
    /// The visitor's.
    Visitor(String),
    /// Ours or staff's.
    Team(String),
}
