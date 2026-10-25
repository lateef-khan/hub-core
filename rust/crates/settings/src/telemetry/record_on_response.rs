use std::time::Duration;

use http::Response;
use tower_http::trace::OnResponse;
use tracing::Span;

/// Records one finished request as the metrics `http_server_requests` (a count by status) and
/// `http_server_request_duration_ms` (a histogram). `tracing-opentelemetry` turns events with
/// these prefixed field names into metrics.
#[derive(Debug, Clone, Copy, Default)]
pub struct RecordOnResponse;

impl<B> OnResponse<B> for RecordOnResponse {
    fn on_response(self, response: &Response<B>, latency: Duration, _span: &Span) {
        tracing::info!(
            monotonic_counter.http_server_requests = 1_u64,
            histogram.http_server_request_duration_ms = latency.as_secs_f64() * 1000.0,
            status = response.status().as_u16(),
            "request done"
        );
    }
}
