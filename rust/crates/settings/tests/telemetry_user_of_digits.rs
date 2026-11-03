// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::telemetry::Telemetry;
use wiremock::matchers::{header, method, path};
use wiremock::{Mock, MockServer, ResponseTemplate};

// Grafana Cloud's instance id, the user name of the sign-in, is all digits. A setting read as a
// number was refused as text, and the whole OpenTelemetry setup fell back to off without a word.
// RFC 7617: the header is `Basic ` and the base64 of `user:password`.
#[test]
fn a_user_name_of_digits_still_signs_in_and_sends_traces() {
    Jail::expect_with(|jail| {
        let runtime = tokio::runtime::Runtime::new().unwrap();
        runtime.block_on(async {
            let collector = MockServer::start().await;
            Mock::given(method("POST"))
                .and(path("/otlp/v1/traces"))
                .and(header(
                    "authorization",
                    "Basic MTgxMDE5MTpvcGVuIHNlc2FtZQ==",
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
            jail.set_env("OTEL_BASIC_AUTH_USERNAME", "1810191");
            jail.set_env("OTEL_BASIC_AUTH_PASSWORD", "open sesame");

            let telemetry = Telemetry::start("probe", std::io::stderr).unwrap();
            assert!(telemetry.is_on());
            tracing::info_span!("one request").in_scope(|| tracing::info!("inside"));
            drop(telemetry);
        });
        Ok(())
    });
}
