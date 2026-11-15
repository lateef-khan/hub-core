use std::collections::BTreeSet;
use std::sync::Arc;
use std::time::Duration;

use async_trait::async_trait;
use goto::GoToClient;
use tokio::sync::Mutex;
use tokio::time::Instant;

use super::PhoneSystem;

/// An extension list read less than this long ago is not read again, so a transfer does not wait
/// on GoTo each time, and a new extension is seen within a minute.
const LIFETIME: Duration = Duration::from_secs(60);

/// The extension list and when it was read.
type ReadExtensions = Option<(Instant, BTreeSet<String>)>;

/// GoTo, through its SDK.
#[derive(Debug, Clone)]
pub struct GoToPhoneSystem {
    client: GoToClient,
    /// The extension list as last read.
    extensions: Arc<Mutex<ReadExtensions>>,
}

impl GoToPhoneSystem {
    pub fn new(client: GoToClient) -> Self {
        Self {
            client,
            extensions: Arc::default(),
        }
    }
}

#[async_trait]
impl PhoneSystem for GoToPhoneSystem {
    async fn blind_transfer(&self, goto_call_id: &str, dial: &str) -> Result<(), String> {
        self.client
            .web_calls()
            .blind_transfer(goto_call_id, dial)
            .await
            .map_err(|error| error.to_string())
    }

    async fn extension_numbers(&self) -> Result<BTreeSet<String>, String> {
        let mut read = self.extensions.lock().await;
        if let Some((at, extensions)) = read.as_ref()
            && at.elapsed() <= LIFETIME
        {
            return Ok(extensions.clone());
        }

        let extensions = self
            .client
            .voice_admin()
            .extension_numbers()
            .await
            .map_err(|error| error.to_string())?;
        *read = Some((Instant::now(), extensions.clone()));
        drop(read);
        Ok(extensions)
    }
}
