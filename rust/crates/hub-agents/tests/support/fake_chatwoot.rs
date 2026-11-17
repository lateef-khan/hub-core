use wiremock::matchers::{method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

/// Chatwoot's inboxes, as its inbox list answers: the phone's and a site's.
const INBOXES: &str = r#"{"payload": [
    {"id": 2, "name": "Phone", "channel_type": "Channel::Api"},
    {"id": 5, "name": "Website", "channel_type": "Channel::WebWidget"}
]}"#;

/// The company's inbox file, which names the inboxes above.
const INBOX_FILE: &str =
    "Phone\tapi\tphone\nWebsite\twebsite\tchat guest\thttps://www.example.com\n";

/// A stand-in Chatwoot that has the company's inboxes, and the inbox file that lists them. It
/// lives as long as this value does.
pub struct FakeChatwoot {
    // Dropped in this order: the server before the runtime it runs on.
    _server: MockServer,
    _runtime: tokio::runtime::Runtime,
    _folder: tempfile::TempDir,
    url: String,
    file: String,
}

impl FakeChatwoot {
    pub fn start() -> Self {
        Self::with_inbox_file(INBOX_FILE)
    }

    /// The same Chatwoot, with an inbox file that lists `inbox_file`.
    pub fn with_inbox_file(inbox_file: &str) -> Self {
        Self::new(
            inbox_file,
            ResponseTemplate::new(200).set_body_raw(INBOXES, "application/json"),
        )
    }

    /// A Chatwoot whose inbox list fails, with the usual inbox file.
    pub fn with_failing_inbox_list() -> Self {
        Self::new(INBOX_FILE, ResponseTemplate::new(403))
    }

    fn new(inbox_file: &str, inbox_list: ResponseTemplate) -> Self {
        let runtime = tokio::runtime::Runtime::new().unwrap();
        let server = runtime.block_on(async {
            let server = MockServer::start().await;
            Mock::given(method("GET"))
                .and(path("/api/v1/accounts/1/inboxes"))
                .respond_with(inbox_list)
                .mount(&server)
                .await;
            server
        });
        let url = server.uri();

        let folder = tempfile::tempdir().unwrap();
        let file = folder.path().join("inboxes.tsv");
        std::fs::write(&file, inbox_file).unwrap();

        Self {
            _server: server,
            _runtime: runtime,
            url,
            file: file.to_str().unwrap().to_owned(),
            _folder: folder,
        }
    }

    /// The shared Chatwoot settings and the inbox file, for every feature that writes in Chatwoot.
    pub fn env(&self) -> Vec<(&str, &str)> {
        vec![
            ("CHATWOOT_URL", self.url.as_str()),
            ("CHATWOOT_ACCOUNT_ID", "1"),
            ("CHATWOOT_ADMIN_TOKEN", "admin"),
            ("CHATWOOT_BOT_TOKEN", "bot"),
            ("OPENWEBUI_HUB_INBOX_FILE", self.file.as_str()),
        ]
    }
}
