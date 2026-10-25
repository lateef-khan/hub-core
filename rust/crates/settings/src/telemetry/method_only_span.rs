use http::Request;
use tower_http::trace::MakeSpan;
use tracing::Span;

/// Makes the span for one request with only its method. The path and query are left out on
/// purpose: a webhook path or a sign-in callback query can hold a secret, and the span goes to
/// the log and to the trace store.
#[derive(Debug, Clone, Copy, Default)]
pub struct MethodOnlySpan;

impl<B> MakeSpan<B> for MethodOnlySpan {
    fn make_span(&mut self, request: &Request<B>) -> Span {
        tracing::info_span!("request", method = %request.method())
    }
}
