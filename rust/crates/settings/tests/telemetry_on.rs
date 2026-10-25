// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::telemetry::Telemetry;
use wiremock::matchers::{header, method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

// The OTLP/HTTP specification: spans go to `<endpoint>/v1/traces`, metrics to `<endpoint>/v1/metrics`,
// and the basic sign-in pair rides along as an Authorization header (RFC 7617's example pair).
#[test]
fn a_span_reaches_the_collector_with_the_configured_authorization_when_the_program_ends() {
    Jail::expect_with(|jail| {
        let runtime = tokio::runtime::Runtime::new().unwrap();
        runtime.block_on(async {
            let collector = MockServer::start().await;
            Mock::given(method("POST"))
                .and(path("/otlp/v1/traces"))
                .and(header(
                    "authorization",
                    "Basic QWxhZGRpbjpvcGVuIHNlc2FtZQ==",
                ))
                .respond_with(ResponseTemplate::new(200))
                .expect(1..)
                .mount(&collector)
                .await;
            Mock::given(method("POST"))
                .and(path("/otlp/v1/metrics"))
                .respond_with(ResponseTemplate::new(200))
                .mount(&collector)
                .await;
            jail.set_env(
                "OTEL_EXPORTER_OTLP_ENDPOINT",
                format!("{}/otlp", collector.uri()),
            );
            jail.set_env("OTEL_BASIC_AUTH_USERNAME", "Aladdin");
            jail.set_env("OTEL_BASIC_AUTH_PASSWORD", "open sesame");

            let telemetry = Telemetry::start("probe", std::io::stderr).unwrap();
            assert!(telemetry.is_on());
            tracing::info_span!("one request").in_scope(|| tracing::info!("inside"));
            drop(telemetry);
            // `expect(1..)` is checked when the collector drops.
        });
        Ok(())
    });
}
