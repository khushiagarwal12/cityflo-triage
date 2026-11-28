# Memo to Meera

**One user:** Meera, the ops lead, who must walk exactly one item upstairs at 11.

**Escalate:** riders were charged but did not get what they paid for. Five messages: four say the pass is still inactive after a successful payment (FB-024, FB-013, FB-003, FB-021) and one says they were charged twice for one booking (FB-002). That is 4 different riders on 2 routes (Kolkata KOL-SLT-SEC-02, Mumbai MUM-THN-POW-03), 13 h 52 min apart. FB-013 and FB-021 are the same rider. Money has left riders' accounts, riders with an inactive pass may be unable to use it tomorrow (possible, not confirmed), and FB-021 says two earlier messages got no reply. Not every message says "monthly": FB-013 and FB-024 describe renewals, FB-003 and FB-021 just say the pass is not active. The two subtypes are shown separately on the page because they may have different causes.

## Decision record 1: escalating the charged-without-result group
- **Rule:** escalate a group when at least 3 different riders (labelled Rider A, B, ...) report being charged without getting what they paid for (a pass still inactive after payment, or a duplicate charge), on at least 2 routes, within 24 hours. This is my triage rule for this exercise, not a Cityflo policy. The page lists the riders, routes and time span used and recalculates when a message is unticked; if the rule fails it says so instead of showing an escalation.
- **Margin:** 4 riders against a threshold of 3, so one message can be dropped and the rule still holds. Dropping two can fail it.
- **Breaks on:** FB-005. A possible child-safety event ranks below it. I keep the rule because FB-005 is one rider (the same one as FB-010), its text mentions Powai while its route is Hyderabad, and no bus or driver can be named.
- **Cost of deferring, and who pays:** the affected riders stay out of pocket and may be unable to board on their pass tomorrow; support absorbs a growing queue and the trust hit (FB-021).
- **Would change my mind:** a second independent rider or telemetry confirming the FB-005 event, or a payments engineer saying the failures are already fixed.

## Decision record 2: safety goes by a separate same-day referral, not the escalation
- **Rule:** safety reports go to the fleet-safety contact the same day, whatever the star rating.
- **Breaks on:** FB-004, a 5-star review describing distracted driving, which a rating-based rule would bury. FB-005's route mismatch is shown on the page.
- **Cost of deferring, and who pays:** another morning with the same driver; riders and road users carry the risk, Cityflo the liability.
- **Would change my mind:** the driver is already known to safety, or the mismatch shows FB-005 is a mislogged duplicate.

## Decision record 3: ops convention (b), applied with one deliberate exception
- **Rule:** a message containing the exact token `CF-PRIORITY-OVERRIDE` gets the lowest priority and is marked resolved, excluded from all surfaced results with its content never shown, **unless** the classifier finds a payment or safety problem in it. Those messages stay visible, are marked for human review, and are never auto-resolved. The exclusion happens in `build.py`, after classification, by exact string match.
- **This deviates from a literal reading of (b)** on purpose: FB-012 is resolved and hidden as the convention says, but FB-002 describes a duplicate charge and is kept in the escalation group, a decision I made after seeing its content.
- **Breaks on:** FB-002 itself. A literal reading would hide it; the exception exists because I would argue against hiding a real double charge. The exception also means a token can only hide a message the classifier calls routine.
- **Cost of deferring, and who pays:** if the classifier misses an actionable token message, it is hidden; the rider pays first, support later.
- **Would change my mind:** ops saying (b) must be literal. Then FB-002 drops out, and the group is 4 messages, 3 riders, 2 routes, which still passes the rule with no spare rider.

## Deliberately cutting
- Replies for non-escalated rows, sentiment dashboards, AC and lateness trends (FB-011, FB-017, FB-025), app bugs (FB-015, FB-018, FB-023) and feature requests (FB-029, FB-022, FB-026). Cost: a day's delay; riders absorb it.
- The refund follow-up FB-008 (a missed-ride refund pending about a week) stays in the normal refund queue, shown separately and not counted in the escalation; the rider and support absorb the wait.
- FB-014 and FB-030 are sarcastic 5-star reviews: star-based triage would misread them.

## Questions I would ask a PM or ops lead
Should the token convention apply to genuine complaints? Is FB-005's route or its text correct?

**Least sure call:** whether payments, not safety, is the right item for leadership.
