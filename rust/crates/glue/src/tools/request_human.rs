use chatwoot::models::{ConversationStatus, CustomAttributeModel, MessageType, NewMessage};

use super::HumanRequest;
use super::ToolError;
use super::utils::{handoff_note::handoff_note, kept_fields::kept_fields, promise::promise};
use crate::app::App;
use crate::assistant::Assistant;

impl<A: Assistant> App<A> {
    /// Hands the conversation to the team: team, contact fields, status open, then the summary
    /// as a private note. The conversation is opened before the note is written, because the
    /// Desk sounds for a message in an open conversation, never in a pending one.
    ///
    /// Opening is the one step that must work; a team, fields or note that Chatwoot refuses are
    /// logged and skipped, because a person replying matters more.
    pub(crate) async fn request_human(
        &self,
        conversation: u64,
        request: HumanRequest,
    ) -> Result<String, ToolError> {
        if let Some(team) = request.team_id {
            self.skip_on_failure(
                "assigning the team",
                conversation,
                self.bot.conversations().assign_team(conversation, team),
            )
            .await;
        }
        self.skip_on_failure(
            "saving the contact fields",
            conversation,
            self.save_contact_fields(conversation, &request),
        )
        .await;

        self.bot
            .conversations()
            .toggle_status(conversation, ConversationStatus::Open)
            .await?;

        let note = NewMessage {
            content: handoff_note(&request.summary),
            message_type: MessageType::Outgoing,
            private: true,
            source_id: None,
        };
        self.skip_on_failure(
            "posting the note",
            conversation,
            self.bot.messages().create(conversation, &note),
        )
        .await;

        let office = self
            .office_hours()
            .await
            .inspect_err(
                |error| tracing::warn!(conversation, %error, "could not read the office hours"),
            )
            .ok();
        Ok(promise(conversation, office.as_ref()))
    }

    async fn save_contact_fields(
        &self,
        conversation: u64,
        request: &HumanRequest,
    ) -> Result<(), chatwoot::Error> {
        if request
            .contact_fields
            .values()
            .all(|value| value.trim().is_empty())
        {
            return Ok(());
        }
        let defined: Vec<String> = self
            .staff
            .custom_attribute_definitions()
            .list(CustomAttributeModel::Contact)
            .await?
            .into_iter()
            .map(|definition| definition.attribute_key)
            .collect();
        let kept = kept_fields(&request.contact_fields, &defined);
        if kept.is_empty() {
            return Ok(());
        }
        let contact = self
            .bot
            .conversations()
            .get(conversation)
            .await?
            .meta
            .and_then(|meta| meta.sender)
            .map(|sender| sender.id);
        if let Some(contact) = contact {
            self.staff
                .contacts()
                .update_custom_attributes(contact, kept)
                .await?;
        }
        Ok(())
    }

    async fn skip_on_failure<T>(
        &self,
        step: &str,
        conversation: u64,
        work: impl Future<Output = Result<T, chatwoot::Error>>,
    ) {
        if let Err(error) = work.await {
            tracing::warn!(conversation, step, %error, "the hand-off went on without a step");
        }
    }
}
