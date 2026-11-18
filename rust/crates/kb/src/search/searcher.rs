use std::sync::Arc;

use crate::config::Config;

use super::notices::{EMPTY, UNREACHABLE};
use super::utils::{holds, link_id, members, read, render, required_terms, text};
use super::{Card, FacetFilter, Hit, SearchRequest, Store, StoreError};

/// Answers a question with the cards that fit it.
#[derive(Debug)]
pub struct Searcher<S> {
    pub(super) store: S,
    pub(super) config: Arc<Config>,
}

impl<S: Store> Searcher<S> {
    pub fn new(store: S, config: Arc<Config>) -> Self {
        Self { store, config }
    }

    /// The text the model reads. A store that fails gives the "unreachable" notice, never an
    /// error, so the model is told to say so instead of answering from memory.
    pub async fn answer(&self, query: &str, filters: Vec<FacetFilter>) -> String {
        match self.try_answer(query, filters).await {
            Ok(text) => text,
            Err(error) => {
                tracing::error!(%error, "knowledge search failed");
                UNREACHABLE.to_owned()
            }
        }
    }

    async fn try_answer(
        &self,
        query: &str,
        filters: Vec<FacetFilter>,
    ) -> Result<String, StoreError> {
        let filters: Vec<FacetFilter> = filters
            .into_iter()
            .filter(|filter| !filter.value.is_empty() && self.config.is_filterable(&filter.key))
            .collect();
        let vector = self.store.embed(query).await?;
        let codes = required_terms(query);

        let mut applied = filters.clone();
        let mut hits = self.search(query, &vector, &codes, &applied).await?;
        // A filter that matches nothing must not hide a card the question needs.
        if hits.is_empty() && !applied.is_empty() {
            applied.clear();
            hits = self.search(query, &vector, &codes, &applied).await?;
        }
        tracing::info!(
            query,
            filters = filters.len(),
            codes = ?codes,
            unfiltered = applied.is_empty() && !filters.is_empty(),
            hits = hits.len(),
            "search"
        );
        let Some(best) = hits.first() else {
            return Ok(EMPTY.to_owned());
        };

        let mut cards: Vec<Card> = hits
            .iter()
            .filter_map(|hit| self.card(hit, false))
            .collect();
        let linked = self.linked(best, &cards, &applied).await?;
        cards.extend(linked);
        Ok(render(&cards))
    }

    async fn search(
        &self,
        text: &str,
        vector: &[f32],
        codes: &[String],
        filters: &[FacetFilter],
    ) -> Result<Vec<Hit>, StoreError> {
        self.store
            .search(&SearchRequest {
                text: text.to_owned(),
                vector: vector.to_vec(),
                codes: codes.to_vec(),
                filters: filters.to_vec(),
            })
            .await
    }

    /// The best card's linked cards that are not shown yet and fit the filters.
    async fn linked(
        &self,
        best: &Hit,
        shown: &[Card],
        filters: &[FacetFilter],
    ) -> Result<Vec<Card>, StoreError> {
        let Some(links) = &self.config.links else {
            return Ok(Vec::new());
        };
        let mut ids: Vec<&str> = Vec::new();
        for id in best
            .payload
            .get(&links.field)
            .map(members)
            .unwrap_or_default()
            .iter()
            .filter_map(text)
        {
            let shown_already = shown.iter().any(|card| card.id == id);
            if !shown_already && !ids.contains(&id) {
                ids.push(id);
            }
        }
        if ids.is_empty() {
            return Ok(Vec::new());
        }

        let point_ids: Vec<_> = ids.iter().map(|id| link_id(&links.prefix, id)).collect();
        let fetched = self.store.fetch(&point_ids).await?;
        Ok(fetched
            .iter()
            .filter(|hit| {
                filters.iter().all(|filter| {
                    let path = self.config.facet_path_of(&filter.key);
                    let facet = read(&hit.payload, &path);
                    self.config
                        .accepted_values(&filter.key, &filter.value)
                        .iter()
                        .any(|accepted| holds(facet, accepted))
                })
            })
            .filter_map(|hit| self.card(hit, true))
            .collect())
    }

    fn card(&self, hit: &Hit, linked: bool) -> Option<Card> {
        let fields = &self.config.fields;
        let field = |path: &Option<String>| {
            path.as_deref()
                .and_then(|path| read(&hit.payload, path))
                .and_then(text)
                .filter(|text| !text.is_empty())
        };
        let body = text(read(&hit.payload, &fields.body)?)?.to_owned();
        let citation = match (field(&fields.source), field(&fields.locator)) {
            (Some(source), Some(locator)) => Some(format!("{source}, {locator}")),
            (Some(one), None) | (None, Some(one)) => Some(one.to_owned()),
            (None, None) => None,
        };
        let id = hit
            .payload
            .get("card_id")
            .and_then(text)
            .map_or_else(|| hit.id.clone(), str::to_owned);
        Some(Card {
            id,
            body,
            citation,
            linked,
        })
    }
}
