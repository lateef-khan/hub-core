use serde::Deserialize;
use serde::de::IgnoredAny;

/// A value the model may send in the wrong shape. The wrong shape is read as nothing, not as a
/// failed call, because a hand-off with less in it beats no hand-off.
#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(untagged)]
pub enum Lenient<T> {
    Fit(T),
    Unfit(IgnoredAny),
}

impl<T> Lenient<T> {
    pub fn fit(self) -> Option<T> {
        match self {
            Self::Fit(value) => Some(value),
            Self::Unfit(_) => None,
        }
    }
}
