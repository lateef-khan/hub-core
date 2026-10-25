//! Where each feature is put in the routes and started.

use desk::DeskFeature;
use hub_host::HostContext;
use kb::KbFeature;

use super::wiring::Wiring;

/// Knowledge search: the MCP endpoint at `/kb/mcp` on the private port.
pub(super) fn kb(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    if !wiring.is_on("kb") {
        return;
    }
    let slot = wiring.private_under("kb", "/kb");
    let ctx = ctx.clone();
    wiring.host.start("kb", None, Some(slot), move || {
        let ctx = ctx.clone();
        async move { KbFeature::start(&ctx).await }
    });
}

/// Staff sign-in: the two routes the staff's browsers use, on the public port.
pub(super) fn desk(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    if !wiring.is_on("desk") {
        return;
    }
    let slot = wiring.public_at("desk", &["/desk/open", "/desk/callback"]);
    let ctx = ctx.clone();
    wiring.host.start("desk", Some(slot), None, move || {
        let ctx = ctx.clone();
        async move { DeskFeature::start(&ctx).await }
    });
}
