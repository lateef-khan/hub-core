//! Where each feature is put in the routes and started.

use calls::CallsFeature;
use desk::DeskFeature;
use glue::GlueFeature;
use hub_host::{HostContext, StartError};
use hub_settings::SettingsError;
use kb::KbFeature;
use open_webui::OpenWebUiClient;
use sideband::SidebandFeature;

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

/// The call log and GoTo's webhook, which GoTo posts to over the internet, at `/calls`.
pub(super) fn calls(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    if !wiring.is_on("calls") {
        return;
    }
    let slot = wiring.public_under("calls", "/calls");
    let ctx = ctx.clone();
    wiring.host.start("calls", Some(slot), None, move || {
        let ctx = ctx.clone();
        async move { CallsFeature::start(&ctx).await }
    });
}

/// Web chat: Chatwoot's agent bot and the Open WebUI tool, at `/glue` on the private port. It
/// asks Open WebUI as the hub's one account, so it is off without that account's address and
/// key.
pub(super) fn glue(
    wiring: &mut Wiring<'_>,
    ctx: &HostContext,
    open_webui: &Result<OpenWebUiClient, SettingsError>,
) {
    if !wiring.is_on("glue") {
        return;
    }
    let slot = wiring.private_under("glue", "/glue");
    let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
    wiring.host.start("glue", None, Some(slot), move || {
        let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
        async move {
            let client = open_webui.map_err(StartError::from)?;
            GlueFeature::start(&ctx, &client).await
        }
    });
}

/// The phone call: OpenAI's webhook on the public port, and the model's tools on the private port,
/// both at `/sideband`. Like web chat, it asks Open WebUI as the hub's one account.
pub(super) fn sideband(
    wiring: &mut Wiring<'_>,
    ctx: &HostContext,
    open_webui: &Result<OpenWebUiClient, SettingsError>,
) {
    if !wiring.is_on("sideband") {
        return;
    }
    let public = wiring.public_under("sideband", "/sideband");
    let private = wiring.private_under("sideband", "/sideband");
    let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
    wiring
        .host
        .start("sideband", Some(public), Some(private), move || {
            let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
            async move {
                let client = open_webui.map_err(StartError::from)?;
                SidebandFeature::start(&ctx, &client).await
            }
        });
}
