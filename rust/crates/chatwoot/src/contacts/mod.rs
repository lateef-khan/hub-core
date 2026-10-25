use std::collections::BTreeMap;

use reqwest::Method;
use serde::{Deserialize, Serialize};

use crate::client::Auth;
use crate::models::{
    AttributeValue, Contact, ContactChanges, ContactInbox, Conversation, NewContact,
};
use crate::payload::Payload;
use crate::{ChatwootClient, Error};

/// Contacts.
#[derive(Debug, Clone, Copy)]
pub struct Contacts<'a> {
    client: &'a ChatwootClient,
}

#[derive(Deserialize)]
struct Created {
    contact: Contact,
}

#[derive(Serialize)]
struct NewContactInbox {
    inbox_id: u64,
}

impl<'a> Contacts<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// Contacts whose name, email, phone number or identifier holds `query`; the first page
    /// (15). Chatwoot matches part of a value, so `+1201` finds every number that holds it.
    pub async fn search(&self, query: &str) -> Result<Vec<Contact>, Error> {
        let mut url = self.client.account_url("contacts/search");
        url.query_pairs_mut().append_pair("q", query);
        let found: Payload<Vec<Contact>> = self.client.get(url, Auth::User).await?;
        Ok(found.payload)
    }

    pub async fn get(&self, id: u64) -> Result<Contact, Error> {
        let url = self.client.account_url(&format!("contacts/{id}"));
        let shown: Payload<Contact> = self.client.get(url, Auth::User).await?;
        Ok(shown.payload)
    }

    /// Makes a contact. Chatwoot answers 422 when the phone number or email is taken.
    pub async fn create(&self, contact: &NewContact) -> Result<Contact, Error> {
        let url = self.client.account_url("contacts");
        let created: Payload<Created> = self
            .client
            .send(Method::POST, url, Auth::User, contact)
            .await?;
        Ok(created.payload.contact)
    }

    pub async fn update(&self, id: u64, changes: &ContactChanges) -> Result<Contact, Error> {
        let url = self.client.account_url(&format!("contacts/{id}"));
        let updated: Payload<Contact> = self
            .client
            .send(Method::PATCH, url, Auth::User, changes)
            .await?;
        Ok(updated.payload)
    }

    /// Sets these custom attributes and leaves the contact's others as they are.
    pub async fn update_custom_attributes(
        &self,
        id: u64,
        attributes: BTreeMap<String, AttributeValue>,
    ) -> Result<Contact, Error> {
        self.update(
            id,
            &ContactChanges {
                custom_attributes: Some(attributes),
                ..ContactChanges::default()
            },
        )
        .await
    }

    pub async fn conversations(&self, id: u64) -> Result<Vec<Conversation>, Error> {
        let url = self
            .client
            .account_url(&format!("contacts/{id}/conversations"));
        let listed: Payload<Vec<Conversation>> = self.client.get(url, Auth::User).await?;
        Ok(listed.payload)
    }

    /// Puts the contact in an inbox; the answer holds the contact's `source_id` there.
    pub async fn add_inbox(&self, id: u64, inbox_id: u64) -> Result<ContactInbox, Error> {
        let url = self
            .client
            .account_url(&format!("contacts/{id}/contact_inboxes"));
        self.client
            .send(Method::POST, url, Auth::User, &NewContactInbox { inbox_id })
            .await
    }
}
