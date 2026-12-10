/// One conversation's session with whoever answers it: an Open WebUI chat, or an Agno session.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct SessionRef {
    pub id: String,
}
