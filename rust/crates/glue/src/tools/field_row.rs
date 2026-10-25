use chatwoot::models::CustomAttributeDefinition;
use serde::Serialize;

/// A contact field as `list_contact_fields` shows it to the model.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct FieldRow {
    pub key: String,
    #[serde(rename = "type")]
    pub kind: Option<String>,
    pub description: Option<String>,
}

impl From<CustomAttributeDefinition> for FieldRow {
    fn from(definition: CustomAttributeDefinition) -> Self {
        Self {
            key: definition.attribute_key,
            kind: definition.attribute_display_type,
            description: definition.attribute_description,
        }
    }
}
