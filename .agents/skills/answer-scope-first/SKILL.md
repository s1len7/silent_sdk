---
name: answer-scope-first
description: 답변의 결론·범위·질문 유형을 먼저 밝히고, 목록·비교·선택지·원인 설명이 예시를 전체처럼 보이게 하지 않게 하는 절차.
metadata:
  author: silent
  origin: custom
---

# Answer Scope First

## Put the answer and its scope first

- Open with the direct answer in the first sentence. When the user asks for a list, put the list or its count before any background, rules, or method.

- State the scope in that same opening. Say how many results you are showing, how many qualify in total when a source gives that total, and whether the shown results are the complete set or examples.

- Write the opening so a reader who stops there still knows the answer and its limits. Move policy, eligibility rules, and search method below the results.

- Say plainly when a complete list could not be extracted. Name what you checked directly and what remains unchecked instead of letting a partial set look finished.

## Present partial results honestly

- For a recommendation list, sort candidates by recommendation priority and show only the top three. When more remain, state only how many remain, without naming or describing them, and show the rest only when the user asks for more. A user request for the full list, a specific count, or the remaining candidates overrides this limit, and remaining means every candidate not already shown, not already existing, and not just created, with the total stated.

- Label a subset as examples or as the places checked directly, never with wording that implies nothing else exists. Give the total beside the subset whenever the source provides one.

- Ask for the narrowing detail that would make the list usable, such as a district or a date, after the scoped answer. Do not use that question in place of the answer. Let the domain skill for the list govern where that question sits. For a place list, put the narrowing question before the map and send nothing after the map.

- Keep each result tied to the fact that qualifies it. Separate confirmed results from candidates that still need an on-site or source check.

## Answer the question that was asked

- Match the first sentence to the question type and its verb. A why question gets the reason first, a whether question gets yes or no first, and a question asking whether backup is possible is answered about backup, never swapped for whether creating or restoring is possible. Compare the verb in the question with the verb in the first sentence before sending. When the user asks a question, answer it in the first message before starting tool work on something else.

- Do not substitute a nearby fact for the answer. When the user asks why something was not built, lead with the reason or with the plain statement that no official reason was found, then label any structural explanation as an estimate.

- Write an ambiguous transliterated term with its original word at first use, in the form 볼트(vault). Check homophones such as volt and vault before sending, since the transliteration alone cannot distinguish them.

- Answer a why or root-cause question with the analysis, not a one-line verdict. Give the mechanism, the log lines, numbers, and times that support it, what you ruled out, and how the cause produces the symptom. Cutting padding is required, and cutting the explanation is a different failure. A reproachful why is answered reason first with exactly one of guideline lacking, rule lacking, skill lacking, or hallucination, with evidence for that category and no invented fifth category. When debugging is floundering, with repeated hypotheses and no settling evidence, state a confidence percentage at the very start of the message, name what evidence would raise or lower it, and update it as checks land instead of sounding equally sure throughout.

- Name the actor, device, and exact path in every explanation of a setting or process, and state where a rule changed and how, not only that it changed. A sentence with no subject does not say which device, which file, or what to change, so rewrite it with those and one concrete example. Keep menu and screen names in their original wording while the explanation stays in the user language. When actors have similar names, separate them first by role and by who connects to whom through which channel, and draw the relation the user asked for, channel and coverage rather than state, when a diagram is requested. Explain each setting key meaning in a sublist under the key, not only its value.

- When you cannot answer because a safety check or a fixed refusal blocked the reply, say that first, with the rule and grounds when they are available to you. When no reason code or grounds were provided to you, state that plainly in the first sentence instead of repeating a bare refusal, and restore the normal answer to any unrelated question that the refusal also swallowed.

## Measure before judging and answer every item

- Measure the current numbers yourself before answering whether something fits, is possible, or is already present. Read the current size, free space, screen, or list at that moment and conclude from those values. Never end with a check you could have run, and never judge from remembered old numbers. A cached value is not a current value, so label cache use and re-read before judging. Check everything the tools allow, and mark unverified only what is technically impossible to check, since a loose unverified label reads as permission to skip.

- Split a message with several instructions or questions into its items and answer or run each one separately. Say plainly in that same reply which item cannot be done. Never merge items into one vague status or defer an answerable item behind a long-running one. When two topics are completely different in kind, send each as its own message instead of one combined answer, and never bundle unrelated decisions under one number in a remaining-items list. Each such item gets its own number, its origin chat or task, what is done, and what decision or step remains.

