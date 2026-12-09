use std::time::Duration;

use reqwest::Method;

use crate::models::Session;
use crate::run_key::RunNote;
use crate::{AgnoClient, Error};

const SCOPES: [&str; 1] = ["sessions:delete"];

/// How long a note for one session call is good for.
const NOTE_LIFETIME: Duration = Duration::from_secs(60);

/// The sessions Agno keeps.
#[derive(Debug, Clone, Copy)]
pub struct Sessions<'a> {
    client: &'a AgnoClient,
}

impl<'a> Sessions<'a> {
    pub(crate) fn new(client: &'a AgnoClient) -> Self {
        Self { client }
    }

    /// Deletes `session` and all its runs, so the conversation does not stay in Agno. Agno lets
    /// a user delete only their own sessions.
    pub async fn delete(&self, session: &Session) -> Result<(), Error> {
        let note = RunNote::new(
            &session.user,
            None,
            SCOPES.map(str::to_owned).to_vec(),
            NOTE_LIFETIME,
        );
        let url = self.client.url(&["sessions", &session.id]);
        self.client.send_unit(Method::DELETE, url, &note, &[]).await
    }
}
