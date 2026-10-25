use std::time::Duration;

use hub_agents::hub::Hub;
use hub_agents::serve::Serve;
use hub_agents::settings::HubSettings;
use hub_host::HostContext;
use serde_json::{Value, json};
use tokio::net::TcpListener;

async fn listener() -> (TcpListener, u16) {
    let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    (listener, port)
}

#[tokio::test]
async fn the_private_port_answers_health_and_the_public_port_does_not() {
    let ctx = HostContext::default();
    let settings = HubSettings::load().unwrap();
    let hub = Hub::start(&settings, &ctx);
    let (public, public_port) = listener().await;
    let (private, private_port) = listener().await;
    let serving =
        tokio::spawn(Serve::new(ctx.clone(), Duration::from_secs(1), public, private).run(hub));

    let private_health = reqwest::get(format!("http://127.0.0.1:{private_port}/health"))
        .await
        .unwrap();
    assert_eq!(private_health.status(), 200);
    assert_eq!(
        private_health.json::<Value>().await.unwrap(),
        json!({ "status": "ok", "features": {}, "jobs": {} })
    );
    let public_health = reqwest::get(format!("http://127.0.0.1:{public_port}/health"))
        .await
        .unwrap();
    assert_eq!(public_health.status(), 404);

    ctx.shutdown.cancel();
    tokio::time::timeout(Duration::from_secs(5), serving)
        .await
        .expect("serve ends after the cancel")
        .unwrap()
        .unwrap();
}
