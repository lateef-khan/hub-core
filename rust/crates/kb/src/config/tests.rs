use super::*;

const MINIMAL: &str = "
qdrant: { url: 'http://qdrant:6334', collection: cards, vector: dense }
embeddings: { model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body }
";

#[test]
fn a_file_with_only_the_required_parts_gets_the_search_rules_as_defaults() {
    let config: Config = serde_norway::from_str(MINIMAL).unwrap();

    assert_eq!(config.score_floor, 0.35);
    assert_eq!(config.limit, 5);
    assert_eq!(config.facet_path_of("model"), "facets.model");
}

#[test]
fn a_misspelled_key_is_refused() {
    let text = format!("{MINIMAL}\nscore_flor: 0.5\n");

    let error = serde_norway::from_str::<Config>(&text).unwrap_err();

    assert!(error.to_string().contains("score_flor"), "{error}");
}
