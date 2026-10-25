mod support;

use secrecy::SecretString;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use axum::Router;
use axum::body::Body;
use axum::http::{Request, Response, StatusCode, header};
use desk::settings::Settings;
use desk::sign_in::SignIn;
use desk::{LinkPerson, OpenGuard};
use serde_json::json;
use support::*;
use tower::ServiceExt;
use url::Url;
use wiremock::matchers::{body_string_contains, header as header_is, method, path};
use wiremock::{Mock, MockServer};

const PUBLIC: &str = "https://desk.example.test";
const ERP_PUBLIC: &str = "https://erp.example.test";
const STATE: &str = "state-from-the-cookie";

struct World {
    erp: MockServer,
    chatwoot: MockServer,
    moved: Arc<Mutex<Duration>>,
    router: Router,
}

async fn world() -> World {
    let erp = MockServer::start().await;
    let chatwoot = MockServer::start().await;
    let settings = Settings {
        erp_url: Url::parse(&erp.uri()).unwrap(),
        erp_public_url: Some(Url::parse(ERP_PUBLIC).unwrap()),
        client_id: "desk".into(),
        client_secret: SecretString::from("s3cret"),
        role: ROLE.into(),
        public_url: Url::parse(PUBLIC).unwrap(),
        erp_api_key: "api-key".into(),
        erp_api_secret: SecretString::from("api-secret"),
        chat_inbox: Some(CHAT_INBOX),
        phone_inbox: Some(PHONE_INBOX),
        website_inbox: None,
        sweep_every: 5,
        port: 8794,
    };
    let start = Instant::now();
    let moved = Arc::new(Mutex::new(Duration::ZERO));
    let seen = Arc::clone(&moved);
    let guard = OpenGuard::new(Arc::new(move || start + *seen.lock().unwrap()));
    let sign_in = SignIn::new(
        &settings,
        LinkPerson::new(members(&chatwoot), alerts(&chatwoot)),
        members(&chatwoot),
        guard,
    );
    World {
        erp,
        chatwoot,
        moved,
        router: sign_in.router(),
    }
}

impl World {
    async fn get(&self, uri: &str, cookie: Option<&str>) -> Response<Body> {
        let mut request = Request::builder().uri(uri);
        if let Some(cookie) = cookie {
            request = request.header(header::COOKIE, cookie);
        }
        self.router
            .clone()
            .oneshot(request.body(Body::empty()).unwrap())
            .await
            .unwrap()
    }

    async fn callback(&self) -> Response<Body> {
        self.get(
            &format!("/desk/callback?code=the-code&state={STATE}"),
            Some(&format!("desk_oauth_state={STATE}")),
        )
        .await
    }

    /// ERPNext trades the code for a token, and the token for the profile of the person.
    async fn erp_knows_the_person(&self, roles: &[&str]) {
        Mock::given(method("POST"))
            .and(path("/api/method/frappe.integrations.oauth2.get_token"))
            .and(body_string_contains("grant_type=authorization_code"))
            .and(body_string_contains("code=the-code"))
            .and(body_string_contains("client_id=desk"))
            .and(body_string_contains("client_secret=s3cret"))
            .and(body_string_contains("redirect_uri=https%3A%2F%2Fdesk.example.test%2Fdesk%2Fcallback"))
            .respond_with(json_reply(
                200,
                r#"{"access_token":"erp-access","token_type":"Bearer","expires_in":3600,"scope":"all"}"#,
            ))
            .mount(&self.erp)
            .await;
        Mock::given(method("GET"))
            .and(path(
                "/api/method/frappe.integrations.oauth2.openid_profile",
            ))
            .and(header_is("authorization", "Bearer erp-access"))
            .respond_with(json_reply(
                200,
                json!({
                    "sub": "5e0b8a54-0000-4000-8000-000000000001",
                    "name": "Pat Example",
                    "email": PAT,
                    "roles": roles,
                })
                .to_string(),
            ))
            .mount(&self.erp)
            .await;
    }

