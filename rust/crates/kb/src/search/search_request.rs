use super::FacetFilter;

/// One ranked search the store runs.
#[derive(Debug, Clone, PartialEq)]
pub struct SearchRequest {
    pub vector: Vec<f32>,
    /// Identifier codes a card must hold; when there are any, a second search that needs them
    /// joins the first.
    pub codes: Vec<String>,
    pub filters: Vec<FacetFilter>,
}
