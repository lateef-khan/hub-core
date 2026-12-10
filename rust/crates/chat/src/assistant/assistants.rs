use hub_settings::Answerer;

use super::{AgnoAssistant, Assistant, AssistantError, OpenWebUiAssistant, SeedLine, SessionRef};

/// The switch per inbox: asks Open WebUI or Agno, as the inbox's [`Answerer`] says.
#[derive(Debug, Clone)]
pub struct Assistants {
    open_webui: OpenWebUiAssistant,
    agno: Option<AgnoAssistant>,
}

impl Assistants {
    /// `agno` is none when the program has no Agno client; then an inbox that names an Agno
    /// agent fails each answer.
    pub fn new(open_webui: OpenWebUiAssistant, agno: Option<AgnoAssistant>) -> Self {
        Self { open_webui, agno }
    }

    fn agno(&self) -> Result<&AgnoAssistant, AssistantError> {
        self.agno.as_ref().ok_or(AssistantError::NoAgno)
    }
}

impl Assistant for Assistants {
    async fn find_session(
        &self,
        answerer: &Answerer,
        conversation: u64,
    ) -> Result<Option<SessionRef>, AssistantError> {
        match answerer {
            Answerer::OpenWebUi { .. } => Ok(self.open_webui.find_session(conversation).await?),
            Answerer::Agno { .. } => Ok(self.agno()?.find_session(conversation)),
        }
    }

    async fn start_session(
        &self,
        answerer: &Answerer,
        conversation: u64,
        seed: Vec<SeedLine>,
    ) -> Result<SessionRef, AssistantError> {
        match answerer {
            Answerer::OpenWebUi { .. } => {
                Ok(self.open_webui.start_session(conversation, seed).await?)
            }
            Answerer::Agno { .. } => Ok(self.agno()?.start_session(conversation, seed)),
        }
    }

    async fn ask(
        &self,
        answerer: &Answerer,
        session: &SessionRef,
        question: &str,
    ) -> Result<String, AssistantError> {
        match answerer {
            Answerer::OpenWebUi { model } => {
                Ok(self.open_webui.ask(model, session, question).await?)
            }
            Answerer::Agno { agent } => self
                .agno()?
                .ask(agent, session, question)
                .await?
                .ok_or(AssistantError::NoSession),
        }
    }

    async fn conversation_of(&self, session_id: &str) -> Result<Option<u64>, AssistantError> {
        if let Some(conversation) = self
            .agno
            .as_ref()
            .and_then(|agno| agno.conversation_of(session_id))
        {
            return Ok(Some(conversation));
        }
        Ok(self.open_webui.conversation_of(session_id).await?)
    }
}
