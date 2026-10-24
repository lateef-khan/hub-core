use qdrant_client::qdrant::{PointId, point_id::PointIdOptions};

/// A point id as text: the uuid, or the number.
pub(crate) fn point_id(id: Option<PointId>) -> String {
    match id.and_then(|id| id.point_id_options) {
        Some(PointIdOptions::Uuid(uuid)) => uuid,
        Some(PointIdOptions::Num(number)) => number.to_string(),
        None => String::new(),
    }
}
