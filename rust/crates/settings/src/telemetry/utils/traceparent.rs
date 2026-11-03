use opentelemetry::trace::SpanContext;

/// The `traceparent` header of a span (W3C Trace Context, section 3.2:
/// `version-trace_id-parent_id-trace_flags`). None for a span context that is not valid, which is
/// what a span has when traces are off.
pub(in crate::telemetry) fn header_value(span: &SpanContext) -> Option<String> {
    span.is_valid().then(|| {
        format!(
            "00-{}-{}-{:02x}",
            span.trace_id(),
            span.span_id(),
            span.trace_flags().to_u8()
        )
    })
}

#[cfg(test)]
mod tests {
    use opentelemetry::trace::{SpanContext, SpanId, TraceFlags, TraceId, TraceState};

    use super::header_value;

    // The example of W3C Trace Context, section 3.2.
    #[test]
    fn the_header_is_version_trace_id_parent_id_and_flags() {
        let span = SpanContext::new(
            TraceId::from_hex("4bf92f3577b34da6a3ce929d0e0e4736").unwrap(),
            SpanId::from_hex("00f067aa0ba902b7").unwrap(),
            TraceFlags::SAMPLED,
            true,
            TraceState::default(),
        );

        assert_eq!(
            header_value(&span).as_deref(),
            Some("00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01")
        );
    }

    #[test]
    fn a_span_that_is_not_traced_has_no_header() {
        assert_eq!(header_value(&SpanContext::empty_context()), None);
    }
}
