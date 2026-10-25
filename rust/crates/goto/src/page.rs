use serde::Deserialize;

/// One page of a GoTo list that pages with `pageMarker`. A page without `items` reads as empty.
#[derive(Debug, Deserialize)]
#[serde(rename_all = "camelCase")]
pub(crate) struct Page<T> {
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
