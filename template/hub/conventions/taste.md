# Taste

When two rules pull apart, pick the code a new reader understands fastest. [PEP 20, Google, Hickey]

## Rules

1. **Same job, same way.** Before you write a client, helper or setup step, find how the code already does
   the job ([shared channels](code.md#shared-channels)). Use it, or change it so it fits. Two ways drift,
   and one breaks. [PEP 20, Beck, Fowler, PragProg, antfu]
2. **Framework first.** Use the framework and the libraries you have before you write your own. Add a
   library only for hard edge cases. Others test and keep their code; ours we keep alone.
   [the framework, McKinley, antfu, Go]
3. **One home for each rule.** A policy (timeout, retry, error text), business rule or shared file lives in
   one place. If changing one copy means changing the other, share it at the second copy. Copies drift.
   [PragProg, Beck, Carmack]
4. **Look-alike code can wait.** Code that only looks the same may stay copied until a third copy shows
   what they share. The wrong abstraction costs more than the copies. [Metz, rule of three, Dodds, Grug]
5. **No code for later.** No option, hook, base class or setting that no caller needs today. It costs upkeep
   now and usually guesses wrong. [Google, Fowler, Beck, antfu]
6. **Small interface, the work behind it.** A shared module holds the policy, so callers do not repeat it,
   and names no caller. A parameter states a fact about the call. When parameters pick which caller's
   branch runs, inline it back. [Ousterhout, Pocock, Metz]
7. **Split by meaning, not by length.** A long function that reads top to bottom is fine. Pull out a piece a
   reader would name; inline a one-caller helper that has none. Jumps between pieces cost more than
   length. [Ousterhout, Carmack, Muratori]
8. **Cut before the PR.** For each piece the diff adds, ask what breaks without it. Keep only what a caller
   or a test needs. Do not cut what you do not understand. [antfu, Osmani, Beck, Grug]

Tidy-ups and scope: [Fix in place, or raise](code.md#fix-in-place-or-raise).

## Examples

| Before | After | Rule |
| --- | --- | --- |
| Four outside-service clients, each with its own timeout and error wrapper. One retried | One `HttpSession` (`hub_erp.shared.http`) | 1, 3, 6 |
| Three provider lists, filled three ways. One showed empty | One fill, at setup | 1, 3 |
| A lint and these pages, copied by hand into a company repo. The copies differ | One copy of each in the kit (`hub/ci/`, `hub/conventions/`) | 3 |
| `retry_post=True` on EasyPost's `HttpSession` | Kept: a fact (a repeated POST is free), not a branch for one caller | 6 |
