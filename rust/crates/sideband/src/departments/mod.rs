//! The check at start that every department's extension exists. The phone system answers 204 to
//! a transfer to an extension it does not have, and the caller is lost.

use crate::phone_file::{PhoneFile, is_dialable};
use crate::phone_system::PhoneSystem;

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

/// Checks every department against the phone system's extensions.
pub async fn check(phone: &PhoneFile, system: &dyn PhoneSystem) -> Result<(), DepartmentsError> {
    let describe =
        |(department, extension): (&String, &String)| format!("{department}: {extension}");

    let not_dialable: Vec<String> = phone
        .departments
        .iter()
        .filter(|(_, extension)| !is_dialable(extension.trim()))
        .map(describe)
        .collect();
    if !not_dialable.is_empty() {
        return Err(DepartmentsError::NotDialable(not_dialable));
    }
    if phone.departments.is_empty() {
        return Ok(());
    }

    let extensions = system
        .extension_numbers()
        .await
        .map_err(DepartmentsError::PhoneSystem)?;
    let missing: Vec<String> = phone
        .departments
        .iter()
        .filter(|(_, extension)| !extensions.contains(extension.trim()))
        .map(describe)
        .collect();
    if missing.is_empty() {
        Ok(())
    } else {
        Err(DepartmentsError::Missing(missing))
    }
}

#[cfg(test)]
mod tests;
