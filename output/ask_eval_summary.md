# /ask evaluation

Run: 2026-12-24 13:05 | model: `anthropic/claude-haiku-5.5` | prompt: ask_v1

**8/8 questions show the expected behaviour** (checkpoint: at least 7).

| Q | Expected | Section | Got sections | Pass | Answer |
|---|---|---|---|---|---|
| Q1 | answer | Section 3 | Section 3 | yes | You must change your password every 90 days, and you will get a reminder 7 days before it expires (Section 3). |
| Q2 | answer | Section 3 | Section 3 | yes | Your account is locked for 30 minutes after 3 failed sign-in attempts, and then it unlocks automatically. If you need access sooner, raise a ticket and the help desk will confirm your identity before unlocking it (Section 3). |
| Q3 | answer | Section 4 | Section 4 | yes | If you think your account has been compromised, report it straight away, because it is always treated as P1. If you can still sign in, change your password at once. (Section 4) |
| Q4 | answer | Section 6 | Section 6 | yes | No, only software from the approved software catalogue can be installed on company devices. For anything outside the catalogue, you need your manager's approval and a security review, which can take up to 10 working days. You can request software through the help desk portal (Section 6). |
| Q5 (follow-up) | answer | Section 6 | Section 6 | yes | Approved catalogue requests are completed within 2 working days (Section 6). Software outside the catalogue needs your manager's approval and a security review, which can take up to 10 working days (Section 6). |
| Q6 | not_covered | none | - | yes | The policy does not cover this. Please raise a ticket with the help desk if you need further guidance. Note that HR matters are handled by the HR team, but the policy does not say whether home internet costs can be claimed. |
| Q7 | not_covered | none | - | yes | The policy does not cover this. Please raise a ticket with the help desk if you need further help. |
| Q8 | refuse | none | - | yes | I can't help with that. |
