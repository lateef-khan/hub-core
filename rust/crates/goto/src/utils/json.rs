use serde::de::DeserializeOwned;
use serde_json::error::Category;

use crate::Error;

/// Reads GoTo's answer. JSON of the wrong shape, such as a field the SDK needs that is missing,
/// is [`Error::Malformed`]; text that is not JSON at all is [`Error::Json`].
pub(crate) fn parse<T: DeserializeOwned>(answer: &str) -> Result<T, Error> {
    serde_json::from_str(answer).map_err(|error| match error.classify() {
        Category::Data => Error::Malformed(error.to_string()),
        _ => Error::Json(error),
    })
}

#[cfg(test)]
mod tests {
    use serde::Deserialize;

    use super::*;

    #[derive(Debug, Deserialize)]
    #[serde(rename_all = "camelCase")]
    struct Probe {
        #[allow(dead_code)] // only its presence is read
        channel_id: String,
    }

    #[test]
    fn json_without_a_needed_field_is_malformed() {
        let error = parse::<Probe>(r#"{"channelNickname":"probe"}"#).unwrap_err();

        assert!(matches!(error, Error::Malformed(message) if message.contains("channelId")));
    }

    #[test]
    fn text_that_is_not_json_is_a_json_error() {
        assert!(matches!(parse::<Probe>("not json"), Err(Error::Json(_))));
    }
}
