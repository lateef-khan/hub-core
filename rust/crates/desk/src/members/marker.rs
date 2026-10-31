use std::collections::BTreeMap;

use chatwoot::models::{Agent, AttributeValue};

/// What the program writes on a Chatwoot user it linked, in the user's custom attributes. The
/// sweep and the start-up pass only touch users that carry it, so people the program did not
/// link are left alone.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Marker {
    /// The ERPNext user's email, in lower case.
    pub erp_user: String,
    /// Whether the user is set up and may sign in; the sweep turns it off before it takes the
    /// user out of the account.
    pub ready: bool,
}

const ERP_USER: &str = "hub_erp_user";
const READY: &str = "hub_desk_ready";

impl Marker {
    /// The marker a member carries, or `None` for a member the program did not link.
    pub fn of(agent: &Agent) -> Option<Self> {
        let attributes = agent.custom_attributes.as_ref()?;
        Some(Self {
            erp_user: attributes.get(ERP_USER)?.as_str()?.to_owned(),
            ready: attributes.get(READY).and_then(AttributeValue::as_bool) == Some(true),
        })
    }

    /// The custom attributes to save: `existing` with the marker set. Chatwoot replaces the
    /// whole map, so the user's other attributes have to go back.
    pub fn apply(
        &self,
        existing: Option<&BTreeMap<String, AttributeValue>>,
    ) -> BTreeMap<String, AttributeValue> {
        let mut attributes = existing.cloned().unwrap_or_default();
        attributes.insert(ERP_USER.into(), self.erp_user.clone().into());
        attributes.insert(READY.into(), self.ready.into());
        attributes
    }
}

#[cfg(test)]
mod tests {
    use serde_json::{Value, json};

    use super::*;

    fn agent(attributes: &Value) -> Agent {
        serde_json::from_value(json!({ "id": 5, "custom_attributes": attributes })).unwrap()
    }

    fn attributes(value: Value) -> BTreeMap<String, AttributeValue> {
        serde_json::from_value(value).unwrap()
    }

    #[test]
    fn a_member_with_both_attributes_carries_the_marker() {
        let member = agent(&json!({ "hub_erp_user": "pat@example.test", "hub_desk_ready": true }));

        assert_eq!(
            Marker::of(&member),
            Some(Marker {
                erp_user: "pat@example.test".into(),
                ready: true
            })
        );
    }

    #[test]
    fn a_member_with_only_the_erp_user_is_not_ready() {
        let member = agent(&json!({ "hub_erp_user": "pat@example.test" }));

        assert!(!Marker::of(&member).unwrap().ready);
    }

    #[test]
    fn a_member_without_an_erp_user_is_not_linked() {
        assert_eq!(Marker::of(&agent(&json!({ "team": "sales" }))), None);
    }

    #[test]
    fn applying_keeps_the_users_other_attributes() {
        let existing = attributes(json!({ "team": "sales", "hub_desk_ready": false }));
        let marker = Marker {
            erp_user: "pat@example.test".into(),
            ready: true,
        };

        let saved = marker.apply(Some(&existing));

        assert_eq!(
            saved,
            attributes(
                json!({ "team": "sales", "hub_erp_user": "pat@example.test", "hub_desk_ready": true })
            )
        );
    }
}
