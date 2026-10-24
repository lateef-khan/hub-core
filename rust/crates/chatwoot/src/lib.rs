//! Chatwoot SDK: one client, one group of calls per kind of thing Chatwoot holds.
//!
//! ```no_run
//! # async fn demo() -> Result<(), chatwoot::Error> {
//! use chatwoot::{ChatwootClient, Secret};
//!
//! let client = ChatwootClient::new(
//!     "http://localhost:3000".parse().unwrap(),
//!     1,
//!     Secret::new("user token"),
//!     None,
//! );
//! let found = client.contacts().search("+12015550100").await?;
//! # let _ = found;
//! # Ok(())
//! # }
//! ```

mod account_users;
mod agent_bots;
mod chatwoot_client;
mod client;
mod contacts;
mod conversations;
mod custom_attribute_definitions;
mod error;
mod inboxes;
mod messages;
pub mod models;
mod notification_settings;
mod payload;
mod platform;
mod profile;
mod secret;
mod teams;

pub use account_users::AccountUsers;
pub use agent_bots::AgentBots;
pub use chatwoot_client::ChatwootClient;
pub use contacts::Contacts;
pub use conversations::Conversations;
pub use custom_attribute_definitions::CustomAttributeDefinitions;
pub use error::Error;
pub use inboxes::{Inboxes, office_hours};
pub use messages::Messages;
pub use notification_settings::NotificationSettings;
pub use platform::Platform;
pub use profile::Profile;
pub use secret::Secret;
pub use teams::Teams;
