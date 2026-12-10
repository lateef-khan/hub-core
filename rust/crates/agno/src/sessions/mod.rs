use std::time::{Duration, SystemTime, UNIX_EPOCH};

use chrono::DateTime;
use reqwest::Method;
use serde::Deserialize;

use crate::models::Session;
use crate::run_key::RunNote;
use crate::{AgnoClient, Error};

const SCOPES: [&str; 1] = ["sessions:delete"];

const SWEEP_SCOPES: [&str; 2] = ["sessions:read", "sessions:delete"];

/// How many sessions one page of the sweep's list holds.
const PAGE_SIZE: &str = "100";

#[derive(Deserialize)]
struct SessionPage {
    data: Vec<ListedSession>,
    meta: PageMeta,
}

#[derive(Deserialize)]
struct PageMeta {
    total_pages: u32,
}

#[derive(Deserialize)]
struct ListedSession {
    session_id: String,
    user_id: Option<String>,
    updated_at: Option<String>,
}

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

    /// Deletes the sessions whose user starts with `prefix` and that no run used for longer than
    /// `idle`, also those a program left behind when it stopped; returns how many went. The
    /// Hub's AgentOS keeps no user apart (Agno's user isolation is off), so the list holds every
    /// user's sessions, the least recently used first, and is read up to the first one in use.
    pub async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        let cutoff = SystemTime::now()
            .checked_sub(idle)
            .and_then(|time| time.duration_since(UNIX_EPOCH).ok())
            .map_or(0, |since| {
                i64::try_from(since.as_secs()).unwrap_or(i64::MAX)
            });
        let note = RunNote::new(
            prefix,
            None,
            SWEEP_SCOPES.map(str::to_owned).to_vec(),
            NOTE_LIFETIME,
        );
        let url = self.client.url(&["sessions"]);
        let mut stale = Vec::new();
        let mut page = 1;
        loop {
            let number = page.to_string();
            let listed: SessionPage = self
                .client
                .get_json(
                    url.clone(),
                    &note,
                    &[
                        ("sort_by", "updated_at"),
                        ("sort_order", "asc"),
                        ("limit", PAGE_SIZE),
                        ("page", &number),
                    ],
                )
                .await?;
            let mut in_use = listed.data.is_empty();
            for session in listed.data {
                let Some(used) = session
                    .updated_at
                    .as_deref()
                    .and_then(|time| DateTime::parse_from_rfc3339(time).ok())
                else {
                    continue;
                };
                if used.timestamp() >= cutoff {
                    in_use = true;
                    break;
                }
                if let Some(user) = session.user_id
                    && user.starts_with(prefix)
                {
                    stale.push(Session::resume(session.session_id, user));
                }
            }
            if in_use || page >= listed.meta.total_pages {
                break;
            }
            page += 1;
        }
        let mut deleted = 0;
        for session in stale {
            if self.delete(&session).await.is_ok() {
                deleted += 1;
            }
        }
        Ok(deleted)
    }
}
