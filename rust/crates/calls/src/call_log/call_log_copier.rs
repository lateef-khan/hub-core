use std::sync::Arc;
use std::time::Duration;

use chrono::TimeDelta;
use goto::GoToClient;
use goto::models::CallReport;

use super::CallLogOptions;
use super::CallLogResult;
use super::utils::call_log_note;
use crate::Error;
use crate::company_lines::CompanyLines;
use crate::pause::Pause;
use crate::phone_desk::{PhoneContact, PhoneDesk};
use crate::utils::display_phone;

/// How far GoTo's clock and Chatwoot's may disagree.
const CLOCK_DRIFT: TimeDelta = TimeDelta::hours(1);

/// Copies one GoTo call into Chatwoot.
#[derive(Debug)]
pub struct CallLogCopier {
    goto: GoToClient,
    lines: Arc<CompanyLines>,
    desk: PhoneDesk,
    options: CallLogOptions,
    pause: Pause,
}

impl CallLogCopier {
    pub fn new(
        goto: GoToClient,
        lines: Arc<CompanyLines>,
        desk: PhoneDesk,
        options: CallLogOptions,
        pause: Pause,
    ) -> Self {
        Self {
            goto,
            lines,
            desk,
            options,
            pause,
        }
    }

    /// Copies one call. `call_id` is the call's `conversationSpaceId`.
    pub async fn copy(&self, call_id: &str) -> Result<CallLogResult, Error> {
        if self.search_finds_note(call_id).await {
            return Ok(CallLogResult::AlreadyCopied);
        }
        let Some(report) = self.read_when_ready(call_id).await? else {
            return Ok(CallLogResult::NotReady);
        };
        if !call_log_note::is_worth_logging(&report) {
            return Ok(CallLogResult::Skipped);
        }
        let Some(outside) = &report.outside else {
            return Ok(CallLogResult::Skipped);
        };
        let number = &outside.number;

        let contact = match self.desk.find_contact(number).await? {
            Some(contact) => contact,
            None => {
                self.desk
                    .create_contact(&display_phone(number), number)
                    .await?
            }
        };
        let conversation_id = match self.desk.inbox_conversation(contact.id).await? {
            Some(id) => id,
            None => self.start_conversation(call_id, &contact).await?,
        };

        let source_id = call_log_note::source_id(call_id);
        if self
            .desk
            .has_note(
                conversation_id,
                &source_id,
                &call_log_note::marker(call_id),
                report.created - CLOCK_DRIFT,
            )
            .await?
        {
            return Ok(CallLogResult::AlreadyCopied);
        }

        let brand = match &report.company_line {
            Some(line) => self.find_brand(call_id, line).await,
            None => None,
        };
        let note = call_log_note::write(&report, brand.as_deref(), self.options.time_zone);
        self.desk
            .post_note(conversation_id, &note, Some(&source_id))
            .await?;
        Ok(CallLogResult::Copied)
    }

    /// The search only saves reading the call from GoTo; `has_note` still stops a second note,
    /// so a search that fails is no reason to stop the copy.
    async fn search_finds_note(&self, call_id: &str) -> bool {
        match self
            .desk
            .has_call_note(&call_log_note::marker(call_id))
            .await
        {
            Ok(found) => found,
            Err(error) => {
                tracing::warn!(
                    %error,
                    "Call log could not search for call {call_id}'s note; the conversation is checked instead."
                );
                false
            }
        }
    }

    /// Starts the call's conversation, and resolves it only when Chatwoot really created it.
    async fn start_conversation(
        &self,
        call_id: &str,
        contact: &PhoneContact,
    ) -> Result<u64, Error> {
        let source_id = match &contact.source_id {
            Some(source_id) => source_id.clone(),
            None => self.desk.add_contact_to_inbox(contact.id).await?,
        };
        let (conversation_id, fresh) = self
            .desk
            .create_conversation(contact.id, &source_id)
            .await?;
        if !fresh {
            tracing::warn!(
                "Chatwoot answered the create with an existing conversation; not resolving it. Conversation {conversation_id}, call {call_id}."
            );
            return Ok(conversation_id);
        }

        let mut failure = None;
        for wait in
            std::iter::once(Duration::ZERO).chain(self.options.resolve_waits.iter().copied())
        {
            if !wait.is_zero() {
                self.pause.wait(wait).await;
            }
            match self.desk.resolve_conversation(conversation_id).await {
                Ok(()) => return Ok(conversation_id),
                Err(error) => failure = Some(error),
            }
        }
        if let Some(error) = failure {
            tracing::warn!(
                %error,
                "Call log could not resolve conversation {conversation_id} for call {call_id}; its note is posted anyway."
            );
        }
        Ok(conversation_id)
    }

    /// The brand only dresses the note, so a failed read of GoTo's lines leaves it out.
    async fn find_brand(&self, call_id: &str, line: &str) -> Option<String> {
        match self.lines.find_brand(line).await {
            Ok(brand) => brand,
            Err(error) => {
                tracing::warn!(
                    %error,
                    "Call log found no brand for call {call_id}; its note goes without one."
                );
                None
            }
        }
    }

    /// A live event can come before GoTo has the report, so a missing one is asked for again.
    async fn read_when_ready(&self, call_id: &str) -> Result<Option<CallReport>, Error> {
        for wait in std::iter::once(Duration::ZERO).chain(self.options.report_waits.iter().copied())
        {
            if !wait.is_zero() {
                self.pause.wait(wait).await;
            }
            if let Some(report) = self.goto.call_reports().get(call_id).await? {
                return Ok(Some(report));
            }
        }
        Ok(None)
    }
}
