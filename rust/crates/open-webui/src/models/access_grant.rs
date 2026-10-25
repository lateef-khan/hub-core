use std::collections::HashSet;

use serde::{Deserialize, Serialize};

/// Who may use a model, tool or connection: here always a group with read access.
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct AccessGrant {
    pub principal_type: String,
    pub principal_id: String,
    pub permission: String,
}

impl AccessGrant {
    pub fn group_read(group_id: impl Into<String>) -> Self {
        Self {
            principal_type: "group".into(),
            principal_id: group_id.into(),
            permission: "read".into(),
        }
    }

    /// Whether both lists grant the same things, in any order and however often each is named.
    pub fn same_set(left: &[Self], right: &[Self]) -> bool {
        left.iter().collect::<HashSet<_>>() == right.iter().collect::<HashSet<_>>()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_order_of_grants_does_not_matter() {
        let one = AccessGrant::group_read("g1");
        let two = AccessGrant::group_read("g2");

        assert!(AccessGrant::same_set(
            &[one.clone(), two.clone()],
            &[two.clone(), one.clone()]
        ));
        assert!(!AccessGrant::same_set(
            std::slice::from_ref(&one),
            &[one.clone(), two]
        ));
    }

    // The case the review found: a saved list that names g1 twice does not grant g2.
    #[test]
    fn a_grant_named_twice_does_not_stand_for_another() {
        let one = AccessGrant::group_read("g1");
        let two = AccessGrant::group_read("g2");

        assert!(!AccessGrant::same_set(
            &[one.clone(), one.clone()],
            &[one.clone(), two]
        ));
        assert!(AccessGrant::same_set(&[one.clone(), one.clone()], &[one]));
    }
}
