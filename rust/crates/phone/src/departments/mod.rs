//! The check at start that every department's extension, and the failure extension, exists. The
//! phone system answers 204 to a transfer to an extension it does not have, and the caller is lost.

mod departments_error;

use crate::phone_file::{PhoneFile, is_dialable};
use crate::phone_system::PhoneSystem;

pub use departments_error::DepartmentsError;

/// Checks every department, and `transfer.failure_extension`, against the phone system's
/// extensions.
pub async fn check(phone: &PhoneFile, system: &dyn PhoneSystem) -> Result<(), DepartmentsError> {
    let failure = phone
        .transfer
        .failure_extension
        .as_deref()
        .map(|extension| ("failure_extension", extension));
    let listed: Vec<(&str, &str)> = phone
        .departments
        .iter()
        .map(|(department, extension)| (department.as_str(), extension.as_str()))
        .chain(failure)
        .collect();
    let describe = |(name, extension): &(&str, &str)| format!("{name}: {extension}");

    let not_dialable: Vec<String> = listed
        .iter()
        .filter(|(_, extension)| !is_dialable(extension.trim()))
        .map(describe)
        .collect();
    if !not_dialable.is_empty() {
        return Err(DepartmentsError::NotDialable(not_dialable));
    }
    if listed.is_empty() {
        return Ok(());
    }

    let extensions = system
        .extension_numbers()
        .await
        .map_err(DepartmentsError::PhoneSystem)?;
    let missing: Vec<String> = listed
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
