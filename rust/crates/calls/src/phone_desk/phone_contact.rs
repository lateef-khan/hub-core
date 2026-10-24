/// The contact that has a caller's phone number.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PhoneContact {
    /// The contact's id in the account.
    pub id: u64,
    /// Its key in the Phone inbox, or `None` when it has no place there yet.
    pub source_id: Option<String>,
}
