use axum::Router;
use axum::http::StatusCode;
use axum::routing::get;
use tokio::net::TcpListener;

use super::HealthCommand;

async fn serve(status: StatusCode) -> u16 {
    let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    let app = Router::new().route("/health", get(move || async move { status }));
    tokio::spawn(async move { axum::serve(listener, app).await });
    port
}

#[tokio::test]
async fn a_200_from_health_passes() {
    let port = serve(StatusCode::OK).await;

    assert!(HealthCommand::check(port).await.is_ok());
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
