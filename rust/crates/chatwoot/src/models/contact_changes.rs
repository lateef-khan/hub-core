use std::collections::BTreeMap;

use serde::Serialize;

use super::AttributeValue;

/// The fields of a contact to change; a field left `None` stays as it is.
#[derive(Debug, Clone, Default, PartialEq, Serialize)]
pub struct ContactChanges {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub name: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub email: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub phone_number: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub custom_attributes: Option<BTreeMap<String, AttributeValue>>,
}
