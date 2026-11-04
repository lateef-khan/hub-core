/// Where the request to put the call through to staff stands.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refer {
    NotSent,
    /// Sent, and the phone side has not answered yet.
    InFlight,
    /// The phone side took it.
    Taken,
    Failed,
}
