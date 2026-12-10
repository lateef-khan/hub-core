use std::sync::{Arc, Mutex};
use std::time::Duration;

use hub_agents::chat_sweep::{ChatCleaner, ChatSweep};
use hub_host::{ChatRule, ChatRules};
use open_webui::Error;

#[derive(Default, Clone)]
struct Recorded(Arc<Mutex<Vec<(String, Duration)>>>);

impl Recorded {
    fn all(&self) -> Vec<(String, Duration)> {
        self.0.lock().unwrap().clone()
    }
}

impl ChatCleaner for Recorded {
    type Error = Error;

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        self.0.lock().unwrap().push((prefix.to_owned(), idle));
        Ok(0)
    }
}

fn web_chat() -> ChatRule {
    ChatRule {
        prefix: "chatwoot:",
        idle: Duration::from_secs(3600),
    }
}

fn call() -> ChatRule {
    ChatRule {
        prefix: "call:",
        idle: Duration::from_secs(1800),
    }
}

#[tokio::test(start_paused = true)]
async fn each_rule_is_swept_at_start_and_every_ten_minutes() {
    let cleaner = Recorded::default();
    let rules = ChatRules::default();
    rules.add([web_chat(), call()]);
    let sweep = ChatSweep::new(cleaner.clone(), rules);
    let task = tokio::spawn(async move { sweep.run().await });

    tokio::time::sleep(Duration::from_secs(1)).await;
    assert_eq!(
        cleaner.all(),
        [
            ("chatwoot:".to_owned(), Duration::from_secs(3600)),
            ("call:".to_owned(), Duration::from_secs(1800)),
        ]
    );

    tokio::time::sleep(Duration::from_secs(1230)).await;
    task.abort();

    assert_eq!(cleaner.all().len(), 6);
}

#[tokio::test(start_paused = true)]
async fn a_rule_added_after_the_start_is_swept_from_the_next_pass() {
    let cleaner = Recorded::default();
    let rules = ChatRules::default();
    let sweep = ChatSweep::new(cleaner.clone(), rules.clone());
    let task = tokio::spawn(async move { sweep.run().await });

    tokio::time::sleep(Duration::from_secs(1)).await;
    assert!(cleaner.all().is_empty());

    rules.add([call()]);
    tokio::time::sleep(Duration::from_secs(600)).await;
    task.abort();

    assert_eq!(
        cleaner.all(),
        [("call:".to_owned(), Duration::from_secs(1800))]
    );
}
