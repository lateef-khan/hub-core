use base64::Engine;
use base64::engine::general_purpose::URL_SAFE_NO_PAD;
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};

use super::StatsError;
use crate::tools::QueueGroupBy;

/// Where a `queue_stats` ask stopped: the ask it belongs to, and the last call it counted.
/// Calls are counted in the order of when they started, then their id.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub(crate) struct QueueStatsCursor {
    pub(crate) start: DateTime<Utc>,
    pub(crate) end: DateTime<Utc>,
    pub(crate) group_by: QueueGroupBy,
    pub(crate) queue: Option<String>,
    pub(crate) after: Option<(DateTime<Utc>, String)>,
}

impl QueueStatsCursor {
    /// The cursor `text` gives, checked against the ask it is given with.
    pub(crate) fn read(text: &str, ask: &Self) -> Result<Self, StatsError> {
        let cursor: Self = URL_SAFE_NO_PAD
            .decode(text.trim())
            .ok()
            .and_then(|bytes| serde_json::from_slice(&bytes).ok())
            .ok_or_else(|| {
                StatsError::Ask(
                    "cursor must be the next_cursor of an earlier queue_stats answer.".into(),
                )
            })?;
        let same_queue = match (&cursor.queue, &ask.queue) {
            (None, None) => true,
            (Some(a), Some(b)) => a.eq_ignore_ascii_case(b),
            _ => false,
        };
        if cursor.start != ask.start
            || cursor.end != ask.end
            || cursor.group_by != ask.group_by
            || !same_queue
        {
            return Err(StatsError::Ask("This cursor belongs to another ask. Give the same from, to, group_by and queue as the ask that gave it, or leave cursor out to start again.".into()));
        }
        Ok(cursor)
    }

    pub(crate) fn text(&self) -> String {
        URL_SAFE_NO_PAD.encode(serde_json::to_vec(self).unwrap_or_default())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn text_that_is_no_cursor_is_refused() {
        let ask = QueueStatsCursor {
            start: "2026-09-30T00:00:00Z".parse().unwrap(),
            end: "2026-10-01T00:00:00Z".parse().unwrap(),
            group_by: QueueGroupBy::Queue,
            queue: None,
            after: None,
        };

        let error = QueueStatsCursor::read("300", &ask).unwrap_err();

        assert!(error.to_string().contains("next_cursor"), "{error}");
    }
}
