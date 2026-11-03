use serde::Deserialize;

use super::TransferMode;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TransferSettings {
    pub mode: TransferMode,
    /// For testing: while set, every transfer goes to this line whatever the department.
    pub test_target: Option<String>,
    /// In mode `sip-refer`: the host of the SIP URI the call is referred to, the phone bridge's
    /// address. Blank takes the host of the call's `From` address, which is the bridge.
    #[serde(default)]
    pub refer_host: Option<String>,
}