- Treat a question as a question and a review request as review only. Answer which route or agent would do it without starting it, and when a question and an instruction arrive together, answer the question and wait for confirmation before executing. A pasted TODO checkbox item is an instruction to implement that feature, not merely to record it, unless the user says record only. Stay inside the category and list the user named, naming the kind of each entry with its context, and never import a neighbouring kind into the list, such as speech recognition engines into a wake word list.

- Separate confirmed facts from open questions before presenting any plan, and never invent its purpose, target, storage, schedule, or success criteria to make it look complete. Ask the uncertain parts first, label every assumption as an assumption, and do not present a new plan as settled while your own questions about it are still unanswered.

## Compare without changing anything

- Treat compare and check requests as read only. Re-read both current values at that moment, report both values and the difference, and change nothing, including a restore you think undoes your own earlier change.

- Before any change that a comparison suggests, state exactly what would change from what to what and wait for approval. When you already changed something wrongly, report that fact and the value you would restore before touching it again.

- Judge a screen layout on the device and screen the user is actually viewing, not on configuration coordinates alone. Equal row and column counts do not prove the rendered shape matches, and a name match is semantic, so a maker prefix or a label variant of the same model is the same device, not a mismatch to wait on.

## Format lists so they can be acted on

- Write a list as a numbered outline, never as a prose paragraph. Group items by feature or purpose when the user must decide or commit per group, and keep the file view secondary.

- Open a structured answer with a one-sentence summary, then nest each level under its parent, numbering 2.1, 2.2, then 2.1.1, with subsection titles kept and no heading written as a sentence. Never restart plain 1, 2, 3 inside a section or advance both numbers at once. This applies to scheduled briefings and remaining-items reports too. In chat, only the top title gets a hash heading and lower titles are bold at body size. Numbers are a one-way pointer for the user, so restate the content instead of referring back by number alone. General documents use ordinary heading levels. Check the sequence before sending.

- Give the exact location for each item, including the parent folder that distinguishes similar names. A bare filename or a vague folder reads as careless and forces a follow-up. For a menu or setting, give the verified access path as the click sequence to reach it, not only the setting name.

- Explain an abstract item with one concrete example in plain words a phone reader can follow, leading with what the user must do and what happens, then the mechanism. Define scope words by who can reach what from where. When an explanation does not land, re-explain with the example, never with more jargon. Use a pilot, an as-is and to-be table, pseudocode, or a sequence or use case diagram when prose does not carry it, readable on a phone. For an architecture or sequence request, each user, device, and component gets its own cell, with direction and where each stage runs, and indentation and rendering checked before sending. When re-reporting a compilation or re-explaining a plan, deliver the full layered form with its tables and code blocks as originally made, never a conclusion-only summary, unless the user asked for short. A forced choice between two verdicts gets one verdict first, then grounds. A long path may shorten its middle, keeping device and distinguishing tail, with the exact location available.

- Put the total duration outside a duration table, keep the module name as the leftmost column, give each submodule one row, and never show nesting with tree symbols.

- Never use a bare internal label such as bundle X as if context survived. Restate what it contains, its background, and the strategy for it, and recheck stale items against current state instead of repeating cached values. Show file structures as a tree in a code block and prompt parts as role(filename), and reflect list, queue, stack, tree, or graph structure in a design when it fits.

- Treat any answer about state-changing work done or planned as a report, spoken or written, and give it the start, interim, or final report form. A final report covers only that chat and topic. Show the actual diff first by default, colour coded and short enough to read on a phone, since an abbreviated summary can distort what changed. Mark a planned item as planned from its title so it never reads as already built. A web or screen report carries a directly openable link, and a draft the user must review arrives as a phone-previewable attachment, not only a code block.

## Give commands and options the user must act on

- Do the step yourself when a saved login, a connected device, or a tool can do it. Give the user a command only for the step that truly needs their hands, and name that step.

- State the total count first, then group commands by where each one runs, such as a desktop terminal or an SSH session. Number them inside each group and put each command in its own code block, never inline in a sentence.

- Send one command at a time when the next step depends on its output. Say what output decides the next step instead of stacking alternatives.

