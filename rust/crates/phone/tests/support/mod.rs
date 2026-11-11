#![allow(dead_code)] // each test file uses part of this
//! A call wired to a model, a phone line and a Chatwoot desk that fakes play.

use std::collections::{BTreeMap, HashMap, VecDeque};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use async_trait::async_trait;
use open_webui::Error;
use open_webui::models::{Answer, ChatRef, ToolStarted};
use phone::assistant::Assistant;
use phone::call::{Call, Leg, LegError, Office};
use phone::desk::DeskMessage;
use phone::live::{Connection, LiveEvent, Outbox};
use phone::phone_system::PhoneSystem;
use phone::sip::SipError;
use phone::voice_provider::VoiceProvider;
use serde_json::Value;
use tokio::sync::mpsc::{self, Receiver, Sender};
use tokio::task::JoinHandle;

/// Room in every test queue; no test sends this many before reading.
pub const QUEUE: usize = 1024;

pub fn fixture(name: &str) -> String {
    std::fs::read_to_string(format!("tests/fixtures/{name}.json")).unwrap()
}

/// (chat id, question, variables) of an ask that set chat variables.
pub type AskWithVariables = (String, String, BTreeMap<String, String>);

/// What the fake model does for one `ask`.
pub struct Reply {
    pub delay: Duration,
    /// Tools the model starts before it answers.
    pub tools: Vec<&'static str>,
    pub result: Result<String, Error>,
}

impl Reply {
    pub fn text(text: &str) -> Self {
        Self {
            delay: Duration::ZERO,
            tools: Vec::new(),
            result: Ok(text.to_owned()),
        }
    }

    pub fn slow(text: &str, delay: Duration) -> Self {
        Self {
            delay,
            ..Self::text(text)
        }
    }

    pub fn with_tools(mut self, tools: Vec<&'static str>) -> Self {
        self.tools = tools;
        self
    }

    pub fn failing(error: Error) -> Self {
        Self {
            delay: Duration::ZERO,
            tools: Vec::new(),
            result: Err(error),
        }
    }
}

#[derive(Default)]
struct FakeState {
    /// title -> chat id
    chats: Mutex<HashMap<String, String>>,
    opened: Mutex<Vec<String>>,
    deleted: Mutex<Vec<String>>,
    asked: Mutex<Vec<(String, String)>>,
    /// (question, the reply it went under) of every ask.
    asked_after: Mutex<Vec<(String, Option<String>)>>,
    /// (chat id, question, variables) of every ask that set chat variables.
    asked_with_variables: Mutex<Vec<AskWithVariables>>,
    script: Mutex<VecDeque<Reply>>,
    /// The agents asked when the usual one fails, in order.
    fallbacks: Mutex<Vec<String>>,
    /// The agent each ask went to, in the order they began; None is the usual one.
    asked_agents: Mutex<Vec<Option<String>>>,
    running: AtomicUsize,
    most_running: AtomicUsize,
}

/// Open WebUI, as far as the program uses it. An ask not scripted answers `answer to: <question>`.
#[derive(Clone, Default)]
pub struct FakeAssistant(Arc<FakeState>);

impl FakeAssistant {
    pub fn script(self, replies: Vec<Reply>) -> Self {
        *self.0.script.lock().unwrap() = replies.into();
        self
    }

    pub fn with_fallbacks(self, agents: &[&str]) -> Self {
        *self.0.fallbacks.lock().unwrap() = agents.iter().map(|a| (*a).to_owned()).collect();
        self
    }

    /// The agent each ask went to, in the order they began. None is the usual agent.
    pub fn asked_agents(&self) -> Vec<Option<String>> {
        self.0.asked_agents.lock().unwrap().clone()
    }

    pub fn with_chat(self, title: &str, id: &str) -> Self {
        self.0
            .chats
            .lock()
            .unwrap()
            .insert(title.to_owned(), id.to_owned());
        self
    }

