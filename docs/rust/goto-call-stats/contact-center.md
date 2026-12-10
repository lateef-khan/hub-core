# The Contact Center tools

`queue_callers` and `agent_stats` give the numbers of the Queue caller and Agent performance boards of GoTo's
Contact Center analytics. The feature is in [index.md](index.md).

## What GoTo needs

- The scopes `queue-caller.v1.read` and `cc-analytics.v1.agent-status.read` on the key's OAuth client, on
  GoTo's developer site. A token swapped after they are added carries them; the PAT stays.
- GoTo's Contact Center Complete licence on the account, and a Super Admin or Admin as the key's user.

Without them the two tools answer with what is missing, `/health` says so, and the other four tools work as
before.

## What the numbers mean

They are GoTo's, from its Contact Center Analytics
([reporting terms](https://support.goto.com/connect/help/what-do-the-reporting-terms-mean)). On 2026-12-09
they matched the boards GoTo's admin center exported for that day.

- A **caller** is one visit to one queue, by when it entered the queue. A caller who went through two queues
  counts in each. Each caller has one outcome: **handled** (an agent answered), **abandoned** (hung up while
  waiting), **outflowed customer** (left by a key press), **outflowed system** (the queue's time limit, a full
  queue, or no agents), **outflowed user** (a supervisor picked up, moved or removed the call), **pending
  callback**, or **other** for an outcome GoTo has no group for.
- **Speed of answer** is the wait of handled callers, **time to abandon** the wait of abandoned callers, and
  **wait** the wait of every caller but those who found the queue with no agents. **Agent ring** is how long
  the answering agent's phone rang. **Service level met** counts the handled callers answered within the
  queue's service level, of those it applies to.
- GoTo gives a caller's times in whole seconds, and an average is rounded to the nearest second, as the board
  does. So a talk total can be a few seconds under the board's, which adds milliseconds.
- **Logged in** is available, working and paused time. **Working** is on a call or in wrap-up. **Total
  utilized** is available and working; **utilization** is total utilized over logged in; **occupancy** is
  working over total utilized. A state still going counts up to now.
- **Handled calls** are the queue calls the agent answered. **Talk and hold** is the time connected to callers,
  holds included: GoTo's agent history does not split them. **Handle** time is talk, hold and wrap-up. Seconds
  are cut down to whole ones, as the board does.
- A **missed ring** is a queue call that rang the agent, who let it ring out or declined it. A ring another
  agent answered, or the caller hung up on, is not one. GoTo's analytics have no list of missed rings, so the
  feature reads them from each queue call's detailed report: a line that rang, never answered, and whose ring
  did not stop the moment another line answered or the caller hung up. **Missed ring percent** is missed rings
  over handled calls and missed rings.

## Limits

GoTo's Contact Center reports allow far fewer requests than its other APIs: they answered 429 after about ten
quick requests, then let about one through every five seconds. The feature sends them at most 8 at once and
then 10 a minute, sends each once, and on a 429 tells the person to try again in a minute. They are read with a
POST, which GoTo uses for them; it changes nothing.
