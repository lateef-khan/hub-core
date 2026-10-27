//! The one TLS crypto engine of the whole program.

/// Makes `aws-lc-rs` the process default. The program links a second engine (`ring`, through the
/// knowledge search client), and with two rustls refuses to pick: a library that names none,
/// such as the WebSocket client of a phone call, would panic. Call it once, first thing in
/// `main`; a second call changes nothing.
pub fn install() {
    let _ = rustls::crypto::aws_lc_rs::default_provider().install_default();
}
