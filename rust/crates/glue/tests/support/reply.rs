use std::time::Duration;

use open_webui::Error;

/// What the fake does for one `ask`.
pub struct Reply {
    pub delay: Duration,
    pub result: Result<String, Error>,
}

impl Reply {
    pub fn text(text: &str) -> Self {
        Self {
            delay: Duration::ZERO,
            result: Ok(text.to_owned()),
        }
    }

    pub fn slow(text: &str, delay: Duration) -> Self {
        Self {
            delay,
            result: Ok(text.to_owned()),
        }
    }

    pub fn failing(error: Error) -> Self {
        Self {
            delay: Duration::ZERO,
            result: Err(error),
        }
    }
}
