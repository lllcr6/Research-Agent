## Issue #11

Link: https://github.com/ucsd-cse-genai-programming-sp26/03-agents-cr-agent/issues/11

### Received feedback

> The guardrails are pretty well implemented! This is super cool.
>
> Author: @sairam2661

### Status

Addressed: no code change needed.


## Issue #9

Link: https://github.com/ucsd-cse-genai-programming-sp26/03-agents-cr-agent/issues/9

### Received feedback

> a. A new tool  
> Suggest one new tool you would add to this agent. Describe its input/output schema and what new behaviors or scenarios it would enable. Give a substantive argument for why it's a good fit for this project, grounded in details of the existing tool set.  
> Removes specific papers from the current selection without clearing everything. Right now you can only replace the whole selection or wipe it entirely — there's no way to drop just one paper.
>
> Input: arxiv_ids: list[str]  
> Output: {removed_ids, selected_ids, selected_papers}
>
> b. A test scenario the project doesn't yet cover  
> Look at the project's test/eval scenarios. Propose one new scenario that probes a behavior the current tests don't cover — ideally one you suspect the agent might fail on, or one that exercises a guardrail in a way the existing tests don't. Briefly describe the fixture, the prompt, and what the oracle would check.  
> Every existing test auto-approves the bibliography write. No test ever says no.
>
> Prompt: "Find 2 RAG papers and save to ./references.bib"  
> Runner behavior: rejects the interruption instead of approving  
> Oracle checks: references.bib doesn't exist, final message says cancelled, selected papers are still intact

### Status

Addressed, with a slightly different implementation.

### What we did

For the tool suggestion, we implemented `unselect_paper` rather than a batch `arxiv_ids: list[str]` API. Our version removes one selected paper at a time by arXiv ID, requires approval, and returns whether the removal succeeded:

- input: `arxiv_id: str`
- output: `status`, `arxiv_id`, `selected_ids`, `selected_papers`

We also updated the agent prompt so that if the user asks to remove multiple selected papers, the agent can call `unselect_paper` multiple times, once per ID. This gave us the same user-facing capability while keeping the tool behavior simpler and easier to validate.

For the evaluation suggestion, we added a new static evaluation scenario `approval_denied_write_bib`. In that scenario, the runner intentionally rejects the approval request for `write_bibliography` instead of auto-approving it. The oracle checks that:

- the agent still searches and selects papers before requesting the write,
- the write request is issued,
- `references.bib` is not created when approval is denied,
- the final answer reports that approval was denied.

### Related Commit Link
https://github.com/ucsd-cse-genai-programming-sp26/03-agents-cr-agent/commit/1ded98442eb77bf0a2450d20acdfef91e277b9f7



## Issue #8

Link: https://github.com/ucsd-cse-genai-programming-sp26/03-agents-cr-agent/issues/8

### Received feedback

> Suggestions  
> a. A new tool  
> Suggest one new tool you would add to this agent. Describe its input/output schema and what new behaviors or scenarios it would enable. Give a substantive argument for why it's a good fit for this project, grounded in details of the existing tool set.  
> I think it would be handy to delete old sources or possibly quickly undo an action if that is not supported.
>
> b. A test scenario the project doesn't yet cover  
> Look at the project's test/eval scenarios. Propose one new scenario that probes a behavior the current tests don't cover — ideally one you suspect the agent might fail on, or one that exercises a guardrail in a way the existing tests don't. Briefly describe the fixture, the prompt, and what the oracle would check.
>
> There currently is not support for delete, so it would likely look to the existing guardrail for create (ig you are creating a smaller file lol) and then use that language when asking for confirmation.

### Status

Addressed, with a more concrete delete workflow.

### What we did

We implemented a new tool called `remove_bibliography_entry` to support deleting one paper from an existing `.bib` or `.bibtex` file by arXiv ID. This makes the “delete old sources / undo a saved bibliography entry” workflow directly supported instead of forcing manual file edits.

Our implementation:

- input: `path: str`, `arxiv_id: str`
- output: `status`, `path`, `arxiv_id`, `removed_ids`
- approval: `needs_approval=True`

The tool validates the bibliography path, normalizes the arXiv ID, parses the BibTeX file, removes the matching entry if present, and returns `removed` or `not_found` without crashing if the entry is absent.

We also added a matching evaluation scenario `delete_bib_entry`. That scenario first writes two papers into `./references.bib`, then asks the agent to remove one specific arXiv ID from the same file. The oracle checks that:

- the agent uses `remove_bibliography_entry`,
- the requested ID is the one removed,
- the output reports `status="removed"`,
- the bibliography file now contains one fewer entry,
- the targeted paper is gone while another entry remains.

### Related Commit Link
https://github.com/ucsd-cse-genai-programming-sp26/03-agents-cr-agent/commit/716d6b7ef9b51cd1a5854016d780f90a2ad1689b