/// A member of staff in Chatwoot.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StaffMember {
    /// The member's Chatwoot user id.
    pub id: u64,
    /// The name staff go by in a mention.
    pub name: String,
}
