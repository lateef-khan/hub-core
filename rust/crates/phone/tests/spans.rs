mod support;

use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::Duration;

use support::{FakeAssistant, Harness, Reply};
use tracing::field::{Field, Visit};
use tracing::span::{Attributes, Id, Record};
use tracing::{Subscriber, subscriber};
use tracing_subscriber::layer::{Context, SubscriberExt};
use tracing_subscriber::registry::LookupSpan;
use tracing_subscriber::{Layer, Registry};

/// A span as it ended: its name, its parent's name and every field recorded on it, as text.
#[derive(Debug, Clone, Default)]
struct Seen {
    name: String,
    parent: Option<String>,
    fields: HashMap<String, String>,
}

#[derive(Clone, Default)]
struct Spans(Arc<Mutex<HashMap<u64, Seen>>>);

impl Spans {
    fn named(&self, name: &str) -> Vec<Seen> {
        self.0
            .lock()
            .unwrap()
            .values()
            .filter(|seen| seen.name == name)
            .cloned()
            .collect()
    }
}

struct Fields<'a>(&'a mut HashMap<String, String>);

impl Visit for Fields<'_> {
    fn record_debug(&mut self, field: &Field, value: &dyn std::fmt::Debug) {
        self.0.insert(
            field.name().to_owned(),
            format!("{value:?}").trim_matches('"').to_owned(),
        );
    }
}

impl<S: Subscriber + for<'a> LookupSpan<'a>> Layer<S> for Spans {
    fn on_new_span(&self, attrs: &Attributes<'_>, id: &Id, ctx: Context<'_, S>) {
        let mut seen = Seen {
            name: attrs.metadata().name().to_owned(),
            parent: ctx
                .span(id)
                .and_then(|span| span.parent())
                .map(|parent| parent.name().to_owned()),
            ..Seen::default()
        };
        attrs.record(&mut Fields(&mut seen.fields));
        self.0.lock().unwrap().insert(id.into_u64(), seen);
    }

    fn on_record(&self, id: &Id, values: &Record<'_>, _ctx: Context<'_, S>) {
        if let Some(seen) = self.0.lock().unwrap().get_mut(&id.into_u64()) {
            values.record(&mut Fields(&mut seen.fields));
        }
    }
}

// The spans a call and each of its turns make, which a trace shows: how long the turn waited, how
// many tools and rounds the model used, how the turn ended, and why the call ended.
#[tokio::test(start_paused = true)]
async fn a_call_is_one_span_and_each_turn_a_child_of_it_with_its_wait_tools_and_outcome() {
    let spans = Spans::default();
    let _guard = subscriber::set_default(Registry::default().with(spans.clone()));
    let assistant = FakeAssistant::default().script(vec![
        Reply::slow("It is in stock.", Duration::from_secs(4)).with_tools(vec!["find_model"]),
    ]);
    let call = Harness::start(assistant);

    call.caller_says("Is it in stock?");
    call.delegates("item_1");
    tokio::time::sleep(Duration::from_secs(5)).await;
    call.end().await;

    let turns = spans.named("phone.turn");
    assert_eq!(turns.len(), 1);
    assert_eq!(turns[0].parent.as_deref(), Some("phone.call"));
    assert_eq!(turns[0].fields["delegation"], "item_1");
    assert_eq!(turns[0].fields["outcome"], "answered");
    assert_eq!(turns[0].fields["tools"], "1");
    // One round asked for a tool, and one wrote the answer.
    assert_eq!(turns[0].fields["rounds"], "2");
    assert_eq!(turns[0].fields["wait_ms"], "4000");
    let calls = spans.named("phone.call");
    assert_eq!(calls.len(), 1);
    assert_eq!(calls[0].fields["call"], "k1");
    assert_eq!(calls[0].fields["end_reason"], "CallerHungUp");
}

#[tokio::test(start_paused = true)]
async fn a_turn_the_backend_could_not_answer_says_how_it_failed() {
    let spans = Spans::default();
    let _guard = subscriber::set_default(Registry::default().with(spans.clone()));
    let assistant =
        FakeAssistant::default().script(vec![Reply::failing(open_webui::Error::Timeout)]);
    let call = Harness::start(assistant);

    call.caller_says("Hello?");
    call.delegates("item_1");
    call.settle().await;
    call.end().await;

    let turns = spans.named("phone.turn");
    assert_eq!(turns[0].fields["outcome"], "timed_out");
}
