use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

use super::ParticipantType;

/// The caller, or one participant, of an item of the report summaries list. The caller-id name
/// of a party outside is not read.
#[serde_as]
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct SummaryParty {
    /// A staff line's name. Empty or absent for a party outside.
    pub name: Option<String>,
    /// A staff line's extension, or an outside number in E.164 (`Anonymous` when hidden).
    pub number: Option<String>,
    /// A company number's type holds that number; a staff line's holds its line id and user key.
    #[serde_as(as = "DefaultOnError")]
    #[serde(rename = "type", default)]
    pub kind: ParticipantType,
}
