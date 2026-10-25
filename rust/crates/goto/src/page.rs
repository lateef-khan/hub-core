use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

/// One page of a GoTo list that pages with `pageMarker`. A page without `items` reads as empty,
/// and an item this SDK cannot read is skipped, so one odd item does not lose the whole page.
#[serde_as]
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase", bound(deserialize = "T: Deserialize<'de>"))]
pub(crate) struct Page<T> {
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default = "Vec::new")]
    pub(crate) items: Vec<T>,
    next_page_marker: Option<String>,
}

impl<T> Page<T> {
    /// The marker of the next page; `None` on the last, which may say so with an empty one.
    pub(crate) fn next_page_marker(&self) -> Option<&str> {
        self.next_page_marker
            .as_deref()
            .filter(|marker| !marker.is_empty())
    }
}
