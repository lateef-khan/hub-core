use chrono::{DateTime, Utc};
use serde::Serialize;

/// The body of a Contact Center Analytics report: UTC times, the start included and the end not.
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct ReportRange<'a> {
    #[serde(serialize_with = "wire_time")]
    pub(crate) start_time: DateTime<Utc>,
    #[serde(serialize_with = "wire_time")]
    pub(crate) end_time: DateTime<Utc>,
    pub(crate) page_size: u32,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub(crate) page_marker: Option<&'a str>,
}

fn wire_time<S: serde::Serializer>(at: &DateTime<Utc>, serializer: S) -> Result<S::Ok, S::Error> {
    serializer.serialize_str(&at.format("%Y-%m-%dT%H:%M:%S%.3fZ").to_string())
}
