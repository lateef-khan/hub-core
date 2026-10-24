use std::sync::{Arc, Mutex};
use std::time::Duration;

use open_webui::Error;
use open_webui::models::{Answer, ChatRef, ToolStarted};
use tokio::sync::mpsc::UnboundedSender;

use super::{TITLE_PREFIX, run};
use crate::assistant::Assistant;

#[derive(Default)]
struct Sweeps(Mutex<Vec<(String, Duration)>>);

impl Assistant for Arc<Sweeps> {
    async fn open_chat(&self, _title: &str) -> Result<ChatRef, Error> {
        unreachable!("the sweep opens no chat")
    }

    async fn ask(
        &self,
        _chat: &ChatRef,
        _question: &str,
        _progress: UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        unreachable!("the sweep asks nothing")
    }

    async fn delete_chat(&self, _chat: &ChatRef) -> Result<(), Error> {
        unreachable!("the sweep deletes through the SDK's sweep")
    }

    async fn title_of(&self, _chat_id: &str) -> Result<String, Error> {
        unreachable!("the sweep reads no title")
    }

    async fn sweep(&self, prefix: &str, idle: Duration) -> Result<usize, Error> {
        self.0.lock().unwrap().push((prefix.to_owned(), idle));
        Ok(0)
    }
}

#[tokio::test(start_paused = true)]
async fn call_chats_are_swept_at_start_and_every_ten_minutes() {
    let sweeps = Arc::new(Sweeps::default());
    let idle = Duration::from_secs(60 * 60);
    let task = tokio::spawn(run(Arc::new(sweeps.clone()), idle));

    tokio::time::sleep(Duration::from_millis(10)).await;
    assert_eq!(sweeps.0.lock().unwrap().len(), 1);

    tokio::time::sleep(Duration::from_secs(1230)).await;
    task.abort();

    let sweeps = sweeps.0.lock().unwrap();
    assert_eq!(sweeps.len(), 3);
    assert!(
        sweeps
            .iter()
            .all(|sweep| *sweep == ("call:".to_owned(), idle))
    );
    assert_eq!(TITLE_PREFIX, "call:");
}