    /// Pat is a Chatwoot member who was linked before, so a sign-in only needs the link.
    async fn chatwoot_has_pat_linked(&self) {
        mount_agents(&self.chatwoot, agents(&[(2, PAT, true)])).await;
        Mock::given(method("GET"))
            .and(path(platform("users/2/login")))
            .respond_with(json_reply(200, fixture("sso_link")))
            .mount(&self.chatwoot)
            .await;
    }
}

fn header_of(response: &Response<Body>, name: header::HeaderName) -> String {
    response.headers()[name].to_str().unwrap().to_owned()
}

async fn text_of(response: Response<Body>) -> String {
    let bytes = axum::body::to_bytes(response.into_body(), usize::MAX)
        .await
        .unwrap();
    String::from_utf8(bytes.to_vec()).unwrap()
}

#[tokio::test]
async fn open_sends_the_browser_to_erpnext_with_a_state_it_also_keeps_in_a_cookie() {
    let world = world().await;

    let response = world.get("/desk/open", None).await;

    assert_eq!(response.status(), StatusCode::FOUND);
    let location = Url::parse(&header_of(&response, header::LOCATION)).unwrap();
    // The browser goes to the public address; the token call below goes to the program's own.
    assert_eq!(
        location.origin().ascii_serialization(),
        "https://erp.example.test"
    );
    assert_eq!(
        location.path(),
        "/api/method/frappe.integrations.oauth2.authorize"
    );
    let query: std::collections::HashMap<_, _> = location.query_pairs().into_owned().collect();
    assert_eq!(query["response_type"], "code");
    assert_eq!(query["client_id"], "desk");
    assert_eq!(query["scope"], "all");
    assert_eq!(
        query["redirect_uri"],
        "https://desk.example.test/desk/callback"
    );
    assert_eq!(
        header_of(&response, header::SET_COOKIE),
        format!(
            "desk_oauth_state={}; Path=/desk; Max-Age=600; HttpOnly; SameSite=Lax; Secure",
            query["state"]
        )
    );
    assert_eq!(header_of(&response, header::CACHE_CONTROL), "no-store");
}

#[tokio::test]
async fn a_person_with_the_role_is_sent_to_chatwoots_one_time_link_and_it_is_never_cached() {
    let world = world().await;
    world.erp_knows_the_person(&[ROLE, "Guest"]).await;
    world.chatwoot_has_pat_linked().await;

    let response = world.callback().await;

    assert_eq!(response.status(), StatusCode::FOUND);
    assert_eq!(
        header_of(&response, header::LOCATION),
        "http://desk.example.test:53000/app/login?email=pat.example%40example.test&sso_auth_token=REDACTED"
    );
    assert_eq!(header_of(&response, header::CACHE_CONTROL), "no-store");
}

#[tokio::test]
async fn a_first_sign_in_makes_the_chatwoot_user_before_the_redirect() {
    let world = world().await;
    world.erp_knows_the_person(&[ROLE]).await;
    mount_agents(&world.chatwoot, agents(&[])).await;
    let made = fixture("platform_user_created");
    Mock::given(method("POST"))
        .and(path(platform("users")))
        .respond_with(json_reply(200, made.clone()))
        .mount(&world.chatwoot)
        .await;
    Mock::given(method("POST"))
        .and(path(platform("accounts/2/account_users")))
        .respond_with(json_reply(200, fixture("account_user_created")))
        .mount(&world.chatwoot)
        .await;
    Mock::given(method("PATCH"))
        .and(path(platform("users/4")))
        .respond_with(json_reply(200, made))
        .mount(&world.chatwoot)
        .await;
    Mock::given(method("GET"))
        .and(path(platform("users/4/login")))
        .respond_with(json_reply(200, fixture("sso_link")))
        .mount(&world.chatwoot)
        .await;
    mount_inbox_members(&world.chatwoot).await;
    mount_alerts_for_a_new_user(&world.chatwoot, 4).await;

    let response = world.callback().await;

    assert_eq!(response.status(), StatusCode::FOUND);
    let order: Vec<_> = calls(&world.chatwoot)
        .await
        .into_iter()
        .map(|call| call.1)
        .collect();
    assert_eq!(order.first().unwrap(), &account("agents"));
    assert_eq!(order.last().unwrap(), &platform("users/4/login"));
}

