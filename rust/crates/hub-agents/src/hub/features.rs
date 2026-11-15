//! Where each feature is put in the routes and started.

use calls::CallsFeature;
use clock::ClockFeature;
use desk::DeskFeature;
use hub_host::{HostContext, StartError};
use hub_settings::SettingsError;
use kb::KbFeature;
use open_webui::OpenWebUiClient;
use phone::PhoneFeature;
use webchat::WebchatFeature;

use super::wiring::Wiring;

/// The program does not start a feature that asks Open WebUI until the hub account is signed in on
/// the socket that carries the answers. A wrong password shows here, in `/health`, and is tried
/// again; it is not found out by an answer that never comes.
async fn signed_in(client: &OpenWebUiClient) -> Result<(), StartError> {
    client.check_socket().await.map_err(|error| {
        StartError::failed(std::io::Error::other(format!(
            "Open WebUI did not sign the hub account in on its socket: {error}. Check OPENWEBUI_HUB_PASSWORD and OPENWEBUI_HUB_URL"
        )))
    })
}

/// Knowledge search: the MCP endpoint at `/kb/mcp` on the private port.
pub(super) fn kb(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    let slot = wiring.private_under("kb", "/kb");
    let ctx = ctx.clone();
    wiring.host.start("kb", None, Some(slot), move || {
        let ctx = ctx.clone();
        async move { KbFeature::start(&ctx).await }
    });
}

/// The clock tool: `POST /clock/open_now` on the private port. It has no settings.
pub(super) fn clock(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    let slot = wiring.private_under("clock", "/clock");
    let ctx = ctx.clone();
    wiring.host.start("clock", None, Some(slot), move || {
        let ctx = ctx.clone();
        async move { ClockFeature::start(&ctx).await }
    });
}

/// Staff sign-in: the two routes the staff's browsers use, and the sign-out page, on the public port.
pub(super) fn desk(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    let slot = wiring.public_at(
        "desk",
        &["/desk/open", "/desk/callback", "/desk/sign-out-chat"],
    );
    let ctx = ctx.clone();
    wiring.host.start("desk", Some(slot), None, move || {
        let ctx = ctx.clone();
        async move { DeskFeature::start(&ctx).await }
    });
}

/// The call log and GoTo's webhook, which GoTo posts to over the internet, at `/calls`.
pub(super) fn calls(wiring: &mut Wiring<'_>, ctx: &HostContext) {
    let slot = wiring.public_under("calls", "/calls");
    let ctx = ctx.clone();
    wiring.host.start("calls", Some(slot), None, move || {
        let ctx = ctx.clone();
        async move { CallsFeature::start(&ctx).await }
    });
}

/// Web chat: Chatwoot's agent bot and the Open WebUI tool, at `/webchat` on the private port. It
/// asks Open WebUI as the hub's one account, so it is off without that account's address and
/// key.
pub(super) fn webchat(
    wiring: &mut Wiring<'_>,
    ctx: &HostContext,
    open_webui: &Result<OpenWebUiClient, SettingsError>,
) {
    let slot = wiring.private_under("webchat", "/webchat");
    let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
    wiring.host.start("webchat", None, Some(slot), move || {
        let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
        async move {
            let client = open_webui.map_err(StartError::from)?;
            signed_in(&client).await?;
            WebchatFeature::start(&ctx, &client).await
        }
    });
}

/// The phone call: OpenAI's webhook on the public port, and the model's tools on the private port,
/// both at `/phone`. Like web chat, it asks Open WebUI as the hub's one account.
pub(super) fn phone(
    wiring: &mut Wiring<'_>,
    ctx: &HostContext,
    open_webui: &Result<OpenWebUiClient, SettingsError>,
) {
    let public = wiring.public_under("phone", "/phone");
    let private = wiring.private_under("phone", "/phone");
    let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
    wiring
        .host
        .start("phone", Some(public), Some(private), move || {
            let (ctx, open_webui) = (ctx.clone(), open_webui.clone());
            async move {
                let client = open_webui.map_err(StartError::from)?;
                signed_in(&client).await?;
                PhoneFeature::start(&ctx, &client).await
            }
        });
}
