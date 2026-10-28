use std::sync::Arc;

use open_webui::Error;

use super::Call;
use super::utils::pieces::pieces;
use crate::assistant::Assistant;
use crate::live::AppendKind;

const COULD_NOT_ANSWER: &str =
    "The backend could not answer. Say sorry, and ask the caller to try again.";

impl Call {
    /// Asks the model what the caller said and reads the answer through the voice. With no
    /// delegation (the program asked on its own) the answer is plain commentary. Gives the id
    /// of the last append, which the voice acknowledges when it has read it.
    pub(crate) async fn delegate<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        delegation: Option<String>,
        words: String,
    ) -> Option<String> {
        // A caller who hangs up has no use for the answer.
        let answer = tokio::select! {
            answer = self.ask(assistant, &words) => Some(answer),
            () = self.closed() => None,
        };
        self.state().open_asks -= 1;
        let answer = answer?;

        let text = match answer {
            Ok(text) => text,
            Err(error) => {
                tracing::warn!(call = self.key, %error, "the backend could not answer");
                COULD_NOT_ANSWER.to_owned()
            }
        };
        let mut last = None;
        for piece in pieces(&text) {
            last = Some(
                self.out
                    .append(AppendKind::Commentary, delegation.as_deref(), &piece),
            );
        }
        self.finish_ending(last.clone()).await;
        last
    }

    async fn ask<A: Assistant>(&self, assistant: &Arc<A>, words: &str) -> Result<String, Error> {
        let _turn = self.ask_turn.lock().await;
        let chat = {
            let mut chat = self.chat.lock().await;
            match &*chat {
                Some(chat) => chat.clone(),
                None => chat.insert(assistant.open_chat(&self.title).await?).clone(),
            }
        };
        Ok(assistant.ask(&chat, words).await?.text)
    }
}
