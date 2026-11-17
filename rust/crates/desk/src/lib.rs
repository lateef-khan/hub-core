//! The staff sign-in feature. Chatwoot sends a signed-out member of staff here; they sign in
//! with ERPNext, get a Chatwoot user (made if they have none) and land in Chatwoot signed in. A
//! sweep takes out of Chatwoot the people whose ERPNext user was switched off.

mod alerts;
mod desk_feature;
mod desk_inboxes;
mod erp;
mod link;
pub mod members;
mod open_guard;
pub mod settings;
pub mod sign_in;
mod sign_out_chat;
pub mod sweep;

pub use alerts::Alerts;
pub use desk_feature::DeskFeature;
pub use desk_inboxes::DeskInboxes;
pub use erp::{ErpClient, ErpError, ErpUser};
pub use link::{LinkPerson, Person};
pub use open_guard::{Clock, OpenGuard};
