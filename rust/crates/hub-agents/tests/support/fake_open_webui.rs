use futures_util::{SinkExt, StreamExt};
use tokio::io::{AsyncReadExt, AsyncWriteExt};
use tokio::net::{TcpListener, TcpStream};
use tokio_tungstenite::accept_async;
use tokio_tungstenite::tungstenite::Message;

/// The password the stand-in signs the hub account in with.
pub const PASSWORD: &str = "the-hubs-password";
/// The only token its socket takes as a user's.
const JWT: &str = "signed-in.token";

/// Open WebUI as far as the program's start needs it, on one port as in production: the sign-in
/// over HTTP, and the socket where `user-join` is answered with the user for the sign-in token
/// and with nothing for any other. Any other HTTP call is answered 404.
pub struct FakeOpenWebUi {
    pub url: String,
}

impl FakeOpenWebUi {
    pub async fn start() -> Self {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        tokio::spawn(async move {
            while let Ok((stream, _)) = listener.accept().await {
                tokio::spawn(serve(stream));
            }
        });
        Self { url }
    }
}

async fn serve(stream: TcpStream) {
    let mut first = [0u8; 4];
    if stream.peek(&mut first).await.is_err() {
        return;
    }
    if first == *b"GET " {
        // A websocket upgrade is a GET too; a plain GET is not answered by this stand-in.
        let mut head = [0u8; 512];
        let read = stream.peek(&mut head).await.unwrap_or(0);
        if String::from_utf8_lossy(&head[..read]).contains("/ws/socket.io/") {
            socket(stream).await;
            return;
        }
    }
    http(stream).await;
}

async fn http(mut stream: TcpStream) {
    let mut received = Vec::new();
    let mut chunk = [0u8; 4096];
    let body = loop {
        let Ok(read) = stream.read(&mut chunk).await else {
            return;
        };
        if read == 0 {
            return;
        }
        received.extend_from_slice(&chunk[..read]);
        let text = String::from_utf8_lossy(&received).into_owned();
        let Some((head, body)) = text.split_once("\r\n\r\n") else {
            continue;
        };
        let wanted: usize = head
            .lines()
            .find_map(|line| {
                line.to_lowercase()
                    .strip_prefix("content-length:")
                    .map(|n| n.trim().parse().unwrap_or(0))
            })
            .unwrap_or(0);
        if body.len() >= wanted {
            break (
                head.lines().next().unwrap_or_default().to_owned(),
                body.to_owned(),
            );
        }
    };
    let (line, body) = body;
    let (status, answer) = if line.starts_with("POST /api/v1/auths/signin")
        && body.contains(&format!(r#""password":"{PASSWORD}""#))
    {
        ("200 OK", format!(r#"{{"token":"{JWT}"}}"#))
    } else if line.starts_with("POST /api/v1/auths/signin") {
        ("400 Bad Request", r#"{"detail":"incorrect"}"#.to_owned())
    } else {
        ("404 Not Found", "{}".to_owned())
    };
    let response = format!(
        "HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{answer}",
        answer.len()
    );
    let _ = stream.write_all(response.as_bytes()).await;
}

async fn socket(stream: TcpStream) {
    let Ok(mut ws) = accept_async(stream).await else {
        return;
    };
    let open = r#"0{"sid":"lv_VI97HAXpY6yYWAAAC","upgrades":[],"pingInterval":25000,"pingTimeout":20000,"maxPayload":1000000}"#;
    if ws.send(Message::text(open)).await.is_err() {
        return;
    }
    while let Some(Ok(Message::Text(text))) = ws.next().await {
        if text.starts_with("40") {
            let _ = ws
                .send(Message::text(r#"40{"sid":"wZX3oN0bSVIhsaknAAAI"}"#))
                .await;
        } else if let Some(join) = text.strip_prefix("42") {
            let id: String = join.chars().take_while(char::is_ascii_digit).collect();
            let answer = if join.contains(JWT) {
                r#"[{"id":"u1","name":"hub"}]"#
            } else {
                "[]"
            };
            let _ = ws.send(Message::text(format!("43{id}{answer}"))).await;
        }
    }
}
