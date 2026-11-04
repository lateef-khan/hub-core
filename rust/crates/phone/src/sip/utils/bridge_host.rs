/// The host a call is referred to: the one the bridge put in the call's `From` address, which is
/// the bridge itself.
pub fn bridge_host(from: Option<String>) -> Option<String> {
    from
}
