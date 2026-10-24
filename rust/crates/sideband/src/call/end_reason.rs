/// Why a call ended, as the end note tells staff.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EndReason {
    /// The model ended the call because the caller was done.
    AiEnded,
    /// The call was to go to staff and the phone system did not take it.
    TransferFailed,
    /// The call was put through to staff.
    Transferred,
    CallerHungUp,
    /// Nobody spoke for too long.
    WentQuiet,
    /// The session ended with no word why.
    Other,
}
