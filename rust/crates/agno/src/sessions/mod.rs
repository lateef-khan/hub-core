use std::time::{Duration, SystemTime, UNIX_EPOCH};

use chrono::DateTime;
use reqwest::Method;
use serde::Deserialize;

use crate::models::{Session, SweepPass};
use crate::run_key::RunNote;
use crate::{AgnoClient, Error};

const SCOPES: [&str; 1] = ["sessions:delete"];

const SWEEP_SCOPES: [&str; 2] = ["sessions:read", "sessions:delete"];

/// How many sessions one page of the sweep's list holds.
const PAGE_SIZE: &str = "100";

/// How many pages one sweep pass reads at most, so a pass stays short however many sessions
/// of other users Agno keeps.
const SWEEP_PAGES: u32 = 10;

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
    /// `idle`, also those a program left behind when it stopped. The Hub's AgentOS keeps no user
    /// apart (Agno's user isolation is off) and cannot filter by a user's prefix, so the list
    /// holds every user's sessions, the least recently used first. One pass reads at most
    /// `SWEEP_PAGES` pages from `page`, deleting each page's stale sessions as it reads it, and
    /// stops at the first session in use. The next pass starts at [`SweepPass::next_page`].
    pub async fn sweep(&self, prefix: &str, idle: Duration, page: u32) -> Result<SweepPass, Error> {
        let cutoff = SystemTime::now()
            .checked_sub(idle)
            .and_then(|time| time.duration_since(UNIX_EPOCH).ok())
            .map_or(0, |since| {
                i64::try_from(since.as_secs()).unwrap_or(i64::MAX)
            });
        let url = self.client.url(&["sessions"]);
        let mut pass = SweepPass {
            deleted: 0,
            next_page: None,
        };
        let mut page = page.max(1);
        for _ in 0..SWEEP_PAGES {
            let note = RunNote::new(
                prefix,
                None,
                SWEEP_SCOPES.map(str::to_owned).to_vec(),
                NOTE_LIFETIME,
            );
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
                    && self
                        .delete(&Session::resume(session.session_id, user))
                        .await
                        .is_ok()
                {
                    pass.deleted += 1;
                }
            }
            if in_use || page >= listed.meta.total_pages {
                return Ok(pass);
            }
            page += 1;
        }
        pass.next_page = Some(page);
        Ok(pass)
    }
}
