use std::path::{Path, PathBuf};

use chatwoot::ChatwootClient;
use hub_host::StartError;

use crate::inbox_file_settings::InboxFileSettings;
use crate::utils::match_names::{match_names, refuse_unusable};
use crate::utils::parse::parse;
use crate::{AnsweredBy, FoundInboxes, InboxFileError, ListedInbox};

/// The company's inbox file, read when a feature starts.
#[derive(Debug, Clone)]
pub struct InboxFile {
    path: PathBuf,
    inboxes: Vec<ListedInbox>,
}

impl InboxFile {
    /// Reads the file `OPENWEBUI_HUB_INBOX_FILE` names. Without the setting the feature is off. A
    /// file that cannot be read is a failed start, which the host tries again.
    pub fn load() -> Result<Self, StartError> {
        let settings: InboxFileSettings = hub_settings::load("OPENWEBUI_HUB_")?;

        Self::read(&settings.inbox_file).map_err(StartError::failed)
    }

    pub fn read(path: &Path) -> Result<Self, InboxFileError> {
        let shown = path.display().to_string();
        let text = std::fs::read_to_string(path).map_err(|error| InboxFileError::Read {
            path: shown.clone(),
            reason: error.to_string(),
        })?;

        let inboxes = parse(&text).map_err(|(line, reason)| InboxFileError::Line {
            path: shown,
            line,
            reason,
        })?;

        Ok(Self {
            path: path.to_owned(),
            inboxes,
        })
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    pub fn inboxes(&self) -> &[ListedInbox] {
        &self.inboxes
    }

    /// Looks the listed inboxes that `wanted` picks up in Chatwoot, by name. A name Chatwoot does
    /// not have is left out and named in the answer; when Chatwoot has none of them, has one name
    /// twice, or cannot be asked, the start fails and the host tries again, so an inbox made later
    /// is found then.
    pub async fn look_up(
        &self,
        chatwoot: &ChatwootClient,
        wanted: impl Fn(&AnsweredBy) -> bool,
    ) -> Result<FoundInboxes, StartError> {
        let found = self.find(chatwoot, wanted).await?;

        refuse_unusable(found).map_err(StartError::failed)
    }

    /// Looks every listed inbox up in Chatwoot, by name. A name Chatwoot does not have, or has
    /// more than once, is left out and named in the answer, for a feature that runs without it.
    /// Only a Chatwoot that cannot be asked fails the start.
    pub async fn look_up_every(
        &self,
        chatwoot: &ChatwootClient,
    ) -> Result<FoundInboxes, StartError> {
        self.find(chatwoot, |_| true).await
    }

    async fn find(
        &self,
        chatwoot: &ChatwootClient,
        wanted: impl Fn(&AnsweredBy) -> bool,
    ) -> Result<FoundInboxes, StartError> {
        let listed: Vec<&ListedInbox> = self
            .inboxes
            .iter()
            .filter(|inbox| wanted(&inbox.answered_by))
            .collect();
        if listed.is_empty() {
            return Ok(FoundInboxes {
                found: Vec::new(),
                missing: Vec::new(),
                same_name: Vec::new(),
            });
        }

        let known = chatwoot
            .inboxes()
            .list()
            .await
            .map_err(|error| StartError::failed(InboxFileError::from(error)))?;

        let found = match_names(&listed, &known);

        if let Some(note) = found.note() {
            tracing::warn!("{note}");
        }

        Ok(found)
    }

    /// The id of the inbox answered by `phone`, for the phone and the call log. The feature is
    /// off when the file lists none.
    pub async fn phone_inbox(&self, chatwoot: &ChatwootClient) -> Result<u64, StartError> {
        let is_phone = |answered_by: &AnsweredBy| *answered_by == AnsweredBy::Phone;
        let none = || {
            StartError::Off(format!(
                "no inbox in {} is answered by `phone`",
                self.path.display()
            ))
        };
        if !self
            .inboxes
            .iter()
            .any(|inbox| is_phone(&inbox.answered_by))
        {
            return Err(none());
        }

        // The file lists one phone inbox at most, and look_up fails when Chatwoot does not have it.
        let found = self.look_up(chatwoot, is_phone).await?;

        found.found.first().map(|inbox| inbox.id).ok_or_else(none)
    }
}
