/**
 * How often the socket says the visitor is still here. Chatwoot forgets a presence after 20
 * seconds, and each refresh is answered with a `presence.update` for staff.
 */
export const PresenceSeconds = 20;