    /// (chat id, question) of every ask, in the order they began.
    pub fn asked(&self) -> Vec<(String, String)> {
        self.0.asked.lock().unwrap().clone()
    }

    /// (question, the reply it went under) of every ask, in the order they began. A reply's id is
    /// `reply to: <question>`; `None` is the start of the chat.
    pub fn asked_after(&self) -> Vec<(String, Option<String>)> {
        self.0.asked_after.lock().unwrap().clone()
    }

    /// (chat id, question, variables) of every ask that set chat variables, in the order they began.
    pub fn asked_with_variables(&self) -> Vec<AskWithVariables> {
        self.0.asked_with_variables.lock().unwrap().clone()
    }

    pub fn questions(&self) -> Vec<String> {
        self.asked()
            .into_iter()
            .map(|(_, question)| question)
            .collect()
    }

    /// The titles of the chats made.
    pub fn opened(&self) -> Vec<String> {
        self.0.opened.lock().unwrap().clone()
    }

    /// The ids of the chats deleted.
    pub fn deleted(&self) -> Vec<String> {
        self.0.deleted.lock().unwrap().clone()
    }

    pub fn most_asks_at_once(&self) -> usize {
        self.0.most_running.load(Ordering::SeqCst)
    }
}

impl FakeAssistant {
    async fn answer(
        &self,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        progress: mpsc::UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.0
            .asked
            .lock()
            .unwrap()
            .push((chat.id.clone(), question.to_owned()));
        self.0
            .asked_after
            .lock()
            .unwrap()
            .push((question.to_owned(), after.map(str::to_owned)));
        let now = self.0.running.fetch_add(1, Ordering::SeqCst) + 1;
        self.0.most_running.fetch_max(now, Ordering::SeqCst);
        let reply = self.0.script.lock().unwrap().pop_front();
        let result = match reply {
            Some(reply) => {
                for tool in reply.tools {
                    let _ = progress.send(ToolStarted { name: tool.into() });
                }
                tokio::time::sleep(reply.delay).await;
                reply.result
            }
            None => Ok(format!("answer to: {question}")),
        };
        self.0.running.fetch_sub(1, Ordering::SeqCst);
        result.map(|text| Answer {
            text,
            reply_id: format!("reply to: {question}"),
        })
    }
}

impl Assistant for FakeAssistant {
    async fn open_chat(&self, title: &str) -> Result<ChatRef, Error> {
        self.0.opened.lock().unwrap().push(title.to_owned());
        let id = format!("chat-{}", title.trim_start_matches("call:"));
        self.0
            .chats
            .lock()
            .unwrap()
            .insert(title.to_owned(), id.clone());
        Ok(ChatRef { id })
    }

    async fn ask(
        &self,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        progress: mpsc::UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.0.asked_agents.lock().unwrap().push(None);
        self.answer(chat, after, question, progress).await
    }

    fn fallback_agents(&self) -> Vec<String> {
        self.0.fallbacks.lock().unwrap().clone()
    }

    async fn ask_as(
        &self,
        agent: &str,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        progress: mpsc::UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.0
            .asked_agents
            .lock()
            .unwrap()
            .push(Some(agent.to_owned()));
        self.answer(chat, after, question, progress).await
    }

    async fn ask_with_variables(
        &self,
        chat: &ChatRef,
        after: Option<&str>,
        question: &str,
        variables: &BTreeMap<String, String>,
        progress: mpsc::UnboundedSender<ToolStarted>,
    ) -> Result<Answer, Error> {
        self.0.asked_with_variables.lock().unwrap().push((
            chat.id.clone(),
            question.to_owned(),
            variables.clone(),
        ));
        self.answer(chat, after, question, progress).await
    }

    async fn delete_chat(&self, chat: &ChatRef) -> Result<(), Error> {
        self.0.deleted.lock().unwrap().push(chat.id.clone());
        Ok(())
    }

