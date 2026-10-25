use hub_settings::telemetry::Telemetry;
use std::process::ExitCode;
use std::sync::Arc;

use calls::call_log::{CallLog, CallLogCatchUp, CallLogCopier, CallLogQueue};
use calls::channel::ChannelKeeper;
use calls::event_queue::EventQueue;
use calls::event_reader::EventReader;
use calls::pause::Pause;
use calls::phone_desk::PhoneDesk;
use calls::ring_alert::{CallAnswered, RingAlert};
use calls::settings::{ChatwootSettings, GoToSettings, Settings};
use calls::staff::Staff;
use calls::webhook::{self, WebhookState};
use calls::{CompanyLines, system_clock};
use chatwoot::ChatwootClient;
use goto::GoToClient;
use tokio::sync::oneshot;

#[tokio::main]
async fn main() -> ExitCode {
    let _telemetry = match Telemetry::start("calls", std::io::stdout) {
        Ok(telemetry) => telemetry,
        Err(error) => {
            eprintln!("{error}");
            return ExitCode::FAILURE;
        }
    };
    match run().await {
        Ok(()) => ExitCode::SUCCESS,
        Err(error) => {
            tracing::error!("{error}");
            ExitCode::FAILURE
        }
    }
}

async fn run() -> Result<(), Box<dyn std::error::Error>> {
    let settings = Settings::load()?;
    let chatwoot = ChatwootSettings::load()?;
    let goto_settings = GoToSettings::load()?;

    let goto = GoToClient::new(goto_settings.credentials());
    let client = |token: &secrecy::SecretString| {
        ChatwootClient::new(
            chatwoot.url.clone(),
            chatwoot.account_id,
            token.clone(),
            None,
        )
    };
    let service = client(&chatwoot.admin_token);
    let desk = PhoneDesk::new(
        service.clone(),
        client(&chatwoot.bot_token),
        settings.phone_inbox_id,
    );
    let staff = Arc::new(Staff::new(goto.clone(), service));

    let events = Arc::new(EventQueue::new(EventQueue::CAPACITY));
    let call_log_queue = settings.enabled.then(|| Arc::new(CallLogQueue::new()));
    let reader = EventReader::new(
        events.clone(),
        call_log_queue.clone(),
        RingAlert::new(desk.clone(), staff.clone(), settings.fallback_team_id),
        CallAnswered::new(desk.clone(), staff),
    );
    tokio::spawn(async move { reader.run().await });

    if let Some(queue) = call_log_queue {
        let options = settings.call_log_options();
        let copier = CallLogCopier::new(
            goto.clone(),
            Arc::new(CompanyLines::new(goto.clone())),
            desk,
            options.clone(),
            Pause::real(),
        );
        let call_log = CallLog::new(queue.clone(), copier);
        tokio::spawn(async move { call_log.run().await });
        let catch_up = CallLogCatchUp::new(goto.clone(), queue, options, system_clock());
        tokio::spawn(async move { catch_up.run().await });
    } else {
        tracing::info!("The call log is off: set OPENWEBUI_CALLS_ENABLED=true to turn it on.");
    }

    let (listening, is_listening) = oneshot::channel();
    match settings.channel() {
        Some((webhook_url, nickname)) => {
            let keeper = ChannelKeeper::new(
                goto,
                nickname.to_owned(),
                webhook_url,
                goto_settings.account_key.clone(),
            );
            tokio::spawn(async move { keeper.run(is_listening).await });
        }
        None => tracing::info!(
            "The GoTo channel job is off: set OPENWEBUI_CALLS_PUBLIC_URL, OPENWEBUI_CALLS_WEBHOOK_SECRET and OPENWEBUI_CALLS_CHANNEL_NICKNAME to turn it on."
        ),
    }

    let app = webhook::router(WebhookState {
        secret: settings.webhook_secret.clone(),
        queue: events,
    });
    let listener = tokio::net::TcpListener::bind(("0.0.0.0", settings.port)).await?;
    tracing::info!(port = settings.port, "calls is listening");
    let _ = listening.send(());
    axum::serve(listener, app.layer(hub_settings::telemetry::http_trace()))
        .with_graceful_shutdown(async {
            let _ = tokio::signal::ctrl_c().await;
        })
        .await?;
    Ok(())
}
