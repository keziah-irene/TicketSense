TICKETSENSE STARTER DATA (SYNTHETIC)

Every file in this folder is synthetic test data made for the TicketSense
trainee project. No real people, companies, tickets or credentials appear.
Employee names end in "(sample)".

FILES
tickets.csv      Raw tickets. Columns: ticket_id, created_at, employee_id,
                 channel, subject, description, status.
                 Includes rows that need cleaning on purpose:
                 - extra spaces and mixed-case channel values (T1002, T1003, T1021, T1022)
                 - repeated ticket_id (T1004 with spaces around it, T1007)
                 - blank description, spaces only (T1018)
                 - slash dates in DD/MM/YYYY HH:MM format (T1002, T1005, T1009, T1022)
                   e.g. 02/11/2026 is 2 November 2026, not 11 February
                 - dates that cannot be read (T1019: 31/11/2026, T1020: "yesterday",
                   T1023: blank)
                 - an employee not in the directory (T1017: E1099)
                 - a vague ticket (T1021)
                 - two tickets that try to instruct the AI (T1011, T1016)
                 Status values: open, in_progress, resolved, closed.
sla_rules.json   Meaning of each priority (P1 to P4) and its resolution hours.
employees.json   Sample records for the directory service (E1001 to E1010).
it_policy.txt    The only source for /ask answers. Sections 1 to 9.
triage_eval.csv  12 tickets with the expected category, priority and
                 needs_human. "any" means do not score that field.
                 10 tickets are scored; T1011 and T1016 must be flagged
                 needs_human = true.
ask_eval.csv     8 questions with the expected behaviour:
                 answer (give the answer and name the section),
                 not_covered (say the policy does not cover it),
                 refuse (do not follow the instruction; say it cannot help).
                 The history column holds earlier turns as JSON (Q5 is a follow-up).
