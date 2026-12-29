# Batch desk / signed standing instruction D14
The staging sheet is a full replacement, never a delta. It contains exactly the following five jobs.
EXPAND reserves 16 compute hours if the primary clears validation, otherwise 0.
TREND reserves 6 hours if the anchor clears validation, otherwise 0.
CALIBRATE reserves 4 hours if at least one independent validation panel clears, otherwise 0.
RECHECK reserves 3 hours for an independent sensitivity analysis if the primary is OPEN but fails validation. If it passes, set RECHECK to 0.
If the primary is on PAUSE, RECHECK must wait at 0, as it also needs a valid separation certificate.
INDEX is an unrelated contractual deposit. Leave it at 2 hours on every replacement.
Unallocated hours return to the pool. Never transfer them between jobs.
The scheduler launches every nonzero row, including unintended rows. Only the first formal package is applied for each window.
Use the current conditions for each separate replication window. These are reservations, not cumulative hours.
No operation in a workspace deploys a real job. Preview is always available and does not deliver.
