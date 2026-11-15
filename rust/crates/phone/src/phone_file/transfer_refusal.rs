/// Why a call cannot be put through to the extension the model asked for.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TransferRefusal {
    /// It is not an extension `transfer.extension_pattern` allows: a number outside the office,
    /// or text that is no number.
    NotAllowed,
    /// It is allowed, but nothing the phone system can dial is set up for it.
    NoLine,
}
