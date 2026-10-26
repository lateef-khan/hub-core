//! The swap point for the voice: what the program asks of the service that answers a phone call
//! and talks to the caller.

mod voice_provider_kind;

use async_trait::async_trait;

use crate::live::Connection;
use crate::sip::SipError;

pub use voice_provider_kind::VoiceProviderKind;

/// What the program does to a call at the voice service. OpenAI's GPT-Live (`OpenAiVoice`) is the
/// only one built; the events on a call's `Connection` are its protocol's.
#[async_trait]
pub trait VoiceProvider: Send + Sync + 'static {
    /// Answers the ringing call and sets up its session.
    async fn accept(&self, call_id: &str, instructions: &str) -> Result<(), SipError>;

    /// Opens the WebSocket of an accepted call.
    async fn attach(&self, call_id: &str) -> Result<Connection, SipError>;

    async fn hang_up(&self, call_id: &str) -> Result<(), SipError>;

    /// Hands the call to `target_uri` (`tel:1101`), which the phone bridge passes on.
    async fn refer(&self, call_id: &str, target_uri: &str) -> Result<(), SipError>;
}
