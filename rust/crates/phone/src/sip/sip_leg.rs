use std::sync::Arc;

use async_trait::async_trait;

use super::TransferVia;
use super::utils::refer_uri::refer_uri;
use crate::call::{Leg, LegError};
use crate::voice_provider::VoiceProvider;

/// A real call, held at the live API.
pub struct SipLeg {
    pub voice: Arc<dyn VoiceProvider>,
    pub call_id: String,
    pub via: TransferVia,
}

#[async_trait]
impl Leg for SipLeg {
    async fn hang_up(&self) -> Result<(), LegError> {
        self.voice
            .hang_up(&self.call_id)
            .await
            .map_err(|error| LegError(error.to_string()))
    }

    async fn transfer(&self, extension: &str) -> Result<(), LegError> {
        match &self.via {
            TransferVia::Goto {
                phone,
                goto_call_id,
            } => {
                let id = goto_call_id
                    .as_deref()
                    .ok_or_else(|| LegError("the bridge named no GoTo call".into()))?;
                let dial = goto::dial_string(extension)
                    .ok_or_else(|| LegError(format!("{extension} is not an extension")))?;
                phone.blind_transfer(id, &dial).await.map_err(LegError)
            }
            TransferVia::SipRefer { host } => {
                let host = host.as_deref().ok_or_else(|| {
                    LegError(
                        "the call names no bridge host; set transfer.refer_host in the phone file"
                            .into(),
                    )
                })?;
                let target_uri = refer_uri(extension, host);
                tracing::info!(
                    call_id = self.call_id,
                    target_uri,
                    "asking the voice to refer the call"
                );
                let result = self.voice.refer(&self.call_id, &target_uri).await;
                match &result {
                    Ok(()) => tracing::info!(
                        call_id = self.call_id,
                        target_uri,
                        "the voice took the refer"
                    ),
                    Err(error) => tracing::warn!(
                        call_id = self.call_id,
                        target_uri,
                        %error,
                        "the voice refused the refer"
                    ),
                }
                result.map_err(|error| LegError(error.to_string()))
            }
        }
    }
}

impl std::fmt::Debug for SipLeg {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        formatter
            .debug_struct("SipLeg")
            .field("call_id", &self.call_id)
            .field("via", &self.via)
            .finish_non_exhaustive()
    }
}
