//! What GoTo sends, read into plain structs. GoTo leaves out any field it has nothing to say
//! about, so each struct is read field by field instead of derived.

mod call;
mod call_line;
mod call_report;
mod channel;
mod line_owner;
mod outside_party;
mod report_staff;
mod report_summary;
mod report_summary_page;

pub use call::Call;
pub use call_line::CallLine;
pub use call_report::CallReport;
pub use channel::Channel;
pub use line_owner::LineOwner;
pub use outside_party::OutsideParty;
pub use report_staff::ReportStaff;
pub use report_summary::ReportSummary;
pub use report_summary_page::ReportSummaryPage;
