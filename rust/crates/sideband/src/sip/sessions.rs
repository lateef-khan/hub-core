use async_trait::async_trait;

use super::SipError;
use crate::live::Connection;

/// What the program does to a call at the live API.
#[async_trait]
pub trait Sessions: Send + Sync + 'static {
    /// Answers the ringing call and sets up its session.
    async fn accept(&self, call_id: &str, instructions: &str) -> Result<(), SipError>;

    /// Opens the WebSocket of an accepted call.
    async fn attach(&self, call_id: &str) -> Result<Connection, SipError>;

    async fn hang_up(&self, call_id: &str) -> Result<(), SipError>;

    /// Hands the call to `target_uri` (`tel:1101`), which the phone bridge passes on.
    async fn refer(&self, call_id: &str, target_uri: &str) -> Result<(), SipError>;
}
