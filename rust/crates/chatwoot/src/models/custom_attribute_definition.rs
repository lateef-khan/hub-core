use serde::Deserialize;

/// A custom attribute the account defines for contacts or conversations.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct CustomAttributeDefinition {
    pub id: u64,
    /// The key a contact or conversation carries the value under.
    pub attribute_key: String,
    pub attribute_display_name: Option<String>,
    /// `text`, `number`, `link`, `date`, `list` or `checkbox`.
    pub attribute_display_type: Option<String>,
    pub attribute_description: Option<String>,
    /// The choices of a `list` attribute.
    #[serde(default)]
    pub attribute_values: Vec<String>,
}
