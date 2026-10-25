mod blind_transfer;

use std::time::Duration;

use reqwest::Method;

use crate::client::Host;
use crate::{Error, GoToClient};
use blind_transfer::BlindTransfer;

/// GoTo answers every transfer within a second; a caller waits in silence for the answer.
const TRANSFER_TIMEOUT: Duration = Duration::from_secs(5);

/// The calls of a GoTo web device, such as a phone bridge.
#[derive(Debug, Clone, Copy)]
pub struct WebCalls<'a> {
    client: &'a GoToClient,
}

impl<'a> WebCalls<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// Hands the call to `dial` (an extension or a number). GoTo answers 204 at once, which ends
    /// the caller's leg with this device. It takes even an extension it does not have, so an
    /// `Ok` does not mean anyone answers. Needs `webrtc.v1.write`.
    ///
    /// `call_id` is the id of the web call, as the device that holds the call knows it.
    pub async fn blind_transfer(&self, call_id: &str, dial: &str) -> Result<(), Error> {
        let url = self.client.url(
            Host::WebCalls,
            &["web-calls", "v1", "calls", call_id, "blind-transfer"],
        );
        self.client
            .write(
                Method::POST,
                url,
                Some(&BlindTransfer { dial_string: dial }),
                Some(TRANSFER_TIMEOUT),
            )
            .await
            .map(drop)
    }
}
