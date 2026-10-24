use serde::Deserialize;

/// Who puts a call through to staff.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
pub enum TransferMode {
    /// The program asks GoTo to transfer the phone bridge's web call, by the `X-GoTo-Call-Id`
    /// header the bridge sends.
    #[serde(rename = "goto")]
    Goto,
    /// The program asks OpenAI to refer the call; the phone bridge passes it on to GoTo.
    #[serde(rename = "sip-refer")]
    SipRefer,
}
