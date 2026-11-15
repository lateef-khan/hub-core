/// Where a call is put through to.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransferLine {
    /// The department that lists the extension, else `extension <number>`; the handoff note and
    /// the team use it.
    pub department: String,
    /// What is dialed: digits, `*` and `#`.
    pub extension: String,
}
