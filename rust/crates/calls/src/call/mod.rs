//! What one GoTo call event means to the program: which call, which way, the number outside the
//! company, and the staff lines in it.

mod call_line;
pub mod utils;

pub use call_line::CallLine;

/// What one call event says about a call.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Call {
    /// The `conversationSpaceId`, the same on every event of one call.
    pub id: String,
    /// `STARTING`, `ACTIVE` or `ENDING`.
    pub state: String,
    /// Whether staff placed the call.
    pub outbound: bool,
    /// The caller of an inbound call or the callee of an outbound one, in E.164.
    pub outside_number: Option<String>,
    /// The staff lines in the call now. A ring group rings several at once.
    pub lines: Vec<CallLine>,
}
