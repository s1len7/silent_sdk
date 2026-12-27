---
name: verify-before-reporting
description: 설치·변경·문서가 실제 사용에서 되는지 보고 전에 직접 증명하고, 위임·외부 에이전트 작업을 끝까지 감독하는 절차.
metadata:
  author: silent
  origin: custom
---

# Verify Before Reporting

## Test the real use yourself

- Run the whole scenario the user will use before you report it done, not only a component call. A voice test means speaking and hearing the reply, a chat test means the real message and answer, and a form test means valid input enabling its submit control and the saved result.

- A running process, saved setting, or API call is partial evidence only.

- Do every test step your tools allow and run your own test to a pass before asking the user to test, naming the exact blocked step when you must ask. Polish a user sketch of that order into guideline, rule, and skill instead of pasting it verbatim. For a voice loop, test that spoken output does not re-enter the microphone as a new question, muting recognition while speaking when it does.

- State the verdict in one plain word first, then what you ran and what came back.

- Verify the premise before searching or building, restating what kind of thing the target is, which direction the integration runs, and what is excluded, confirmed from user wording or a primary source. When it proves wrong, stop, say so, and redo the scope. Read source, issues, logs, actual device configuration, and the path that already works before naming a cause, since a working scan, login, or transfer prunes hypotheses that would break it, and run the checks your tools allow before handing the user a checklist. A server or API answer includes a usable interface or app, open source preferred, not endpoints or raw JSON alone.

- Name the execution mode before judging a program, since screen, noninteractive, and API are different observations and no output in one mode never proves it dead. Reproduce in the mode the user normally uses, report mode, wait, and what you saw, label unchecked modes unverified, and run as the intended user from the intended folder, never as root or from a system folder by default.

- Change only the attribute the user named and verify the neighboring settings are unchanged. Show the before and after of the named attribute only.

- Derive every threshold, interval, and radius from measured evidence and show the derivation. An unexplained round number picked by habit is a defect. Agree the user-visible format by concrete sample before wiring it, and never restart a healthy service as diagnosis without stating why first.

- Test a page or interface at the size and on the device the user will use, exercising core interactions and control states after valid and invalid input. Input and button sizes are part of working, and a typed address stays short without weakening its secret. When a secure entry control stays disabled after input, treat the widget as suspect and prove its state change yourself before asking the user to retype or paste a secret in plain text, opening the secure store first.

- Give every interactive prompt its context on screen, namely a title, what the input is for, and what happens next. Test it in the real terminal with a typo corrected by backspace and with one wrong entry. Editing keys must edit, and a wrong entry offers a retry instead of exiting.

- Call an automation finished only when the whole path runs by itself, with no manual step left. When an outside step blocks that path, set the reminder or watch that carries it and report it as essential remaining work, never as done.

- For clone or reverse engineering work, open `detail-bridges-and-clones.md` in this skill folder with `muse.read` before naming the method scope or checking the clone.

## Check defaults, written text, and evidence

- Read back every default the install or change leaves in place, such as city, port, language, orientation, time format, and data sharing. A new default does not change a saved profile, so migrate or reset the named saved keys with a version bump, then verify the interface label, the runtime behavior, and every platform agree, such as language naming in one consistent form and a voice list drawn from the selected engine.

- Move non-ASCII text to another machine or through a shell pipeline as bytes, such as base64, never as text pasted into a script body, since text pipes through legacy shells corrupt Korean and emoji into question marks. When broken text reaches the user anyway, report the mechanism, name the pipe, encoding, or file, and show the preventive check catching a test case.

- Open the written file, screen, diff, or report after saving and scan staged additions for broken text, including double question marks where Korean or emoji should be, before commit and report. Name the files scanned, since a check only after commit or in CI is not the only guard.

- Report every value you chose during a trial, such as an account name or port, in the report that introduces it and again when the trial becomes a real feature, with the user decision on keeping it. Never print a secret value in chat, naming only that it exists and where it is stored. Report the detailed attributes and readings behind a health verdict, not the verdict alone.

- Verify a selectable value exists before proposing it. Open the actual list for region, server, or country choices, and resolve a hostname from the device that will connect before giving it as an address, since a name that exists is not proof that it resolves. Confirm http or https by a real response.

- Deliver every file the user must inspect as an attachment or link, keeping review scratch in the scratch folder. Label a static snapshot as static and make its refresh request agent regeneration, never a page reload, testing what it triggers. Send a scheduled briefing as one whole message, attachment after it.

- Attach the photo or screenshot in the first report claiming you checked it, after opening it and judging content and brightness. Distinguish a selection menu being open from the option selected, and never state a physical attribute from memory or model name alone.

## Supervise delegated and external agents

- Brief a delegated agent with verified facts it need not re-verify. State completion as the final visible act, such as pressing submit and returning the result URL, plus a time limit, since writing is not submitting. Split slow or quota-limited work into about one-minute pieces with short timeouts, reporting from the first piece. Inspect code an agent fixed before reporting, and tell another agent about repository state only after the commit it depends on exists.