    async fn title_of(&self, chat_id: &str) -> Result<String, Error> {
        self.0
            .chats
            .lock()
            .unwrap()
            .iter()
            .find(|(_, id)| id.as_str() == chat_id)
            .map(|(title, _)| title.clone())
            .ok_or_else(|| Error::Api {
                status: 404,
                body: "chat not found".into(),
            })
    }
}

/// The phone line under a call, as far as the program uses it.
#[derive(Clone, Default)]
pub struct FakeLeg {
    hang_ups: Arc<AtomicUsize>,
    transfers: Arc<Mutex<Vec<String>>>,
    /// Makes the next transfer fail with this.
    pub transfer_refused: Arc<Mutex<Option<String>>>,
    /// How long a transfer takes to be answered.
    pub transfer_takes: Arc<Mutex<Duration>>,
    /// When set, a transfer ends the session, as a real one does.
    closes_session: Arc<Mutex<Option<Sender<LiveEvent>>>>,
    pub refused: Arc<Mutex<Option<String>>>,
    /// Set for a sip-refer line: the session does not close by itself after a transfer.
    stays_up_on_transfer: Arc<AtomicBool>,
}

impl FakeLeg {
    /// Makes this a sip-refer line.
    pub fn stays_up_on_transfer(&self) {
        self.stays_up_on_transfer.store(true, Ordering::SeqCst);
    }

    pub fn hang_ups(&self) -> usize {
        self.hang_ups.load(Ordering::SeqCst)
    }

    /// The extensions the call was asked to be put through to.
    pub fn transfers(&self) -> Vec<String> {
        self.transfers.lock().unwrap().clone()
    }

    pub fn session_closes_on_transfer(&self, events: Sender<LiveEvent>) {
        *self.closes_session.lock().unwrap() = Some(events);
    }
}

#[async_trait]
impl Leg for FakeLeg {
    async fn hang_up(&self) -> Result<(), LegError> {
        self.hang_ups.fetch_add(1, Ordering::SeqCst);
        match self.refused.lock().unwrap().clone() {
            Some(why) => Err(LegError(why)),
            None => Ok(()),
        }
    }

    fn ends_on_transfer(&self) -> bool {
        !self.stays_up_on_transfer.load(Ordering::SeqCst)
    }

    async fn transfer(&self, extension: &str) -> Result<(), LegError> {
        self.transfers.lock().unwrap().push(extension.to_owned());
        let takes = *self.transfer_takes.lock().unwrap();
        tokio::time::sleep(takes).await;
        if let Some(why) = self.transfer_refused.lock().unwrap().clone() {
            return Err(LegError(why));
        }
        if let Some(events) = &*self.closes_session.lock().unwrap() {
            let _ = events.try_send(LiveEvent::Closed { reason: None });
        }
        Ok(())
    }
}

/// The office hours, as a test sets them: open unless a test says otherwise. The check takes
/// `delay` (none unless a test says otherwise).
#[derive(Clone)]
pub struct FakeOffice {
    open: Arc<Mutex<Option<bool>>>,
    delay: Arc<Mutex<Duration>>,
}

impl Default for FakeOffice {
    fn default() -> Self {
        Self {
            open: Arc::new(Mutex::new(Some(true))),
            delay: Arc::default(),
        }
    }
}

impl FakeOffice {
    pub fn set(&self, open: Option<bool>) {
        *self.open.lock().unwrap() = open;
    }

    pub fn answer_after(&self, delay: Duration) {
        *self.delay.lock().unwrap() = delay;
    }
}

#[async_trait]
impl Office for FakeOffice {
    async fn is_open(&self) -> Option<bool> {
        let delay = *self.delay.lock().unwrap();
        tokio::time::sleep(delay).await;

        *self.open.lock().unwrap()
    }
}

