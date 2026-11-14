use qdrant_client::qdrant::{
    Condition, Filter, Fusion, PrefetchQueryBuilder, Query, QueryPoints, QueryPointsBuilder,
};

use crate::config::{Config, QdrantConfig};
use crate::search::SearchRequest;

/// The Qdrant search for `request`.
///
/// One leg is a nearest-vector search above the score floor, inside the facet filters. When the
/// question holds identifier codes, a second leg adds the rule that the card's lexical text holds
/// every code, and Qdrant fuses the two legs with reciprocal rank fusion.
pub(crate) fn query_points(
    config: &Config,
    qdrant: &QdrantConfig,
    request: &SearchRequest,
) -> QueryPoints {
    let facets: Vec<Condition> = request
        .filters
        .iter()
        .map(|filter| Condition::matches(config.facet_path_of(&filter.key), filter.value.clone()))
        .collect();
    let lexical = config.fields.lexical.as_deref();
    let codes = lexical.filter(|_| !request.codes.is_empty());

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

    // A code that must be in the text is a must, not a should: with a should, a card that holds
    // one code of two would be lifted in.
    let mut with_codes = facets.clone();
    with_codes.extend(
        request
            .codes
            .iter()
            .map(|code| Condition::matches_text(lexical, code.clone())),
    );
    let depth = (config.limit * 2).max(20);
    search
        .add_prefetch(leg(facets, depth))
        .add_prefetch(leg(with_codes, depth))
        .query(Query::new_fusion(Fusion::Rrf))
        .build()
}

#[cfg(test)]
mod tests {
    use qdrant_client::qdrant::{Condition, Filter, Fusion, Query};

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
}
