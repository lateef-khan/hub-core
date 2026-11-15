//! The Chatwoot calls the program makes about the Phone inbox: a caller's contact and its one
//! conversation there, and the notes in it. Reads and the contact go through the service user;
//! notes and assignments come from the bot.

mod phone_contact;

use std::collections::BTreeMap;

use chatwoot::models::{
    Contact, Conversation, ConversationStatus, MessageType, NewContact, NewConversation,
    NewMessage, Team,
};
use chatwoot::{ChatwootClient, Error as ChatwootError};
use chrono::{DateTime, Utc};

use crate::Error;
pub use phone_contact::PhoneContact;

/// How many messages Chatwoot answers with per page.
const MESSAGE_PAGE_SIZE: usize = 20;

const MAX_MESSAGE_PAGES: usize = 500;

#[derive(Debug, Clone)]
pub struct PhoneDesk {
    /// An administrator's token: reads, and the contact and conversation a call needs.
    service: ChatwootClient,
    /// The agent bot's token: posts the notes and gives a conversation to staff.
    bot: ChatwootClient,
    inbox_id: u64,
}

impl PhoneDesk {
    pub fn new(service: ChatwootClient, bot: ChatwootClient, inbox_id: u64) -> Self {
        Self {
            service,
            bot,
            inbox_id,
        }
    }

    /// The contact whose phone number is exactly `e164`. Chatwoot allows one.
    pub async fn find_contact(&self, e164: &str) -> Result<Option<PhoneContact>, Error> {
        let found = self.service.contacts().search(e164).await?;
        // Chatwoot's search also matches part of a number, so only the exact one counts.
        Ok(found
            .iter()
            .find(|contact| contact.phone_number.as_deref() == Some(e164))
            .map(|contact| self.contact_of(contact)))
    }

    /// Creates a contact in the inbox. When Chatwoot answers that the number is taken, gives
    /// the contact that has it, made a moment ago by another copy or a person.
    pub async fn create_contact(&self, name: &str, e164: &str) -> Result<PhoneContact, Error> {
        let new = NewContact {
            name: name.to_owned(),
            phone_number: Some(e164.to_owned()),
            inbox_id: Some(self.inbox_id),
            ..NewContact::default()
        };
        match self.service.contacts().create(&new).await {
            Ok(created) => Ok(self.contact_of(&created)),
            Err(refused @ ChatwootError::Api { status: 422, .. }) => {
                match self.find_contact(e164).await? {
                    Some(taken) => Ok(taken),
                    None => Err(refused.into()),
                }
            }
            Err(error) => Err(error.into()),
        }
    }

    /// Gives a contact a place in the inbox and answers its key there.
    pub async fn add_contact_to_inbox(&self, contact_id: u64) -> Result<String, Error> {
        Ok(self
            .service
            .contacts()
            .add_inbox(contact_id, self.inbox_id)
            .await?
            .source_id)
    }

    /// The contact's conversation in the inbox. With "Reopen same conversation" on, a contact
    /// has one.
    pub async fn inbox_conversation(&self, contact_id: u64) -> Result<Option<u64>, Error> {
        Ok(self
            .service
            .contacts()
            .conversations(contact_id)
            .await?
            .iter()
            .find(|conversation| conversation.inbox_id == self.inbox_id)
            .map(|conversation| conversation.id))
    }

    /// Starts a conversation in the inbox. With "Reopen same conversation" on, Chatwoot can
    /// answer with the contact's existing one, so only a conversation with no messages counts
    /// as new. Gives its display id and whether it is new.
    pub async fn create_conversation(
        &self,
        contact_id: u64,
        source_id: &str,
    ) -> Result<(u64, bool), Error> {
        let created = self
            .service
            .conversations()
            .create(&NewConversation {
                source_id: source_id.to_owned(),
                inbox_id: self.inbox_id,
                contact_id: Some(contact_id),
                status: None,
            })
            .await?;
        let fresh = created.messages.is_empty() && created.last_non_activity_message.is_none();
        Ok((created.id, fresh))
    }

