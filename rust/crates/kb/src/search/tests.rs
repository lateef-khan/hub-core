use std::sync::{Arc, Mutex};

use qdrant_client::Payload;
use serde_json::json;
use uuid::Uuid;

use super::*;
use crate::config::Config;

/// A store that answers from a script and remembers what it was asked.
#[derive(Default)]
struct FakeStore {
    /// One answer per `search` call; the last one repeats.
    searches: Vec<Result<Vec<Hit>, String>>,
    fetchable: Vec<Hit>,
    asked: Mutex<Vec<SearchRequest>>,
    fetched: Mutex<Vec<Vec<Uuid>>>,
}

impl Store for FakeStore {
    async fn embed(&self, _text: &str) -> Result<Vec<f32>, StoreError> {
        Ok(vec![0.5, 0.5])
    }

    async fn search(&self, request: &SearchRequest) -> Result<Vec<Hit>, StoreError> {
        let mut asked = self.asked.lock().unwrap();
        asked.push(request.clone());
        let step = (asked.len() - 1).min(self.searches.len() - 1);
        drop(asked);
        self.searches[step].clone().map_err(StoreError::Query)
    }

    async fn fetch(&self, ids: &[Uuid]) -> Result<Vec<Hit>, StoreError> {
        self.fetched.lock().unwrap().push(ids.to_vec());
        Ok(self.fetchable.clone())
    }
}

fn config() -> Arc<Config> {
    let yaml = "
store: { kind: qdrant, url: 'http://qdrant:6334', collection: cards, vector: dense }
provider: { kind: openai, model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body, lexical: text, source: source.title, locator: source.locator }
links: { field: see_also, prefix: 'kb:' }
filterable:
  - { key: model, description: One machine and its year. }
";
    Arc::new(serde_norway::from_str(yaml).unwrap())
}

fn card_hit(card_id: &str, body: &str, extra: serde_json::Value) -> Hit {
    let mut payload = json!({
        "card_id": card_id,
        "body": body,
        "source": { "title": "Owner's manual", "locator": "p. 4" },
        "facets": { "model": "x80-2021" },
    });
    let serde_json::Value::Object(extra) = extra else {
        panic!("the extra fields are an object");
    };
    payload.as_object_mut().unwrap().extend(extra);
    Hit {
        id: card_id.into(),
        payload: Payload::try_from(payload).unwrap().into(),
    }
}

fn searcher(store: FakeStore) -> Searcher<FakeStore> {
    Searcher::new(store, config())
}

#[tokio::test]
async fn filtered_empty_falls_back_to_unfiltered() {
    let store = FakeStore {
        searches: vec![
            Ok(vec![]),
            Ok(vec![card_hit("c1", "Hold Start.", json!({}))]),
        ],
        ..FakeStore::default()
    };
    let searcher = searcher(store);

    let text = searcher
        .answer(
            "console for the x80",
            vec![FacetFilter::new("model", "x80-1999")],
        )
        .await;

    assert!(text.starts_with("[1] Source: Owner's manual, p. 4\nHold Start."));
    let asked = searcher.store.asked.lock().unwrap().clone();
    assert_eq!(asked.len(), 2);
    assert_eq!(
        asked[0].filters,
        vec![FacetFilter::new("model", "x80-1999")]
    );
    assert!(asked[1].filters.is_empty());
}

#[tokio::test]
async fn store_down_gives_unreachable_notice() {
    let store = FakeStore {
        searches: vec![Err("connection refused".into())],
        ..FakeStore::default()
    };

    let text = searcher(store).answer("anything", vec![]).await;

    assert_eq!(
        text,
        "The knowledge base is unreachable for this turn. Say so, and do not answer from memory."
    );
}

#[tokio::test]
async fn no_hits_gives_the_empty_notice() {
    let store = FakeStore {
        searches: vec![Ok(vec![])],
        ..FakeStore::default()
    };

    let text = searcher(store).answer("anything", vec![]).await;

    assert_eq!(
        text,
        "The knowledge base holds nothing for this question. Say so, and do not answer from memory."
    );
}

#[tokio::test]
async fn codes_in_the_question_go_to_the_store() {
    let store = FakeStore {
        searches: vec![Ok(vec![])],
        ..FakeStore::default()
    };
    let searcher = searcher(store);

    searcher.answer("console for my ab8 and 120z", vec![]).await;

    assert_eq!(
        searcher.store.asked.lock().unwrap()[0].codes,
        ["ab8", "120z"]
    );
}

