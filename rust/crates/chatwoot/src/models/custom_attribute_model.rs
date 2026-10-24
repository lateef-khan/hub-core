/// What a custom attribute is defined for.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum CustomAttributeModel {
    Conversation,
    Contact,
}

impl CustomAttributeModel {
    /// The number Chatwoot takes in `attribute_model`.
    pub(crate) fn number(self) -> u8 {
        match self {
            Self::Conversation => 0,
            Self::Contact => 1,
        }
    }
}