/// The live API, as far as the program uses it. Every call is recorded; `attach` hands out the
/// connection a test made with [`line`].
#[derive(Default)]
pub struct FakeVoice {
    accepted: Mutex<Vec<(String, String)>>,
    hung_up: Mutex<Vec<String>>,
    referred: Mutex<Vec<(String, String)>>,
    connection: Mutex<Option<Connection>>,
    pub attach_fails: Mutex<bool>,
    pub attach_panics: Mutex<bool>,
}

impl FakeVoice {
    pub fn with_connection(connection: Connection) -> Self {
        Self {
            connection: Mutex::new(Some(connection)),
            ..Self::default()
        }
    }

    /// (call id, instructions) of every accept.
    pub fn accepted(&self) -> Vec<(String, String)> {
        self.accepted.lock().unwrap().clone()
    }

    pub fn hung_up(&self) -> Vec<String> {
        self.hung_up.lock().unwrap().clone()
    }

    pub fn referred(&self) -> Vec<(String, String)> {
        self.referred.lock().unwrap().clone()
    }
}

#[async_trait]
impl VoiceProvider for FakeVoice {
    async fn accept(&self, call_id: &str, instructions: &str) -> Result<(), SipError> {
        self.accepted
            .lock()
            .unwrap()
            .push((call_id.to_owned(), instructions.to_owned()));
        Ok(())
    }

    async fn attach(&self, _call_id: &str) -> Result<Connection, SipError> {
        assert!(!*self.attach_panics.lock().unwrap(), "the socket panicked");
        if *self.attach_fails.lock().unwrap() {
            return Err(SipError::Api {
                status: 500,
                body: "no socket".into(),
            });
        }
        Ok(self
            .connection
            .lock()
            .unwrap()
            .take()
            .expect("a test hands out one connection"))
    }

    async fn hang_up(&self, call_id: &str) -> Result<(), SipError> {
        self.hung_up.lock().unwrap().push(call_id.to_owned());
        Ok(())
    }

    async fn refer(&self, call_id: &str, target_uri: &str) -> Result<(), SipError> {
        self.referred
            .lock()
            .unwrap()
            .push((call_id.to_owned(), target_uri.to_owned()));
        Ok(())
    }
}

/// A live session as a test sees it: `connection` goes to the program, the rest stays here.
pub struct Line {
    pub connection: Connection,
    /// The events the voice sends.
    pub events: Sender<LiveEvent>,
    /// The frames the program sends to the voice.
    pub frames: Receiver<String>,
}

pub fn line() -> Line {
    let (to_voice, frames) = mpsc::channel(QUEUE);
    let (events, from_voice) = mpsc::channel(QUEUE);
    Line {
        connection: Connection {
            outbox: Outbox::new(to_voice),
            events: from_voice,
        },
        events,
        frames,
    }
}

/// A call served in the background, with every channel a test needs to drive and read it.
pub struct Harness {
    pub call: Arc<Call>,
    pub assistant: FakeAssistant,
    pub leg: FakeLeg,
    pub office: FakeOffice,
    pub events: Sender<LiveEvent>,
    pub frames: Receiver<String>,
    pub desk: Receiver<DeskMessage>,
    pub served: JoinHandle<()>,
}

impl Harness {
    pub fn start(assistant: FakeAssistant) -> Self {
        let Line {
            connection,
            events,
            frames,
        } = line();
        let (desk_queue, desk) = mpsc::channel(QUEUE);
        let leg = FakeLeg::default();
        let office = FakeOffice::default();
        let call = Call::new(
            "k1".into(),
            connection.outbox,
            desk_queue,
            Arc::new(leg.clone()),
            Arc::new(office.clone()),
        );
        let served = {
            let (call, assistant, events) =
                (call.clone(), Arc::new(assistant.clone()), connection.events);
            tokio::spawn(async move { call.serve(&assistant, events).await })
        };
        Self {
            call,
            assistant,
            leg,
            office,
            events,
            frames,
            desk,
            served,
        }
    }

    pub fn voice_says(&self, text: &str) {
        self.events
            .try_send(LiveEvent::VoiceWords(text.into()))
            .unwrap();
    }

