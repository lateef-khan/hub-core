use serde::Deserialize;

/// One company number of `GET voice-admin/v1/phone-numbers`, and what it rings.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct PhoneNumber {
    /// In E.164.
    pub(super) number: Option<String>,
    route_to: Option<RouteTo>,
}

#[derive(Deserialize)]
struct RouteTo {
    id: Option<String>,
}

impl PhoneNumber {
    /// The id of the extension the number rings.
    pub(super) fn route_id(&self) -> Option<&str> {
        self.route_to.as_ref()?.id.as_deref()
    }
}
