mod support;

use std::time::Duration;

use support::{FakeAssistant, World};

#[tokio::test(start_paused = true)]
async fn idle_web_chats_are_swept_at_start_and_every_ten_minutes() {
    let world = World::start(FakeAssistant::default(), "2026-10-26T15:00:00Z").await;

    tokio::spawn(glue::sweep::run(world.app.clone()));
    tokio::time::sleep(Duration::from_secs(1)).await;
    assert_eq!(world.fake.sweeps().len(), 1);

    tokio::time::sleep(Duration::from_secs(600)).await;
    assert_eq!(
        world.fake.sweeps(),
        [
            ("chatwoot:".to_owned(), Duration::from_secs(3600)),
            ("chatwoot:".to_owned(), Duration::from_secs(3600)),
        ]
    );
}
