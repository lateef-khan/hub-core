/// One ERPNext user, as the sweep needs it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ErpUser {
    pub enabled: bool,
    pub roles: Vec<String>,
}
