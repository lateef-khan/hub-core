//! What GoTo sends, as it sends it, and the summaries the SDK reads from it. GoTo leaves out any
//! field it has nothing to say about, so most fields are optional.
//!
//! One odd part must not lose a whole call event or report: a list skips an element it cannot
//! read, a null list reads as empty, and a participant's type or status that cannot be read
//! reads as unknown.

mod call_direction;
mod call_metadata;
mod call_participant;
mod call_party;
mod call_queue;
mod call_report;
mod call_state;
mod call_state_event;
mod caller_outcome;
mod channel;
mod conversation_scope;
mod extension;
mod ivr_call_queue;
mod ivr_system;
mod ivr_system_type;
mod ivr_voicemail;
mod line_owner;
mod line_participant;
mod notification;
mod notification_content;
mod outside_party;
mod participant_status;
mod participant_type;
mod phone_number;
mod phone_number_participant;
mod report_staff;
mod report_summary;
mod report_summary_event;
mod report_summary_item;
mod report_summary_item_page;
mod report_summary_page;
mod summary_party;

pub use call_direction::CallDirection;
pub use call_metadata::CallMetadata;
pub use call_participant::CallParticipant;
pub use call_party::CallParty;
pub use call_queue::CallQueue;
pub use call_report::CallReport;
pub use call_state::CallState;
pub use call_state_event::CallStateEvent;
pub use caller_outcome::CallerOutcome;
pub use channel::Channel;
pub use conversation_scope::ConversationScope;
pub use extension::Extension;
pub use ivr_call_queue::IvrCallQueue;
pub use ivr_system::IvrSystem;
pub use ivr_system_type::IvrSystemType;
pub use ivr_voicemail::IvrVoicemail;
pub use line_owner::LineOwner;
pub use line_participant::LineParticipant;
pub use notification::Notification;
pub use notification_content::NotificationContent;
pub use outside_party::OutsideParty;
pub use participant_status::ParticipantStatus;
pub use participant_type::ParticipantType;
pub use phone_number::PhoneNumber;
pub use phone_number_participant::PhoneNumberParticipant;
pub use report_staff::ReportStaff;
pub use report_summary::ReportSummary;
pub use report_summary_event::ReportSummaryEvent;
pub use report_summary_item::ReportSummaryItem;
pub use report_summary_item_page::ReportSummaryItemPage;
pub use report_summary_page::ReportSummaryPage;
pub use summary_party::SummaryParty;
