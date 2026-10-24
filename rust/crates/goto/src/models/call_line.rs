/// One staff phone line in a call.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CallLine {
    /// The line's id, which [`crate::models::LineOwner`] names its owner by.
    pub line_id: String,
    /// The extension, such as `8625`.
    pub extension: String,
    /// Such as `RINGING`, `CONNECTED` or `DISCONNECTING`.
    pub status: String,
}

impl CallLine {
    /// Whether the phone on this line is ringing now.
    pub fn ringing(&self) -> bool {
        self.status == "RINGING"
    }
}
