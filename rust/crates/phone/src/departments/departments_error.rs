/// Why the departments, or the failure extension, cannot be used.
#[derive(Debug, thiserror::Error, PartialEq, Eq)]
pub enum DepartmentsError {
    /// A value is no extension. Each is `department: value` or `failure_extension: value`.
    #[error("these name no extension the phone system can dial: {}", .0.join(", "))]
    NotDialable(Vec<String>),
    /// The phone system does not have the extension. Each is `department: extension` or
    /// `failure_extension: extension`.
    #[error("these transfer to an extension the phone system does not have: {}", .0.join(", "))]
    Missing(Vec<String>),
    #[error("could not read the extensions of the phone system: {0}")]
    PhoneSystem(String),
}
