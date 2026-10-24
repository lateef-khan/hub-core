/// One phone line and the GoTo user it belongs to.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LineOwner {
    /// The line's id, the `lineId` of a call event.
    pub line_id: String,
    /// The extension, such as `8625`; empty when the line has none.
    pub extension: String,
    /// The owner's user key.
    pub user_key: String,
}
