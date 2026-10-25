use serde::de::{self, Deserialize, Deserializer};

/// Any JSON value, kept as its compact JSON text.
#[derive(Debug, Clone, PartialEq)]
pub(crate) struct RawText(pub String);

impl<'de> Deserialize<'de> for RawText {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        let mut text = Vec::new();
        serde_transcode::transcode(deserializer, &mut serde_json::Serializer::new(&mut text))
            .map_err(de::Error::custom)?;
        String::from_utf8(text).map(Self).map_err(de::Error::custom)
    }
}
