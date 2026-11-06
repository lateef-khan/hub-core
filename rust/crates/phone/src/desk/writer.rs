use chatwoot::ChatwootClient;
use chatwoot::models::{ConversationStatus, MessageType, NewMessage};
use tokio::sync::mpsc::Receiver;

use super::DeskMessage;
use super::phone_conversation::find_or_make;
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
            DeskMessage::Transfer {
                department,
                summary,
            } => {
                let note = handoff_note(&department, &summary);
                skip(
                    "handoff note",
                    post(note, MessageType::Outgoing, true).await,
                );
                skip(
                    "team",
                    assign_team(&chatwoot, &bot, conversation, &department).await,
                );
                skip(
                    "open",
                    bot.conversations()
                        .toggle_status(conversation, ConversationStatus::Open)
                        .await
                        .map(drop),
                );
            }
            // Staff who open the inbox when the office opens still find the case.
            DeskMessage::NotPutThrough {
                department,
                summary,
            } => {
                let note = format!(
                    "{}\n\nThis call was not put through: the office was closed.",
                    handoff_note(&department, &summary)
                );
                skip(
                    "handoff note",
                    post(note, MessageType::Outgoing, true).await,
                );
            }
            DeskMessage::Note(note) => {
                skip("note", post(note, MessageType::Outgoing, true).await);
            }
            DeskMessage::Ended(note) => {
                skip("end note", post(note, MessageType::Outgoing, true).await);
                break;
            }
        }
    }
}

fn handoff_note(department: &str, summary: &str) -> String {
    format!("Handoff — phone, to {department}\n\n{}", summary.trim())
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