    pub fn caller_says(&self, text: &str) {
        self.events
            .try_send(LiveEvent::CallerWords(text.into()))
            .unwrap();
    }

    pub fn delegates(&self, id: &str) {
        self.events
            .try_send(LiveEvent::Delegation { id: id.into() })
            .unwrap();
    }

    pub fn closes(&self) {
        self.events
            .try_send(LiveEvent::Closed {
                reason: Some("closed".into()),
            })
            .unwrap();
    }

    /// Lets the call and its tasks run; time is paused, so this is instant.
    pub async fn settle(&self) {
        tokio::time::sleep(Duration::from_millis(10)).await;
    }

    /// Every frame the program has sent the voice so far, as JSON.
    pub fn sent(&mut self) -> Vec<Value> {
        let mut frames = Vec::new();
        while let Ok(frame) = self.frames.try_recv() {
            frames.push(serde_json::from_str(&frame).unwrap());
        }
        frames
    }

    /// Every message for the desk so far.
    pub fn desk_messages(&mut self) -> Vec<DeskMessage> {
        let mut messages = Vec::new();
        while let Ok(message) = self.desk.try_recv() {
            messages.push(message);
        }
        messages
    }

    /// The session closes and the call is over.
    pub async fn end(self) {
        self.closes();
        let _ = self.served.await;
    }
}

/// `(type, delegation_id, content)` of the append frames among `frames`.
pub fn appends(frames: &[Value]) -> Vec<(String, Option<String>, String)> {
    frames
        .iter()
        .filter(|frame| {
            frame["type"]
                .as_str()
                .is_some_and(|t| t.ends_with(".append"))
        })
        .map(|frame| {
            (
                frame["type"].as_str().unwrap().to_owned(),
                frame["delegation_id"].as_str().map(str::to_owned),
                frame["content"].as_str().unwrap().to_owned(),
            )
        })
        .collect()
}

/// A phone file with the inboxes of the other tests and `rest` after them.
pub fn phone_file(rest: &str) -> phone::phone_file::PhoneFile {
    phone::phone_file::PhoneFile::parse(&format!(
        "chatwoot: {{ phone_inbox: 1, hours_inbox: 3 }}\n{rest}"
    ))
    .unwrap()
}

/// Departments sales (1101), service (1102) and operator (1107), put through by `mode`.
pub fn departments(mode: &str) -> phone::phone_file::PhoneFile {
    phone_file(&format!(
        "transfer: {{ mode: {mode} }}\ndepartments:\n  sales: '1101'\n  service: '1102'\n  operator: '1107'\n"
    ))
}

/// The phone system, as far as the program uses it.
#[derive(Default)]
pub struct FakePhone {
    transfers: Mutex<Vec<(String, String)>>,
    extensions: Mutex<std::collections::BTreeSet<String>>,
    pub refuses: Mutex<Option<String>>,
}

impl FakePhone {
    pub fn with_extensions(extensions: &[&str]) -> Self {
        Self {
            extensions: Mutex::new(extensions.iter().map(|e| (*e).to_owned()).collect()),
            ..Self::default()
        }
    }

    /// (GoTo call id, dial string) of every transfer.
    pub fn transfers(&self) -> Vec<(String, String)> {
        self.transfers.lock().unwrap().clone()
    }
}

#[async_trait]
impl PhoneSystem for FakePhone {
    async fn blind_transfer(&self, goto_call_id: &str, dial: &str) -> Result<(), String> {
        self.transfers
            .lock()
            .unwrap()
            .push((goto_call_id.to_owned(), dial.to_owned()));
        match self.refuses.lock().unwrap().clone() {
            Some(why) => Err(why),
            None => Ok(()),
        }
    }

    async fn extension_numbers(&self) -> Result<std::collections::BTreeSet<String>, String> {
        Ok(self.extensions.lock().unwrap().clone())
    }
}