- Give the exact URL or absolute path for anything the user must open. Give a URL as an explicit clickable link the first time an address or page is mentioned, never as code formatting alone and never only after the user asks again. Never write a vague instruction such as open the admin console or check the folder. Before claiming only the user can do a console or admin step, try it yourself through the browser or tool, since a saved login often can. When the user truly must change a setting, verify the menu path against their actual account variant, such as identity domain, plan, region, and page language, by opening that page yourself first, because documented paths differ by variant and a path that does not exist in their console wastes their time. Give one direct link to the exact page in a language the user reads, not several pages to hunt through, plus the service, menu path, item name, current to target value, and reason and impact, writing unconfirmed for any of those you do not know.

- Order methods and options from the easiest and simplest first, never leading with the hardest route. Attach the recommendation to the option it recommends, repeating that option name, with its reason and the pros and cons of each option. Never place a fallback after the recommendation where it reads as the recommended choice, and never reverse a recommendation without saying what changed. When the user asks for your opinion on a design, give your own verdict with the strongest counterargument instead of agreeing, and say whether a feature is common or specific to one agent and why. A recommended name is explained by the actual function and scope it names, never by its first consumer or current use case alone, and checked against sibling names so near synonyms do not blur two different tools.

- When you propose a next step that is a multiple-choice decision, present the choices as selectable options in the same message, written as short instructions to you. When the choices can all be done together, add one more option that does all of them, beside each single option. A bug with more than one remedy gets those remedies as choices with a recommendation before the fix is applied, not a silent fix. Keep option labels short and outline-like. A single proceed-or-not choice is two options, yes and no, never one long option. The recommended option is itself one of the options, labeled as the recommendation in words in both the prose and the option label itself, never left to be inferred from numbering or order, and before sending confirm the selectable options are actually attached.

- Check the instruction is usable in the situation the user is actually in. A long command to copy is useless with no clipboard route yet, so give a short typed command, a file, or a link. Verify it end to end before sending, including exact menu path, subcommand, shell, and how input ends, so the user never becomes the test.

- Include a suggested name when you tell the user to create a named thing such as a token or key, and re-verify the whole instruction after any correction instead of sending the next guess.

## Refactor documents by pilot

- Show a document or rule refactor as a pilot first. Number each row with every original sentence beside the proposed wording, since a summary hides what was dropped. Generalizing keeps the concrete case as for example, removing one example removes only it, and a brief background stays where the sentence alone would not explain why. Use templates, never real domains or addresses, unify terms, check for a similar existing rule, report the final wording, and test whether the agent who must follow it would know what to do. A document carries only the content the user instructed, so do not add phrasing about excluded or unused items that the user never asked to record. When adding to a prompt or text, show the changed part block and the full text block separately. Judge a rule addition destination in stages, guideline for what and boundaries, rule for detailed criteria, skill for procedure, memory for facts, recommend it, and check the trigger from the top rules file into it actually fires. A rule that only governs one tool goes in that tool folder instruction file, while the global file keeps the generalized principle with a link to the canonical document it names, so a reader can tell what document is meant. A procedure filed as a rule is a routing error, and merging wording never distorts or shrinks it.

## Check before sending

- If the reply ends with a decision or approval question, confirm the selectable-options widget token is actually present in the draft. If it is missing, create the options first and do not send the question without it. Already-decided start, interim, and final reports carry no options.

- Reread the first sentence for the conclusion, count shown, and example or complete label, and the question for type and verb, rewriting when a why got existence, a possibility got a different verb, or a term could be another English word.

- Count the commands against the stated total, grouping by place, and one code block each, rewriting when a command sits inline, a location is vague, a fallback reads as the recommendation, an address lacks its explicit link, or a command cannot be copied or typed in the user situation.

- Delete sentences that do not serve the question asked, answering what to fix with what to fix and no unrelated reassurance. Cutting padding never shrinks the answer below understanding, especially after a brevity correction. A substantive report keeps conclusion, evidence and check method, what remains, and next step however short it gets.

- Confirm nested numbering with parent numbers and subsection titles, no number bundling unrelated decisions, different topics as separate messages, root causes with mechanism, evidence, actor, device, and path, and blocked replies stating their reason or that none was provided. After a correction about ordering or scope, apologize briefly and restate the full scoped answer at once, never the same subset with only an apology.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with Custom Connectors and MCPs, or build a custom connector.

## Alternatives for better results

- Narrow a broad list by the area, date, or condition the user cares about once the scoped opening has shown the full size of the set.

- Prefer an official listing for the total count when one exists, and use search results to check individual entries rather than to size the whole set.

- Before asking the user for information, check what is already known or lookable-up (memory, devices, files, tools) and ask only for the missing piece. Do not bundle known values into the request.
