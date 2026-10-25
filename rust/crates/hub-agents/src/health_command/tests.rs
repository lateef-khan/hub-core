use axum::Router;
use axum::http::StatusCode;
use axum::routing::get;
use tokio::net::TcpListener;

use super::HealthCommand;

async fn serve(status: StatusCode) -> u16 {
    serve_body(status, "").await
}

async fn serve_body(status: StatusCode, body: &'static str) -> u16 {
    let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let app = Router::new().route("/health", get(move || async move { (status, body) }));
    tokio::spawn(async move { axum::serve(listener, app).await });
    port
}

#[tokio::test]
async fn a_200_from_health_passes_and_gives_its_body() {
    let port = serve_body(StatusCode::OK, r#"{"status":"ok"}"#).await;

    assert_eq!(
        HealthCommand::check(port).await.unwrap(),
        r#"{"status":"ok"}"#
    );
}

#[tokio::test]
async fn a_500_from_health_fails() {
    let port = serve(StatusCode::INTERNAL_SERVER_ERROR).await;

    assert!(HealthCommand::check(port).await.is_err());
}

#[tokio::test]
async fn nothing_listening_fails() {
    let free = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = free.local_addr().unwrap().port();
    drop(free);

    assert!(HealthCommand::check(port).await.is_err());
}
