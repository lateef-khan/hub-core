use serde::Deserialize;

use super::CallParty;

/// A participant that is a company phone number: the line the call came in on or went out
/// from. The party outside is its `caller` (inbound) or its `callee` (outbound).
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PhoneNumberParticipant {
    /// The company number, in E.164.
    pub number: Option<String>,
    pub name: Option<String>,
    pub caller: Option<CallParty>,
    pub callee: Option<CallParty>,
}
