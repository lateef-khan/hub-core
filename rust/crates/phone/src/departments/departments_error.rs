/// Why the departments cannot be used.
#[derive(Debug, thiserror::Error, PartialEq, Eq)]
pub enum DepartmentsError {
    /// A department's value is no extension. Each is `department: value`.
    #[error("these departments name no extension the phone system can dial: {}", .0.join(", "))]
    NotDialable(Vec<String>),
    /// The phone system does not have the extension. Each is `department: extension`.
    #[error("these departments transfer to an extension the phone system does not have: {}", .0.join(", "))]
    Missing(Vec<String>),
    #[error("could not read the extensions of the phone system: {0}")]
    PhoneSystem(String),
}
