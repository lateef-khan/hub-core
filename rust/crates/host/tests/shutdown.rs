use std::process::Command;
use std::time::Duration;

use hub_host::Shutdown;
use tokio_util::sync::CancellationToken;

fn send(signal: &str) {
    let status = Command::new("kill")
        .args([&format!("-{signal}"), &std::process::id().to_string()])
        .status()
        .unwrap();
    assert!(status.success());
}

// One test, so the signals of the two halves cannot meet.
#[tokio::test]
async fn sigterm_and_sigint_both_cancel_the_token() {
    let after_term = CancellationToken::new();
    Shutdown::on_signal(after_term.clone()).unwrap();
    send("TERM");
    tokio::time::timeout(Duration::from_secs(5), after_term.cancelled())
        .await
        .expect("SIGTERM cancels the token");

    let after_int = CancellationToken::new();
    Shutdown::on_signal(after_int.clone()).unwrap();
    send("INT");
    tokio::time::timeout(Duration::from_secs(5), after_int.cancelled())
        .await
        .expect("SIGINT cancels the token");
}
