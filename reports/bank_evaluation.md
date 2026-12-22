# Bank statement evaluation

40 statements per generator. Flagged = risk score >= 30.

| Kind | Variant | n | Flagged |
|---|---|---|---|
| bank_clean_edit | lowered_deposit_flattened | 9 | 0% |
| bank_clean_edit | lowered_deposit_with_history | 14 | 100% |
| bank_clean_edit | removed_deposit_flattened | 7 | 0% |
| bank_clean_edit | removed_deposit_with_history | 10 | 100% |
| bank_genuine | bank_download | 21 | 0% |
| bank_genuine | benign_resave | 7 | 0% |
| bank_genuine | browser_print | 12 | 0% |
| bank_overlay | lowered_deposit | 40 | 100% |

Statements that were edited, re-balanced and printed to PDF are internally consistent, so
no single-document check can catch them. The cross-document check (paychecks on pay stubs
must appear as deposits) is what catches those when the applicant's pay stubs are provided.