#[tokio::test]
async fn the_question_goes_to_the_store_as_it_was_asked() {
    let store = FakeStore {
        searches: vec![Ok(vec![])],
        ..FakeStore::default()
    };
    let searcher = searcher(store);

    searcher.answer("What is part PS040081?", vec![]).await;

    assert_eq!(
        searcher.store.asked.lock().unwrap()[0].text,
        "What is part PS040081?"
    );
}

#[tokio::test]
async fn only_filters_the_config_lists_and_that_have_a_value_are_applied() {
    let store = FakeStore {
        searches: vec![Ok(vec![card_hit("c1", "Hold Start.", json!({}))])],
        ..FakeStore::default()
    };
    let searcher = searcher(store);

    searcher
        .answer(
            "console",
            vec![
                FacetFilter::new("colour", "red"),
                FacetFilter::new("model", ""),
                FacetFilter::new("model", "x80-2021"),
            ],
        )
        .await;

    assert_eq!(
        searcher.store.asked.lock().unwrap()[0].filters,
        vec![FacetFilter::new("model", "x80-2021")]
    );
}

#[tokio::test]
async fn linked_cards_follow_the_hits_and_are_not_repeated() {
    let best = card_hit(
        "c1",
        "Hold Start.",
        json!({ "see_also": ["c1", "x80-console", "x80-console"] }),
    );
    let store = FakeStore {
        searches: vec![Ok(vec![best])],
        fetchable: vec![card_hit("x80-console", "Console reset.", json!({}))],
        ..FakeStore::default()
    };
    let searcher = searcher(store);

    let text = searcher.answer("console", vec![]).await;

    // `c1` is shown already, and `x80-console` is listed twice: one fetch of one id.
    let fetched = searcher.store.fetched.lock().unwrap().clone();
    assert_eq!(
        fetched.as_slice(),
        [vec![
            "ea9b05ce-ef21-50f5-b6d9-adc8a8dde7b1"
                .parse::<Uuid>()
                .unwrap()
        ]]
    );
    assert!(text.contains("[2] Source: Owner's manual, p. 4 (linked from card 1)\nConsole reset."));
}

#[tokio::test]
async fn only_linked_cards_inside_the_filters_are_shown() {
    let best = card_hit(
        "c1",
        "Hold Start.",
        json!({ "see_also": ["x80-console", "x80-belt"] }),
    );
    let other_year = card_hit(
        "x80-console",
        "Console reset.",
        json!({ "facets": { "model": "x80-2019" } }),
    );
    let same_year = card_hit("x80-belt", "Belt tension.", json!({}));
    let store = FakeStore {
        searches: vec![Ok(vec![best])],
        fetchable: vec![other_year, same_year],
        ..FakeStore::default()
    };

    let text = searcher(store)
        .answer("console", vec![FacetFilter::new("model", "x80-2021")])
        .await;

    assert_eq!(
        text,
        "[1] Source: Owner's manual, p. 4\nHold Start.\n\n\
         [2] Source: Owner's manual, p. 4 (linked from card 1)\nBelt tension.\n\n\
         Do not invent a link."
    );
}

#[tokio::test]
async fn a_linked_card_that_fits_all_is_shown_when_the_facet_has_a_fits_all_value() {
    let yaml = "
store: { kind: qdrant, url: 'http://qdrant:6334', collection: cards, vector: dense }
provider: { kind: openai, model: text-embedding-3-small, dimensions: 1024 }
fields: { body: body }
links: { field: see_also, prefix: 'kb:' }
filterable:
  - { key: model, description: One machine and its year., path: facets.applies_to, fits_all: '*' }
";
    let best = card_hit("c1", "Hold Start.", json!({ "see_also": ["all", "other"] }));
    let for_all = card_hit(
        "all",
        "Reset the console.",
        json!({ "facets": { "applies_to": ["*"] } }),
    );
    let other_year = card_hit(
        "other",
        "Belt tension.",
        json!({ "facets": { "applies_to": ["x80-2019"] } }),
    );
    let store = FakeStore {
        searches: vec![Ok(vec![best])],
        fetchable: vec![for_all, other_year],
        ..FakeStore::default()
    };
    let searcher = Searcher::new(store, Arc::new(serde_norway::from_str(yaml).unwrap()));

    let text = searcher
        .answer("console", vec![FacetFilter::new("model", "x80-2021")])
        .await;

    assert!(text.contains("Reset the console."), "{text}");
    assert!(!text.contains("Belt tension."), "{text}");
}
