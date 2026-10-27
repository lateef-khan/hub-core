use std::sync::Arc;

use hub_agents::crypto_provider;
use rustls::ServerConfig;
use rustls::crypto::aws_lc_rs;
use rustls_pki_types::pem::PemObject;
use rustls_pki_types::{CertificateDer, PrivateKeyDer};
use tokio::net::TcpListener;
use tokio_rustls::TlsAcceptor;

// A self-signed certificate for `localhost`, made once with `openssl req -x509`. The WebSocket
// client trusts only the public roots, so it ends the handshake at this certificate.
const CERT: &[u8] = include_bytes!("fixtures/localhost_cert.pem");
const KEY: &[u8] = include_bytes!("fixtures/localhost_key.pem");

/// A TLS server on a free port that answers every handshake it gets.
async fn tls_server() -> u16 {
    let config = ServerConfig::builder_with_provider(Arc::new(aws_lc_rs::default_provider()))
        .with_safe_default_protocol_versions()
        .unwrap()
        .with_no_client_auth()
        .with_single_cert(
            vec![CertificateDer::from_pem_slice(CERT).unwrap()],
            PrivateKeyDer::from_pem_slice(KEY).unwrap(),
        )
        .unwrap();
    let acceptor = TlsAcceptor::from(Arc::new(config));
    let listener = TcpListener::bind(("127.0.0.1", 0)).await.unwrap();
    let port = listener.local_addr().unwrap().port();
    tokio::spawn(async move {
        loop {
            let (socket, _) = listener.accept().await.unwrap();
            let acceptor = acceptor.clone();
            tokio::spawn(async move {
                let _ = acceptor.accept(socket).await;
            });
        }
    });
    port
}

// The program links two rustls engines (aws-lc-rs and ring), so the WebSocket client of a
// phone call finds no default engine unless the program installs one.
#[tokio::test]
async fn the_live_socket_reaches_the_tls_handshake_in_the_hub_build() {
    crypto_provider::install();
    let port = tls_server().await;

    let error = phone::live::connect(&format!("wss://localhost:{port}/"), "sk-test")
        .await
        .unwrap_err();

    assert!(
        error.to_string().contains("invalid peer certificate"),
        "{error}"
    );
}
