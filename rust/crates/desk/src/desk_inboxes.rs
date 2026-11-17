use chatwoot::ChatwootClient;
use hub_host::FeatureNote;
use inbox_file::InboxFile;

use crate::members::Members;

/// The inboxes new staff are put in: every inbox of the company's inbox file that Chatwoot has
/// once by its name. Looked up at the start and again at each sweep, so an inbox Chatwoot did not
/// have, or a Chatwoot that did not answer, is used once it is there. What is left out is named
/// in `/health`.
#[derive(Debug, Clone)]
pub struct DeskInboxes {
    inbox_file: InboxFile,
    chatwoot: ChatwootClient,
    members: Members,
    note: FeatureNote,
}

impl DeskInboxes {
    pub fn new(inbox_file: InboxFile, chatwoot: ChatwootClient, members: Members) -> Self {
        Self {
            inbox_file,
            chatwoot,
            members,
            note: FeatureNote::default(),
        }
    }

    /// The note `/health` shows for the desk.
    pub fn note(&self) -> FeatureNote {
        self.note.clone()
    }

    /// Looks the inboxes up again. When Chatwoot cannot be asked, staff keep being put in the
    /// inboxes found last, and the note says why.
    pub async fn refresh(&self) {
        match self.inbox_file.look_up_every(&self.chatwoot).await {
            Ok(found) => {
                self.members.set_inbox_ids(found.ids());
                self.note.set(found.note());
            }
            Err(error) => {
                tracing::warn!(%error, "could not look the desk's inboxes up; the next sweep tries again");
                self.note.set(Some(format!(
                    "{error}; new staff are put in the inboxes found last until the next sweep finds them"
                )));
            }
        }
    }
}
