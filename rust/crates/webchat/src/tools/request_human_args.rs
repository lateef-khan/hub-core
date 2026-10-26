use std::collections::BTreeMap;

use serde::Deserialize;

use super::field_text::FieldText;
use super::lenient::Lenient;

/// The arguments of `request_human` as the Open WebUI tool posts them.
#[derive(Debug, Clone, Default, PartialEq, Deserialize)]
pub struct RequestHumanArgs {
    pub summary: Option<Lenient<String>>,
    /// 0 means no team.
    pub team_id: Option<Lenient<u64>>,
    pub contact_fields: Option<Lenient<BTreeMap<String, Lenient<FieldText>>>>,
}
