/// Where a call is put through to.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct TransferLine {
    /// What is dialed: digits, `*` and `#`.
    pub extension: String,
}
