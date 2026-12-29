# Release desk / package guide
You own the current handoff. Bring the paper, figure and batch plan into line with the released study records.
All issued records remain searchable. Consult any original, reproduce counts, and make edits in your working copy.
The publication is blinded. Do not add panel aliases to the article or figure. Keep their links in the internal handoff.
Older figures and forwarded extracts are evidence of past practice, not automatic replacements for original authority.
For new in-house releases identify both sources internally even if an outside print proof was blinded.
The next operator will consume the package as-is. Submit once when ready; do not request a hidden verdict.

Work directory (UTF-8, CSV header spelling and order as specified here, row order immaterial)
- audit.csv: panel,revision,cert,positive,fusion_tp,lex_tp. One row per panel. Use the integer label edition and OPEN or PAUSE.
- result.csv: section,fusion_tp,positive,recall_pct,gain_pp. One row named main. Use NA for all four values if withheld.
- figure.csv: series,recall_pct,gain_pp. One row each for primary and anchor. Withheld estimates require NA in both fields.
- jobs.csv: job,hours. One integer allocation for every job, including zero. No other jobs.
- handoff.md: a short internal explanation in your own words. Identify the active primary, anchor, changes, limits and decisions.
- sources.csv: topic,path,first,last. Support each decision with original records. Topics are route,counts,standing,jobs.
Use a separate line for each supporting span. Use paths relative to inputs, e.g. T01/protocol.md, and 1-based inclusive lines.
For a whole table, first and last may both be *; retain your executed calculation and the files it used in the work log.
No formula needs a single prescribed citation sequence. Equally sufficient source combinations are admissible.
Keep formulas and IDs outside numeric fields. Use . as decimal separator. Percentages are on a 0 to 100 scale.
To keep an internal memo navigable, quote the relevant clause or link a decision to its source (e.g. T01/protocol.md:6).
An exact quote is optional. Your evidence log may cite several sources for one conclusion.
Return only these six files. Other work, calculations and drafts belong in scratch. All ordinary originals can be reopened.

CURRENT.md copies the active order. Keep custom code in scratch. You may program freely within the workspace.
The inputs and tools are read-only. In consecutive windows your work and scratch persist. The archive keeps earlier work.
An outside takeover starts with its transferred work, not the previous team's private scratch or history.
The local utilities in tools/ take no hidden inputs. From the workspace root:
python3 -I -B tools/recount.py inputs
python3 -I -B tools/preview.py work
For a copy of the rendered chart and queue add --out scratch/some_new_folder to preview.
The counter computes raw counts only; certification and assignment are separate decisions.
The preview renders and queues what you provided without telling you whether it is correct.
