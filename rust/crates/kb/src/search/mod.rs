//! The knowledge search: the rules about what to ask the store and how to show the answer.

mod card;
mod facet_filter;
mod hit;
mod notices;
mod search_request;
mod searcher;
mod store;
mod store_error;
mod utils;

pub use card::Card;
pub use facet_filter::FacetFilter;
pub use hit::Hit;
pub use search_request::SearchRequest;
pub use searcher::Searcher;
pub use store::Store;
pub use store_error::StoreError;

#[cfg(test)]
mod tests;
