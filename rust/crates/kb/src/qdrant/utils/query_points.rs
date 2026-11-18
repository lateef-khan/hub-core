use qdrant_client::qdrant::{
    Condition, Document, Filter, Fusion, PrefetchQueryBuilder, Query, QueryPoints,
    QueryPointsBuilder, RrfBuilder,
};

use crate::config::{Config, QdrantConfig};
use crate::search::SearchRequest;

/// The Qdrant search for `request`.
///
/// One leg is a nearest-vector search above the score floor, inside the facet filters. When the
/// question holds identifier codes, a second leg adds the rule that the card's lexical text holds
/// every code, and Qdrant fuses the two legs with reciprocal rank fusion.
///
/// When the store has a sparse vector, a keyword leg joins as well, so a question that quotes a
/// part number finds the card that holds it. All the legs are then fused with a rank constant of
/// 60. Without a sparse vector the search is the one above, unchanged.
pub(crate) fn query_points(
    config: &Config,
    qdrant: &QdrantConfig,
    request: &SearchRequest,
) -> QueryPoints {
    let facets: Vec<Condition> = request
        .filters
        .iter()
        .map(|filter| facet_condition(config, &filter.key, &filter.value))
        .collect();
    let lexical = config.fields.lexical.as_deref();
    let codes = lexical.filter(|_| !request.codes.is_empty());
    let depth = (config.limit * 2).max(20);

    let leg = |must: Vec<Condition>, limit: u64| {
        let mut leg = PrefetchQueryBuilder::default()
            .query(Query::new_nearest(request.vector.clone()))
            .using(qdrant.vector.clone())
            .score_threshold(config.score_floor)
            .limit(limit);
        if !must.is_empty() {
            leg = leg.filter(Filter::must(must));
        }
        leg
    };

    let search = QueryPointsBuilder::new(qdrant.collection.clone())
        .limit(config.limit)
        .with_payload(true);
    if let Some(sparse) = &qdrant.sparse {
        // BM25 scores are not cosines, so the keyword leg has no score floor.
        let mut keyword = PrefetchQueryBuilder::default()
            .query(Query::new_nearest(Document::new(
                request.text.clone(),
                sparse.model.clone(),
            )))
            .using(sparse.vector.clone())
            .limit(depth);
        if !facets.is_empty() {
            keyword = keyword.filter(Filter::must(facets.clone()));
        }

        let mut search = search
            .add_prefetch(leg(facets.clone(), depth))
            .add_prefetch(keyword);
        if let Some(lexical) = codes {
            search = search.add_prefetch(leg(with_codes(lexical, request, &facets), depth));
        }
        return search.query(Query::new_rrf(RrfBuilder::with_k(60))).build();
    }

    let Some(lexical) = codes else {
        let mut search = search
            .query(Query::new_nearest(request.vector.clone()))
            .using(qdrant.vector.clone())
            .score_threshold(config.score_floor);
        if !facets.is_empty() {
            search = search.filter(Filter::must(facets));
        }
        return search.build();
    };

    search
        .add_prefetch(leg(facets.clone(), depth))
        .add_prefetch(leg(with_codes(lexical, request, &facets), depth))
        .query(Query::new_fusion(Fusion::Rrf))
        .build()
}

/// A card matches the facet when its value is any of the accepted ones, so a card that fits all
/// is ranked with the cards that match the value.
fn facet_condition(config: &Config, key: &str, value: &str) -> Condition {
    let path = config.facet_path_of(key);
    let mut accepted = config.accepted_values(key, value);
    if accepted.len() == 1 {
        return Condition::matches(path, accepted.remove(0));
    }

    Condition::matches(path, accepted)
}

/// The facet filters plus one text match per code.
///
/// A code that must be in the text is a must, not a should: with a should, a card that holds one
/// code of two would be lifted in.
fn with_codes(lexical: &str, request: &SearchRequest, facets: &[Condition]) -> Vec<Condition> {
    let mut must = facets.to_vec();
    must.extend(
        request
            .codes
            .iter()
            .map(|code| Condition::matches_text(lexical, code.clone())),
    );
    must
}

#[cfg(test)]
mod tests {
    use qdrant_client::qdrant::{Condition, Document, Filter, Fusion, Query, RrfBuilder};

    use super::query_points;
    use crate::config::{Config, QdrantConfig, StoreConfig};
    use crate::search::{FacetFilter, SearchRequest};

    fn config() -> Config {
        serde_norway::from_str(
            "
store: { kind: qdrant, url: 'http://qdrant:6334', collection: cards, vector: dense }
provider: { kind: openai, model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body, lexical: text }
",
        )
        .unwrap()
    }

    fn qdrant() -> QdrantConfig {
        let StoreConfig::Qdrant(qdrant) = config().store;
        qdrant
    }

    fn request(codes: &[&str]) -> SearchRequest {
        SearchRequest {
            text: "What is part PS040081?".to_owned(),
            vector: vec![0.25, 0.75],
            codes: codes.iter().map(|code| (*code).to_owned()).collect(),
            filters: vec![FacetFilter::new("model", "x80-2021")],
        }
    }

    fn model_filter() -> Condition {
        Condition::matches("facets.model", "x80-2021".to_owned())
    }

    #[test]
    fn without_codes_one_filtered_search_above_the_score_floor() {
        let query = query_points(&config(), &qdrant(), &request(&[]));

        assert!(query.prefetch.is_empty());
        assert_eq!(query.collection_name, "cards");
        assert_eq!(query.using.as_deref(), Some("dense"));
        assert_eq!(query.score_threshold, Some(0.35));
        assert_eq!(query.limit, Some(5));
        assert_eq!(query.filter, Some(Filter::must([model_filter()])));
    }

