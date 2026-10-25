use std::collections::BTreeSet;

use async_trait::async_trait;
use goto::GoToClient;

use super::PhoneSystem;

/// GoTo, through its SDK.
#[derive(Debug, Clone)]
pub struct GoToPhoneSystem {
    client: GoToClient,
}

impl GoToPhoneSystem {
    pub fn new(client: GoToClient) -> Self {
        Self { client }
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
        self.client
            .voice_admin()
            .extension_numbers()
            .await
            .map_err(|error| error.to_string())
    }
}
