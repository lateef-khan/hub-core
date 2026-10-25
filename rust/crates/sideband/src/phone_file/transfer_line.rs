/// Where a call is put through to.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransferLine {
    /// The department as the phone file spells it; the handoff note and the team use it.
    pub department: String,
    /// What is dialed: digits, `*` and `#`.
    pub extension: String,
}