    #[test]
    fn a_facet_with_its_own_path_filters_on_that_path() {
        let mut config = config();
        config.filterable = serde_norway::from_str(
            "[{ key: model, description: The model, path: facets.applies_to }]",
        )
        .unwrap();

        let query = query_points(&config, &qdrant(), &request(&[]));

        assert_eq!(
            query.filter,
            Some(Filter::must([Condition::matches(
                "facets.applies_to",
                "x80-2021".to_owned()
            )]))
        );
    }

    #[test]
    fn with_codes_a_second_leg_needs_every_code_and_rrf_fuses_them() {
        let query = query_points(&config(), &qdrant(), &request(&["ab8", "120z"]));

        assert_eq!(query.query, Some(Query::new_fusion(Fusion::Rrf)));
        assert_eq!(query.limit, Some(5));
        assert_eq!(query.prefetch.len(), 2);
        assert_eq!(
            query.prefetch[0].filter,
            Some(Filter::must([model_filter()]))
        );
        assert_eq!(
            query.prefetch[1].filter,
            Some(Filter::must([
                model_filter(),
                Condition::matches_text("text", "ab8".to_owned()),
                Condition::matches_text("text", "120z".to_owned()),
            ]))
        );
        assert!(
            query
                .prefetch
                .iter()
                .all(|leg| leg.score_threshold == Some(0.35))
        );
    }

    fn fits_all_config() -> Config {
        let mut config = config();
        config.filterable = serde_norway::from_str(
            "[{ key: model, description: The model, path: facets.applies_to, fits_all: '*' }]",
        )
        .unwrap();
        config
    }

    fn model_or_fits_all() -> Condition {
        Condition::matches(
            "facets.applies_to",
            vec!["x80-2021".to_owned(), "*".to_owned()],
        )
    }

    #[test]
    fn with_a_fits_all_value_every_leg_matches_the_model_or_the_fits_all_value() {
        let query = query_points(&fits_all_config(), &hybrid_qdrant(), &request(&["ab8"]));

        assert_eq!(query.prefetch.len(), 3);
        assert_eq!(
            query.prefetch[0].filter,
            Some(Filter::must([model_or_fits_all()]))
        );
        assert_eq!(
            query.prefetch[1].filter,
            Some(Filter::must([model_or_fits_all()]))
        );
        assert_eq!(
            query.prefetch[2].filter,
            Some(Filter::must([
                model_or_fits_all(),
                Condition::matches_text("text", "ab8".to_owned()),
            ]))
        );
    }

    #[test]
    fn with_a_fits_all_value_the_plain_dense_search_matches_the_model_or_the_fits_all_value() {
        let query = query_points(&fits_all_config(), &qdrant(), &request(&[]));

        assert_eq!(query.filter, Some(Filter::must([model_or_fits_all()])));
    }

    fn hybrid_qdrant() -> QdrantConfig {
        let mut qdrant = qdrant();
        qdrant.sparse =
            Some(serde_norway::from_str("{ vector: bm25, model: qdrant/bm25 }").unwrap());
        qdrant
    }

    fn keyword_query() -> Option<Query> {
        Some(Query::new_nearest(Document::new(
            "What is part PS040081?",
            "qdrant/bm25",
        )))
    }

    #[test]
    fn with_sparse_and_codes_three_legs_are_fused_with_rrf_k_60() {
        let query = query_points(&config(), &hybrid_qdrant(), &request(&["ab8"]));

        assert_eq!(query.query, Some(Query::new_rrf(RrfBuilder::with_k(60))));
        assert_eq!(query.limit, Some(5));
        assert_eq!(query.prefetch.len(), 3);
        assert_eq!(query.prefetch[0].using.as_deref(), Some("dense"));
        assert_eq!(query.prefetch[1].using.as_deref(), Some("bm25"));
        assert_eq!(query.prefetch[1].query, keyword_query());
        assert_eq!(
            query.prefetch[2].filter,
            Some(Filter::must([
                model_filter(),
                Condition::matches_text("text", "ab8".to_owned()),
            ]))
        );
        assert!(query.prefetch.iter().all(|leg| leg.limit == Some(20)));
    }

    #[test]
    fn with_sparse_and_no_codes_two_legs_are_fused_with_rrf_k_60() {
        let query = query_points(&config(), &hybrid_qdrant(), &request(&[]));

        assert_eq!(query.query, Some(Query::new_rrf(RrfBuilder::with_k(60))));
        assert_eq!(query.prefetch.len(), 2);
        assert_eq!(query.prefetch[0].using.as_deref(), Some("dense"));
        assert_eq!(query.prefetch[1].using.as_deref(), Some("bm25"));
    }

    #[test]
    fn the_keyword_leg_has_the_facet_filter_and_no_score_floor() {
        let query = query_points(&config(), &hybrid_qdrant(), &request(&[]));

        let keyword = &query.prefetch[1];
        assert_eq!(keyword.filter, Some(Filter::must([model_filter()])));
        assert_eq!(keyword.score_threshold, None);
        assert_eq!(query.prefetch[0].score_threshold, Some(0.35));
    }

    #[test]
    fn the_depth_of_each_leg_follows_the_limit() {
        let mut config = config();
        config.limit = 15;

        let query = query_points(&config, &hybrid_qdrant(), &request(&[]));

        assert_eq!(query.prefetch.len(), 2);
        assert!(query.prefetch.iter().all(|leg| leg.limit == Some(30)));
    }
}
