//! Logs, traces and metrics for a program, started in one call.
//!
//! Logs always go to the writer the program names. Traces and metrics go over OTLP/HTTP when
//! `OTEL_EXPORTER_OTLP_ENDPOINT` is set (a collector, or Grafana Cloud's OTLP gateway, such as
//! `https://otlp-gateway-prod-us-east-3.grafana.net/otlp`) and are off otherwise. The other
//! OpenTelemetry settings are read by the exporter as the OpenTelemetry specification says; the
//! ones that matter are `OTEL_SERVICE_NAME` (the program's name by default) and the sign-in:
//! `OTEL_BASIC_AUTH_USERNAME` and `OTEL_BASIC_AUTH_PASSWORD` (the names Open WebUI reads too; for
//! Grafana Cloud the instance id and an access token), or a ready header in
//! `OTEL_EXPORTER_OTLP_HEADERS`. Neither is ever logged.

mod method_only_span;
mod record_on_response;
mod telemetry_error;
mod utils;

use std::collections::HashMap;

use opentelemetry::trace::{TraceContextExt, TracerProvider as _};
use opentelemetry_otlp::{MetricExporter, SpanExporter, WithHttpConfig};
use opentelemetry_sdk::Resource;
use opentelemetry_sdk::metrics::SdkMeterProvider;
use opentelemetry_sdk::trace::SdkTracerProvider;
use secrecy::{ExposeSecret, SecretString};
use serde::Deserialize;
use tower_http::classify::{ServerErrorsAsFailures, SharedClassifier};
use tower_http::trace::{DefaultOnRequest, TraceLayer};
use tracing_opentelemetry::OpenTelemetrySpanExt;
use tracing_subscriber::filter::LevelFilter;
use tracing_subscriber::fmt::MakeWriter;
use tracing_subscriber::layer::SubscriberExt;
use tracing_subscriber::util::SubscriberInitExt;
use tracing_subscriber::{EnvFilter, Layer};

use crate::SettingsError;

pub use method_only_span::MethodOnlySpan;
pub use record_on_response::RecordOnResponse;
pub use telemetry_error::TelemetryError;

/// What the program must keep alive: dropping it sends the last traces and metrics.
#[derive(Debug)]
pub struct Telemetry {
    tracer: Option<SdkTracerProvider>,
    meter: Option<SdkMeterProvider>,
}

/// The OpenTelemetry names the program itself must read, without their `OTEL_` prefix. The
/// exporter reads the rest.
#[derive(Default, Deserialize)]
struct Settings {
    exporter_otlp_endpoint: Option<String>,
    service_name: Option<String>,
    basic_auth_username: Option<String>,
    basic_auth_password: Option<SecretString>,
}

impl Telemetry {
    /// Sets the program's logger, with the OpenTelemetry layers when an endpoint is set.
    /// `program` names the service in the traces unless `OTEL_SERVICE_NAME` says otherwise.
    ///
    /// Call it once, in `main`, inside the async runtime, and keep the result until the end.
    pub fn start<W>(program: &str, writer: W) -> Result<Self, TelemetryError>
    where
        W: for<'w> MakeWriter<'w> + Send + Sync + 'static,
    {
        let env_filter = EnvFilter::builder()
            .with_default_directive(LevelFilter::INFO.into())
            .from_env_lossy();
        let fmt = tracing_subscriber::fmt::layer()
            .with_writer(writer)
            .with_target(false)
            .with_ansi(false);

        // The logger is not up yet, so a setting that cannot be read is told once it is.
        let (settings, unreadable) = match Settings::read() {
            Ok(settings) => (settings, None),
            Err(error) => (Settings::default(), Some(error)),
        };
        let Some(endpoint) = settings.endpoint() else {
            tracing_subscriber::registry()
                .with(fmt.with_filter(env_filter))
                .try_init()?;
            if let Some(error) = unreadable {
                tracing::warn!(%error, "the OpenTelemetry settings could not be read; traces and metrics are off");
            }
            return Ok(Self {
                tracer: None,
                meter: None,
            });
        };

        let resource = Resource::builder_empty()
            .with_service_name(settings.service_name().unwrap_or(program).to_owned())
            .build();
        let tracer = SdkTracerProvider::builder()
            .with_batch_exporter(
                SpanExporter::builder()
                    .with_http()
                    .with_headers(settings.auth_headers())
                    .build()?,
            )
            .with_resource(resource.clone())
            .build();
        let meter = SdkMeterProvider::builder()
            .with_periodic_exporter(
                MetricExporter::builder()
                    .with_http()
                    .with_headers(settings.auth_headers())
                    .build()?,
            )
            .with_resource(resource)
            .build();

        tracing_subscriber::registry()
            .with(fmt.with_filter(env_filter))
            .with(
                tracing_opentelemetry::layer()
                    .with_tracer(tracer.tracer(program.to_owned()))
                    .with_filter(LevelFilter::INFO),
            )
            .with(tracing_opentelemetry::MetricsLayer::new(meter.clone()))
            .try_init()?;
        tracing::info!(endpoint, "traces and metrics go to OpenTelemetry");
        Ok(Self {
            tracer: Some(tracer),
            meter: Some(meter),
        })
    }

