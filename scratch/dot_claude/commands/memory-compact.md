---
description: Compact this project's memory (retire finished project memories, merge overlaps, shorten the index)
---

Compact this project's auto memory: the folder this session loaded `MEMORY.md` from. If it loaded
none, say so and stop. The index loads into every session, so it should hold only what will matter
again.

1. Back up the folder to the session scratchpad first.
2. Read every memory of type `project`. Keep it only if the work is still open. Otherwise:
   - turn its durable part (a recipe, gotcha, decision, or setting) into a `reference` or `user`
     memory with the history stripped out, or
   - delete it if nothing in it will matter again. If there is a task ledger, make sure it has a line
     for that task first.

   Fold a lesson worth keeping into the closest existing memory instead of creating a new file.
3. Merge memories that cover the same subject. Delete any memory that turned out to be wrong, or
   that a newer one supersedes. A path or setting missing on this machine doesn't make a memory
   about another machine wrong.
4. Shrink bloated memories: drop dated recheck logs, narration of what was tried, and anything a
   skill or the project's instructions already say. Keep the fact, the **Why**, and the
   **How to apply**.
5. Keep the conventions:
   - `name:` is the kebab-case form of the filename stem
   - a memory that holds for only one machine names it in its `description`, so that the file is
     clear when it is opened on its own
   - every `[[link]]` uses that form, so repoint links to renamed or deleted memories
   - `(memory: ...)` references in a task ledger, if there is one, must still resolve
6. Rewrite `MEMORY.md` as one line per memory, under about 150 characters, grouped by machine if
   there are several, then by type. Aim for under 140 lines, mostly by merging related memories.
   Every file must be indexed, and nothing should be indexed that doesn't exist.
7. Report the before and after index size, plus what was retired, merged, and converted.