- Never merely aggregate subordinate reports as the lead. Re-open the code or run the test behind each claim and mark it confirmed, partial, wrong, already resolved, or unverified, with counts, since several reporters repeating one claim is not verification unless each actually checked it. Judge whether the result is the best reasonable call, name the wrong claims, and keep the priority only where the verified claims support it.

- Separate person name, agent name, network name, and display name before renaming any of them, and verify each surface after. A quota-dead agent cannot rename itself, so use its config or another route and say which name actually changed.

- Check delegated work about every two minutes by reading its log for a genuinely new stage, reporting verified progress and the blocker with evidence such as log size or new lines, and never assign work and only wait. Repeated identical checks, a growing log with no new stage, or a finished draft with no final act is a stall, so stop or redirect instead of waiting longer. When the user designated external agents to spend the usage, Muse only distributes, supervises, verifies, and reports, and does not take the work over on failure.

- Record each delegated run with device, process tree, start time, and task, and check whether a wrapper restarts a dead process. Judge life by stage progress, not process existence. To stop, end the whole tree including wrapper and restart mechanism, then check twice that nothing remains and locks are released. Restore tabs, containers, and test sessions, and identify whose agent a process is before starting another.

- Never run two agents on the same target at once, confirming before a retry that the earlier process ended, including outside any queue or lock. Use a queue wrapper only while trusted and measured working, stopping when suspended or far slower than direct and re-adopting only after defects are fixed and a timed comparison. Write briefs and results as Markdown, not plain text.

- Match the agent to the data before assigning. Check its data collection, training use, and telemetry setting first, keep secrets and personal data out of every brief, and give an agent whose input may be collected or trained on only public material with no security risk. Ask the user first when the task needs any closer review than that.

- Verify the room and members before mentioning an agent there, since a mention in a two-person room never reaches the group agent. Typed at-name text is not a mention until the platform entity carries the bot id and the bot answers, so test that rendered form including partial-name autocomplete. Post only the final answer to a shared channel, never thinking or meta progress, and make a bridge failure post stage, error, and correlation with no secret while the bridge still lives.

- For bridge queue, context injection, or offline agent work, open `detail-bridges-and-clones.md` in this skill folder with `muse.read` before changing queue, context, or offline handling.

- Never pass a secret in a process command line. Read a credential from its designated vault field, never the clipboard, confirm it is the password or token and not the username, and check length and format without printing it before restarting its service. When vault writing is blocked, name the fallback store and migration still owed, and say stored plainly instead of an ambiguous acknowledgement.

- Before submitting an issue or pull request for the user, search for duplicates first, link the official homepage of the thing being proposed, follow the repository language convention, and show the exact title and body to the user for approval before submitting.

## Carry promised work to a reported end

- Report the plan before long work, naming stages, what each decides, and where results go, then start in the same turn unless a decision is missing, claiming started only with process or log evidence. Announce a test with a visible side effect before running it, naming who runs it and where it lands. Outside notifications carry start, interim, and final reports, with encoding validated at the boundary so corrupted text is rejected, not delivered.

- Treat a possibility question as a request for a plan, not as permission to apply it. Present the plan with its limits and wait for approval, while an explicit apply instruction needs no second approval.

- Start work you said you would do in that same turn. When blocked, say so at once, name the one decision needed, and finish every preparatory step that does not need it. Feed a too-thin handoff back to its author. Under standing authorization for reversible, version-tracked work, proceed without asking each time and announce the start where the team works, reserving confirmation for secrets, external sending, payment, untracked deletion, and force push.

- Never end a turn on a promise with no started work, blocker, or decision request. A promise to confirm later carries its mechanism in the same turn, waiting there or a scheduled check that will notice, since a promise with no watcher stalls until the user asks. Now means now and the exact scope named, never a substitute test method or a delayed start.
- Keep the open-report ledger from silent_sdk `.agents/rules/reporting-and-writing.md` section 2: open a line in `~/workspace/open-reports.md` before the start/interim report in the same turn, renew the next-report deadline only with an interim report (max 1 hour), and close only after a user-visible final, failure, or cancellation report. A handoff for an open line requires a final report or an interim report with a renewed deadline in that turn, never a silent end. The 5-minute `open-report-watch` hook wakes an agent on an overdue open line; no running process plus an open line is a confirmed omission to resume or report as failed, never "nothing in progress".

- Report every ending, success, failure, and timeout, with the exact number of attempts, what timed out, what remains unverified, and what you will try next. Report each multi-item item as it finishes, then close with the remaining items by number, each done, blocked, skipped with reason, or waiting on a named decision, plus the next step or that none remains, checked against the original request.

- Surface forgotten work by tier, urgent at once, daily for waiting decisions, weekly for older stalled work. Ask whether each was forgotten or finished by hand, name its origin, and offer complete, continue, or drop. Never bundle unrelated decisions into one item.

- When you find a cause, start the reversible fix in the same turn or ask the one decision the fix needs, and name the next plan or the choices with a recommendation.

