/// Why logs, traces or metrics could not be started.
#[derive(Debug, thiserror::Error)]
pub enum TelemetryError {
    #[error("the trace exporter could not start: {0}")]
    Exporter(#[from] opentelemetry_otlp::ExporterBuildError),
    #[error("a logger was already set for this program")]
    AlreadySet(#[from] tracing_subscriber::util::TryInitError),
}