    /// Whether traces and metrics are sent.
    pub fn is_on(&self) -> bool {
        self.tracer.is_some()
    }
}

impl Settings {
    /// Every value is read as the text it was written as: a Grafana Cloud instance id is all
    /// digits, and is a user name here, not a number.
    fn read() -> Result<Self, SettingsError> {
        crate::load("OTEL_")
    }

    /// A blank value means not set: an env file may leave `KEY=` empty.
    fn endpoint(&self) -> Option<&str> {
        not_blank(self.exporter_otlp_endpoint.as_deref())
    }

    /// The `Authorization` header from the basic sign-in pair, when both are set. The pair is
    /// the one Open WebUI reads, so one pair of settings serves both. A header given as
    /// `OTEL_EXPORTER_OTLP_HEADERS` wins over it.
    fn auth_headers(&self) -> HashMap<String, String> {
        let user = not_blank(self.basic_auth_username.as_deref());
        let password = self
            .basic_auth_password
            .as_ref()
            .filter(|password| !password.expose_secret().trim().is_empty());
        match (user, password) {
            (Some(user), Some(password)) => HashMap::from([(
                "authorization".to_owned(),
                utils::basic_auth::header_value(user, password)
                    .expose_secret()
                    .to_owned(),
            )]),
            _ => HashMap::new(),
        }
    }

    fn service_name(&self) -> Option<&str> {
        not_blank(self.service_name.as_deref())
    }
}

/// The W3C `traceparent` of the current span, for a request that should continue its trace; none
/// when traces are off or no span is current.
pub fn traceparent() -> Option<String> {
    let context = tracing::Span::current().context();
    let span = context.span();

    utils::traceparent::header_value(span.span_context())
}

fn not_blank(value: Option<&str>) -> Option<&str> {
    value.map(str::trim).filter(|value| !value.is_empty())
}

impl Drop for Telemetry {
    fn drop(&mut self) {
        // The logger may be gone by now, so a failure goes to standard error.
        if let Some(tracer) = &self.tracer
            && let Err(error) = tracer.shutdown()
        {
            eprintln!("traces could not be sent at exit: {error}");
        }
        if let Some(meter) = &self.meter
            && let Err(error) = meter.shutdown()
        {
            eprintln!("metrics could not be sent at exit: {error}");
        }
    }
}

/// A layer for an axum or tower server: one span for each request, and the request metrics.
/// Neither the span nor the events name the request's path or query (see [`MethodOnlySpan`]).
pub fn http_trace() -> TraceLayer<
    SharedClassifier<ServerErrorsAsFailures>,
    MethodOnlySpan,
    DefaultOnRequest,
    RecordOnResponse,
> {
    TraceLayer::new_for_http()
        .make_span_with(MethodOnlySpan)
        .on_response(RecordOnResponse)
}
