use std::sync::Arc;

use open_webui::Error;
use open_webui::models::ToolStarted;
use tokio::sync::mpsc;

use super::Call;
use super::utils::pieces::pieces;
use crate::assistant::Assistant;
use crate::live::AppendKind;

const COULD_NOT_ANSWER: &str =
    "The backend could not answer. Say sorry, and ask the caller to try again.";

impl Call {
    /// Asks the model what the caller said and reads the answer through the voice. With no
    /// delegation (the program asked on its own) the answer is plain commentary and no
    /// progress is told. Gives the id of the last append, which the voice acknowledges when
    /// it has read it.
    pub(crate) async fn delegate<A: Assistant>(
        self: &Arc<Self>,
        assistant: &Arc<A>,
        delegation: Option<String>,
        words: String,
    ) -> Option<String> {
        let (progress, mut tools) = mpsc::unbounded_channel::<ToolStarted>();
        let teller = {
            let (call, delegation) = (self.clone(), delegation.clone());
            tokio::spawn(async move {
                while let Some(tool) = tools.recv().await {
                    tracing::info!(
                        call = call.key,
                        tool = tool.name,
                        "the backend started a tool"
                    );
                    if let Some(id) = &delegation {
                        call.out.append(
                            AppendKind::Thinking,
                            Some(id),
                            &format!(
                                "The backend is running the tool {}. No answer yet.",
                                tool.name
                            ),
                        );
                    }
                }
            })
        };

        // A caller who hangs up has no use for the answer.
        let answer = tokio::select! {
            answer = self.ask(assistant, &words, progress) => Some(answer),
            () = self.closed() => None,
        };
        // The ask has let go of its end of the channel; the teller tells what is left and stops.
        let _ = teller.await;
        let Some(answer) = answer else {
            self.close_ask();
            return None;
        };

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
        // A plan held while the backend worked goes right after the answer.
        self.close_ask();
        self.finish_ending(last.clone()).await;
        last
    }

    async fn ask<A: Assistant>(
        &self,
        assistant: &Arc<A>,
        words: &str,
        progress: mpsc::UnboundedSender<ToolStarted>,
    ) -> Result<String, Error> {
        let _turn = self.ask_turn.lock().await;
        let chat = {
            let mut chat = self.chat.lock().await;
            match &*chat {
                Some(chat) => chat.clone(),
                None => chat.insert(assistant.open_chat(&self.title).await?).clone(),
            }
        };
        Ok(assistant.ask(&chat, words, progress).await?.text)
    }
}
