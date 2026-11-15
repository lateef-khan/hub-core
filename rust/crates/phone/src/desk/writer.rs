use std::collections::BTreeMap;

use chatwoot::ChatwootClient;
use chatwoot::models::{ConversationStatus, MessageType, NewMessage};
use tokio::sync::mpsc::Receiver;

use super::phone_conversation::find_or_make;
use super::{DeskMessage, TRANSFER_NOTE_KEY, TRANSFER_NOTE_VALUE};
use crate::ledger::Speaker;

/// Writes the call into Chatwoot until the end note, which is last. A step Chatwoot refuses is
/// logged and skipped: the call goes on, and so does the rest of its record.
///
/// `chatwoot` finds and makes the caller's contact and conversation and lists the teams. `bot`
/// writes: Chatwoot shows the owner of the token as the sender, so the lines and notes are the
/// bot's, and only a bot that opens the conversation sets off Chatwoot's handoff to staff.
pub async fn write(
    chatwoot: ChatwootClient,
    bot: ChatwootClient,
    inbox: u64,
    number: String,
    call: String,
    mut queue: Receiver<DeskMessage>,
) {
    let conversation = match find_or_make(&chatwoot, inbox, &number).await {
        Ok(id) => id,
        Err(error) => {
            tracing::warn!(call, %error, "the call has no Chatwoot conversation");
            while queue.recv().await.is_some() {}
            return;
        }
    };
    tracing::info!(call, conversation, "the call is in Chatwoot");

    let skip = |what: &str, result: Result<(), chatwoot::Error>| {
        if let Err(error) = result {
            tracing::warn!(call, %error, "Chatwoot refused the {what}");
        }
    };
    let post = |content: String, message_type: MessageType, private: bool| {
        let bot = &bot;
        async move {
            bot.messages()
                .create(
                    conversation,
                    &NewMessage {
                        content,
                        message_type,
                        private,
                        source_id: None,
                        content_attributes: BTreeMap::new(),
                    },
                )
                .await
                .map(drop)
        }
    };
    // The note of a transfer is posted as the model wrote it; the hidden pair is how it is found.
    let post_transfer_note = |content: String| {
        let bot = &bot;
        async move {
            bot.messages()
                .create(
                    conversation,
                    &NewMessage {
                        content,
                        message_type: MessageType::Outgoing,
                        private: true,
                        source_id: None,
                        content_attributes: BTreeMap::from([(
                            TRANSFER_NOTE_KEY.to_owned(),
                            TRANSFER_NOTE_VALUE.to_owned(),
                        )]),
                    },
                )
                .await
                .map(drop)
        }
    };

    skip(
        "start note",
        post(
            format!("📞 AI phone call from {number}"),
            MessageType::Outgoing,
            true,
        )
        .await,
    );
    while let Some(item) = queue.recv().await {
        match item {
            DeskMessage::Line(speaker, text) => {
                let message_type = match speaker {
                    Speaker::Caller => MessageType::Incoming,
                    Speaker::Agent => MessageType::Outgoing,
                };
                skip("line", post(text, message_type, false).await);
            }
            // The note first, while the conversation is still the AI's and nobody is told;
            // then the team, then open.
            DeskMessage::Transfer { note, team } => {
                if !note.trim().is_empty() {
                    skip("handoff note", post_transfer_note(note).await);
                }
                if let Some(team) = team.as_deref().map(str::trim).filter(|t| !t.is_empty()) {
                    skip(
                        "team",
                        assign_team(&chatwoot, &bot, conversation, team).await,
                    );
                }
                skip(
                    "open",
                    bot.conversations()
                        .toggle_status(conversation, ConversationStatus::Open)
                        .await
                        .map(drop),
                );
            }
            DeskMessage::Ended(note) => {
                skip("end note", post(note, MessageType::Outgoing, true).await);
                break;
            }
        }
    }
}

/// Sets the team whose name is `name`, when there is one. `chatwoot` reads the teams and `bot`
/// sets the one.
async fn assign_team(
    chatwoot: &ChatwootClient,
    bot: &ChatwootClient,
    conversation: u64,
    name: &str,
) -> Result<(), chatwoot::Error> {
    let teams = chatwoot.teams().list().await?;
    let team = teams.iter().find(|team| {
        team.name
            .as_deref()
            .is_some_and(|team| team.eq_ignore_ascii_case(name))
    });
    match team {
        Some(team) => bot.conversations().assign_team(conversation, team.id).await,
        None => Ok(()),
    }
}
