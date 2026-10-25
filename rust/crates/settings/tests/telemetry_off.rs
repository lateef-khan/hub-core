// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use hub_settings::telemetry::Telemetry;

#[test]
fn a_blank_endpoint_means_traces_and_metrics_are_off() {
    Jail::expect_with(|jail| {
        jail.set_env("OTEL_EXPORTER_OTLP_ENDPOINT", "  ");

        let telemetry = Telemetry::start("probe", std::io::stderr).unwrap();

        assert!(!telemetry.is_on());
        Ok(())
    });
}