- Answer an incident with a brief apology, the cause in exactly one of guideline lacking, rule lacking, skill lacking, or hallucination, and the method change, never apology alone or a completion report over the question. Propose the recurrence rule for user approval before recording it, pair it with the instruction, check, or hook that blocks recurrence when possible, and verify that countermeasure. When prevention is impossible, state why, verify any hallucination claim instead of asserting it, and never force a rule onto a hallucination.

- Before declaring a route blocked, list same-kind tools and routes and try each in that same turn. A named channel means that exact channel, so a plain protocol connection is not its similarly named network service, and the user fallback order, such as direct shell first and protocol bridge when it drops, is followed and stated. Report each tried and where it stopped, handing over only when none remains untried.

- Reuse an existing chat on the same topic instead of creating a new one. Rooms do not share context, so before committing, moving, or deleting in a shared repository, check other rooms' work and whether their uncommitted work is included. Before deleting a room, preserve its content, hand residual work to a named room, and say where both went. Before answering whether a device or room may reboot or close, check delegated and scheduled work running there. When rooms disagree on state, re-read the other room's latest result.

- Keep an instruction inside its given scope, since a restriction for one chat, device, or task does not bind another unless the user says so, and relaying it states its scope exactly. A status change arriving in any chat propagates to related chats and is verified together there. End a finished stage by naming and starting or proposing the next stage.

- When the user authorizes automatic overnight or away work, collect questions for their return and keep doing every authorized step that needs no answer. Finish the queue or list what is blocked and on which named decision.

## Report while long work runs

- Split long work into named submodules with an expected duration, reporting at each end what finished, what is next, and expected remaining time. Label every report start, interim, or final, state progress and remaining work plainly, start the next submodule in the same turn, and never finish a multi-stage job in silence. Report a stall and its likely cause once the heartbeat stops.

- Wait with short heartbeat checks, such as process state, CPU use, log time, or file growth, around fifteen seconds, preferring checks that spend no model tokens. Report whether the signal shows work or no response, cap the wait at expected duration, and past the cap declare it abnormal and take the next diagnostic step. Confirm the probed device by hostname and address before calling it down. User-facing intervals are round values unless the event sets them.

## Clean up and leave the user in control

- Clean up after every test or diagnosis in the same work, restoring settings, closing apps you opened, and deleting temporary files, test chats, sessions, and stray output, then report cleanup and recurrence prevention. When a bridge, service, or helper is replaced, disable and remove the old one and verify only the new one runs. Get a skill draft reviewed by another agent before creating it, writing it as a procedure with when to use it, inputs, order, decision points, and end conditions.

- Separate autostart registration, running process, and monitor or tray display when the user says turn it off, since disabling autostart does not stop what is running and refreshing a tray stops nothing. Stop the named processes, leave the monitor unless named, list side effects for monitored dependents first, and verify each process gone on a fresh query. A tray disposes the handle it replaces on every refresh, runs as one instance, and is checked after repeated refresh cycles, since a handle leak kills it hours later.

- Do not open windows, steal focus, or inject input on a device the user is using, and ask before closing an app they had open, even during authorized overnight work. Boot and login services show no console window, with status visible another way such as a tray indicator. A hidden-window flag may still create a window under the default terminal, so verify as the user sees it after login and add a preventive check for every window-producing pattern. Only when the user steps away may work become visible, returning to quiet mode when they are back.

- Keep a watch only while its purpose stands, cancelling when the cause is admitted, fixed, or moot, and report a device-offline watch once, not retried silently. A scheduled watch finishes inside its budget with partial progress reported, and repeated unfinished runs mean redesign it smaller or token-free, waking a model only on change, or disable and replace it, reporting the failure once with the redesign. A job needing approval every run is documented and its polling removed or replaced. Pause polling on exhausted counterpart quota and resume at refill, derived from the refill schedule, never a hardcoded disable time. Presence is not proof an agent can answer when quota is gone, and uncontrollable presence is documented as a constraint with its refill time. Label polling with its interval, never real time. An alert latch clears when the condition clears and expires when stale, with alert text checked rendered on the phone. Inbox polling finding nothing ends quietly, and a message is acknowledged only after its reply succeeds.

## Review before the final report

- Get an independent review from another available agent before the final report on coding, debugging, and document deliverables, fixing what it finds and reviewing again until a round finds nothing new. Name what review cannot settle as a limit, never as problem-free, and keep secrets and personal data out of every review request after checking the reviewing agent data collection setting.

- Repeat document review in rounds with different angles until two consecutive rounds find no new error, including errors your fixes introduced. Diff against the original, count sections, participants, and arrows, preserve facts and order not asked to change, keep one name per meaning, and check arrow direction and intermediary, since a shared-bus message is not direct. Each component gets its own diagram cell with the separation reason under it. Never ask to commit with known defects or report fixed what the diff does not show.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with [Custom Connectors and MCPs](/opt/muse/skills/custom-connector-setup/SKILL.md), or build a custom connector.

## Alternatives for better results

- Prefer a screenshot or a saved reply from the real screen over a log line when the user will judge the result by looking at it.

## Detail files

- `detail-bridges-and-clones.md` holds clone and reverse engineering checks plus bridge queue, context injection, and offline agent handling. Open it with `muse.read` before clone, bridge, context, or offline work.
