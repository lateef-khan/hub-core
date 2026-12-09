use serde::Deserialize;

/// One company number of `GET voice-admin/v1/phone-numbers`, and what it rings.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PhoneNumber {
    pub id: Option<String>,
    /// In E.164.
    pub number: Option<String>,
    /// The name an admin gave the number; GoTo gives the number itself when there is none.
    pub name: Option<String>,
    route_to: Option<RouteTo>,
}

#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
struct RouteTo {
    id: Option<String>,
}

impl PhoneNumber {
    /// The id of the extension the number rings.
    pub fn route_id(&self) -> Option<&str> {
        self.route_to.as_ref()?.id.as_deref()
    }
}
