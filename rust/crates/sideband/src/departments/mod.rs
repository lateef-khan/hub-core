//! The check at start that every department's extension exists. The phone system answers 204 to
//! a transfer to an extension it does not have, and the caller is lost.

mod departments_error;

use crate::phone_file::{PhoneFile, is_dialable};
use crate::phone_system::PhoneSystem;

pub use departments_error::DepartmentsError;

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
