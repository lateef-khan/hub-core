//! A scripted caller for the dev tool `test-caller`: a direct GPT-Live session that plays
//! recorded lines, served by the same [`Call`](crate::call::Call) code as a real call.

mod direct_leg;
mod no_phone_system;
mod play;
mod run;
mod utils;

pub use direct_leg::DirectLeg;
pub use no_phone_system::NoPhoneSystem;
pub use run::{CallerOptions, run_scripted_call};
pub use utils::script::parse_scripts;
