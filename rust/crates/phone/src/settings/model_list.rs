use serde::{Deserialize, Deserializer};

/// A list of model ids written as one text, `first, second`: the order is kept, spaces around an
/// id and empty items are dropped.
pub(super) fn model_list<'de, D: Deserializer<'de>>(
    deserializer: D,
) -> Result<Vec<String>, D::Error> {
    let text = String::deserialize(deserializer)?;

    Ok(text
        .split(',')
        .map(str::trim)
        .filter(|id| !id.is_empty())
        .map(str::to_owned)
        .collect())
}
