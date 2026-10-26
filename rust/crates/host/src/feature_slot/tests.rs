use axum::Router;
use axum::body::Body;
use axum::http::{Request, StatusCode};
use axum::routing::get;
use tower::ServiceExt;

use super::FeatureSlot;

async fn status_of(app: Router, path: &str) -> StatusCode {
    app.oneshot(Request::get(path).body(Body::empty()).unwrap())
        .await
        .unwrap()
        .status()
}

#[tokio::test]
async fn a_slot_answers_503_until_its_router_is_set_then_the_router_answers() {
    let slot = FeatureSlot::new("webchat", StatusCode::SERVICE_UNAVAILABLE);
    let app = Router::new().nest_service("/webchat", slot.clone());

    assert_eq!(
        status_of(app.clone(), "/webchat/chatwoot").await,
        StatusCode::SERVICE_UNAVAILABLE
    );

    slot.set(Router::new().route("/chatwoot", get(|| async { StatusCode::IM_A_TEAPOT })));

    assert_eq!(
        status_of(app, "/webchat/chatwoot").await,
        StatusCode::IM_A_TEAPOT
    );
}

#[tokio::test]
async fn a_public_slot_answers_404_until_its_router_is_set() {
    let slot = FeatureSlot::new("phone", StatusCode::NOT_FOUND);
    let app = Router::new().nest_service("/phone", slot);

    assert_eq!(
        status_of(app, "/phone/webhook").await,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn a_slot_set_on_exact_paths_keeps_the_whole_path_for_its_router() {
    let slot = FeatureSlot::new("desk", StatusCode::NOT_FOUND);
    let app = Router::new()
        .route_service("/desk/open", slot.clone())
        .route_service("/desk/callback", slot.clone());
    slot.set(Router::new().route("/desk/open", get(|| async { StatusCode::OK })));

    assert_eq!(status_of(app, "/desk/open").await, StatusCode::OK);
}
