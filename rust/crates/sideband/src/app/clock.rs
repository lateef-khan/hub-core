use std::sync::Arc;

use chrono::{DateTime, Utc};

/// Where "now" comes from, so a test can fix the time.
pub type Clock = Arc<dyn Fn() -> DateTime<Utc> + Send + Sync>;