#[tokio::test]
async fn user_without_desk_role_is_refused() {
    let world = world().await;
    world.erp_knows_the_person(&["Guest", "Sales User"]).await;

    let response = world.callback().await;

    assert_eq!(response.status(), StatusCode::FORBIDDEN);
    assert_eq!(header_of(&response, header::CACHE_CONTROL), "no-store");
    assert!(
        text_of(response)
            .await
            .contains("Your account may not use the Desk.")
    );
}

#[tokio::test]
async fn a_state_that_is_not_the_one_in_the_cookie_is_refused() {
    let world = world().await;

    let response = world
        .get(
            "/desk/callback?code=the-code&state=another-state",
            Some(&format!("desk_oauth_state={STATE}")),
        )
        .await;

    assert_eq!(response.status(), StatusCode::BAD_REQUEST);
}

#[tokio::test]
async fn a_code_erpnext_refuses_ends_the_sign_in_with_a_plain_page() {
    let world = world().await;
    Mock::given(method("POST"))
        .and(path("/api/method/frappe.integrations.oauth2.get_token"))
        .respond_with(json_reply(400, r#"{"error":"invalid_grant"}"#))
        .mount(&world.erp)
        .await;

    let response = world.callback().await;

    assert_eq!(response.status(), StatusCode::BAD_GATEWAY);
}

// Chatwoot allows 5 one-time links per 5 minutes; a login page that bounces back here must not
// spend them all.
#[tokio::test]
async fn a_fourth_sign_in_by_one_person_in_a_minute_is_429_with_a_plain_page_and_no_link() {
    let world = world().await;
    world.erp_knows_the_person(&[ROLE]).await;
    world.chatwoot_has_pat_linked().await;

    for _ in 0..3 {
        assert_eq!(world.callback().await.status(), StatusCode::FOUND);
    }
    let fourth = world.callback().await;

    assert_eq!(fourth.status(), StatusCode::TOO_MANY_REQUESTS);
    assert_eq!(header_of(&fourth, header::RETRY_AFTER), "60");
    assert_eq!(header_of(&fourth, header::CACHE_CONTROL), "no-store");
    assert_eq!(
        header_of(&fourth, header::CONTENT_TYPE),
        "text/html; charset=utf-8"
    );
    assert!(
        text_of(fourth)
            .await
            .contains("Could not sign in to the Desk. Reload in a minute.")
    );
    let logins = times_asked(&world.chatwoot, &platform("users/2/login")).await;
    assert_eq!(logins, 3);

    *world.moved.lock().unwrap() += Duration::from_secs(61);
    assert_eq!(world.callback().await.status(), StatusCode::FOUND);
}

async fn times_asked(server: &MockServer, route: &str) -> usize {
    server
        .received_requests()
        .await
        .unwrap()
        .iter()
        .filter(|request| request.url.path() == route)
        .count()
}

#[tokio::test]
async fn the_spent_state_cookie_is_cleared_when_the_sign_in_ends() {
    let world = world().await;
    world.erp_knows_the_person(&[ROLE]).await;
    world.chatwoot_has_pat_linked().await;

    let response = world.callback().await;

    assert_eq!(
        header_of(&response, header::SET_COOKIE),
        "desk_oauth_state=; Path=/desk; Max-Age=0; HttpOnly; SameSite=Lax; Secure"
    );
}