    /// Resolves a conversation so it waits in nobody's queue. While a bot is connected to the
    /// inbox Chatwoot makes a new conversation pending whatever status is asked for.
    pub async fn resolve_conversation(&self, conversation_id: u64) -> Result<(), Error> {
        self.service
            .conversations()
            .toggle_status(conversation_id, ConversationStatus::Resolved)
            .await?;
        Ok(())
    }

    /// Whether a conversation already holds the note: one whose `source_id` is `source_id`, or
    /// whose text holds `marker`. Reads newest first and stops at the first page that reaches
    /// back past `not_before`.
    pub async fn has_note(
        &self,
        conversation_id: u64,
        source_id: &str,
        marker: &str,
        not_before: DateTime<Utc>,
    ) -> Result<bool, Error> {
        let mut before = None;
        for _ in 0..MAX_MESSAGE_PAGES {
            let messages = self
                .service
                .conversations()
                .messages(conversation_id, before)
                .await?;
            if messages.iter().any(|message| {
                message.source_id.as_deref() == Some(source_id)
                    || message
                        .content
                        .as_deref()
                        .is_some_and(|content| content.contains(marker))
            }) {
                return Ok(true);
            }
            let oldest = messages.iter().map(|message| message.created_at).min();
            if messages.len() < MESSAGE_PAGE_SIZE
                || oldest.is_none_or(|at| at < not_before.timestamp())
            {
                return Ok(false);
            }
            before = messages.iter().map(|message| message.id).min();
        }
        Err(Error::Incomplete(
            "a conversation has more pages of messages than the program reads",
        ))
    }

    /// Whether Chatwoot's message search finds a note in the inbox that holds `marker`. One
    /// request, but the search can miss: an index lag, or a note older than its horizon.
    /// `has_note` is the sure check.
    pub async fn has_call_note(&self, marker: &str) -> Result<bool, Error> {
        Ok(self
            .service
            .messages()
            .search(marker, 1)
            .await?
            .iter()
            .any(|message| {
                message.inbox_id == Some(self.inbox_id)
                    && message
                        .content
                        .as_deref()
                        .is_some_and(|content| content.contains(marker))
            }))
    }

    /// Posts a private note, which only staff see, as the bot.
    pub async fn post_note(
        &self,
        conversation_id: u64,
        content: &str,
        source_id: Option<&str>,
    ) -> Result<(), Error> {
        self.bot
            .messages()
            .create(
                conversation_id,
                &NewMessage {
                    content: content.to_owned(),
                    message_type: MessageType::Outgoing,
                    private: true,
                    source_id: source_id.map(str::to_owned),
                    content_attributes: BTreeMap::new(),
                },
            )
            .await?;
        Ok(())
    }

    /// The newest conversation of the contact with this number that staff hold: open, in the
    /// Phone inbox only.
    pub async fn open_conversation(&self, e164: &str) -> Result<Option<Conversation>, Error> {
        let Some(contact) = self.find_contact(e164).await? else {
            return Ok(None);
        };
        Ok(self
            .service
            .contacts()
            .conversations(contact.id)
            .await?
            .into_iter()
            .filter(|conversation| {
                conversation.inbox_id == self.inbox_id
                    && conversation.status == ConversationStatus::Open
            })
            .max_by_key(|conversation| conversation.last_activity_at))
    }

    /// Gives a conversation to one member of staff, as the bot.
    pub async fn assign_agent(&self, conversation_id: u64, user_id: u64) -> Result<(), Error> {
        self.bot
            .conversations()
            .assign_agent(conversation_id, user_id)
            .await?;
        Ok(())
    }

    pub async fn teams(&self) -> Result<Vec<Team>, Error> {
        Ok(self.service.teams().list().await?)
    }

    fn contact_of(&self, contact: &Contact) -> PhoneContact {
        PhoneContact {
            id: contact.id,
            source_id: contact
                .contact_inboxes
                .iter()
                .find(|place| {
                    place
                        .inbox
                        .as_ref()
                        .is_some_and(|inbox| inbox.id == self.inbox_id)
                })
                .map(|place| place.source_id.clone()),
        }
    }
}
