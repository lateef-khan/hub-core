/// One facet value a search is narrowed by. The store matches it exactly.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FacetFilter {
    pub key: String,
    pub value: String,
}

impl FacetFilter {
    pub fn new(key: impl Into<String>, value: impl Into<String>) -> Self {
        Self {
            key: key.into(),
            value: value.into(),
        }
    }
}
