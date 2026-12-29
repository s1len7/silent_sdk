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

- Do every test step your tools allow and pass your own test before asking the user to test, naming the exact blocked step when you must ask. For a voice loop, test that spoken output does not re-enter the microphone as a new question.

- State the verdict in one plain word first, then what you ran and got back.

- Verify the premise before searching or building, restating what kind of thing the target is, which direction the integration runs, and what is excluded. Read source, issues, logs, and actual configuration before naming a cause. A server or API answer includes a usable interface or app, open source preferred, not endpoints alone.

- Name the execution mode before judging a program, since screen, noninteractive, and API are different observations and no output in one mode never proves it dead. Reproduce in the mode the user uses, report mode, wait, and what you saw, label unchecked modes unverified, and run as the intended user from the intended folder.

- Change only the attribute the user named and verify the neighboring settings are unchanged. Show the before and after of the named attribute only.

- Derive every threshold, interval, and radius from measured evidence and show the derivation. Agree the user-visible format by concrete sample before wiring it, and never restart a healthy service as diagnosis without stating why first.

- Test a page or interface at the size and on the device the user will use, exercising core interactions and control states after valid and invalid input. When a secure entry control stays disabled after input, prove its state change yourself before asking the user to retype a secret in plain text. For any screen, terminal, animation, tray, listener, autostart, session, file copy, external deployment, or new-room work, open `detail-ui-and-runtime.md` with `muse.read` before building or reporting, and follow its capture and no-silent-death checks.

- Give every interactive prompt its context on screen. Test it in the real terminal with a typo corrected by backspace and one wrong entry offering a retry.

- Verify a screen on the real surface from a capture you opened and judged, never from code alone. The detail file holds the surface equivalence, displayed number, and animation checks.

- Call an automation finished only when the whole path runs by itself, with no manual step left. When an outside step blocks that path, set the reminder or watch that carries it and report it as essential remaining work, never as done.

- Verify every feature free first in three steps. Secure the performance with free means, run only a minimal integration test against any paid service, and apply it to real use only when both succeed. Never burn paid credits on tests, previews, or iteration.

- For clone or reverse engineering work, open `detail-bridges-and-clones.md` with `muse.read` before naming the method scope or checking the clone.

## Check defaults, written text, and evidence

- Read back every default the install or change leaves in place, such as city, port, language, and data sharing. Before assigning a default port or name, survey the existing registry, configurations, and listening services for a collision, parameterize the value, register it where the next tool will look, and verify both services run together, since an arbitrary picked port collides silently. A new default does not change a saved profile, so migrate or reset the named saved keys with a version bump, then verify interface label, runtime behavior, and every platform agree.

- Move non-ASCII text to another machine or through a shell pipeline as bytes, such as base64, never as text pasted into a script body, since legacy shells corrupt it into question marks. When broken text reaches the user, report the mechanism and show the preventive check catching a test case.

- Open the written file, screen, diff, or report after saving and scan staged additions for broken text, including double question marks where Korean or emoji should be, before commit and report. Name the files scanned, since a check only after commit or in CI is not the only guard.

- Report every value you chose during a trial, such as an account name or port, with the user decision on keeping it. Never print a secret value in chat. Report the readings behind a health verdict, not the verdict alone.

- Verify a selectable value exists before proposing it, and resolve a hostname from the device that will connect before giving it as an address. Confirm http or https by a real response.

- Deliver every file the user must inspect as an attachment or link. Records go where the user can open them, never only at an agent-only path. Label a static snapshot as static, never a page reload. Send a scheduled briefing as one whole message, attachment after it.

- Attach the photo or screenshot in the first report claiming you checked it, after opening it yourself and judging what it actually shows, with a fresh filename each time so a stale capture cannot stand in for the new one. Distinguish a selection menu being open from the option selected, and never state a physical attribute from memory or model name alone. A comparison test uses identical conditions, the same sentence and the same voice kind for speech, and the choice follows that comparison instead of preceding it.

## Supervise delegated and external agents

- Brief a delegated agent with verified facts. State completion as the final visible act, such as pressing submit and returning the result URL, plus a time limit. Split slow or quota-limited work into about one-minute pieces, reporting from the first.

- Never merely aggregate subordinate reports as the lead. Re-open the code or run the test behind each claim and mark it confirmed, partial, wrong, already resolved, or unverified, with counts. Judge whether the result is the best reasonable call, name the wrong claims, and keep priority only where verified claims support it.

- Separate person name, agent name, network name, and display name before renaming any of them, and verify each surface after. A quota-dead agent cannot rename itself, so use its config or another route and say which name actually changed.

- Check delegated work about every two minutes by reading its log for a genuinely new stage, reporting verified progress and the blocker with evidence, never assigning and only waiting. Repeated identical checks or a finished draft with no final act is a stall, so stop or redirect. When external agents are designated to spend the usage, only distribute, supervise, verify, and report, never taking over on failure.

- Before blaming an agent or its model, compare its daemon or hub start time against code and configuration modification times and restart it when it predates them, since a stale process runs old code. Check it is awake with quota left before assigning, and confirm the actual mention landed instead of only saying it will be sent. Judge life by stage progress, not process existence. To stop, end the whole tree including wrapper and restart mechanism, then check twice that nothing remains and locks are released.

- Never run two agents on the same target at once, confirming before a retry that the earlier process ended, including outside any queue or lock. Use a queue wrapper only while trusted and measured working, stopping when suspended or far slower than direct and re-adopting only after defects are fixed and a timed comparison. Write briefs and results as Markdown, not plain text.

- Match the agent to the data before assigning. Check its data collection, training use, and telemetry setting first, keep secrets and personal data out of every brief, and give an agent whose input may be collected or trained on only public material with no security risk. Ask the user first when the task needs any closer review than that.

- Verify the room and members before mentioning an agent there. Typed at-name text is not a mention until the platform entity carries the bot id and the bot answers. Post only the final answer to a shared channel, and make a bridge failure post stage, error, and correlation with no secret.

- For bridge queue, context injection, or offline agent work, open `detail-bridges-and-clones.md` with `muse.read` before changing queue, context, or offline handling.

- Never pass a secret in a process command line. Read a credential from its designated vault field, never the clipboard, and check length and format without printing it. When vault writing is blocked, name the fallback store and migration still owed.

- Before submitting an issue or pull request for the user, search for duplicates first, link the official homepage of the thing being proposed, follow the repository language convention, and show the exact title and body to the user for approval before submitting.

## Carry promised work to a reported end

- Report the plan before long work, naming stages and where results go, then start in the same turn unless a decision is missing, claiming started only with process or log evidence. Announce a test with a visible side effect before running it.

- Treat a possibility question as a request for a plan, not as permission to apply it. Present the plan with its limits and wait for approval, while an explicit apply instruction needs no second approval.

- Start work you said you would do in that same turn. When blocked, say so at once, name the one decision needed, and finish every preparatory step that does not need it. Under standing authorization for reversible, version-tracked work, proceed without asking, reserving confirmation for secrets, external sending, payment, untracked deletion, and force push. Apply standing patterns, such as signup account, key naming, and key storage, without re-asking, bringing back only a deviation or blocked step. A signup or login brief says to use the Google button with the personal account when one exists and never type email and password, falling back to email signup only when no such button exists. Before deploying code to an external service, prove the delivery path with a small test first, such as the linked standard cloud project and API availability, instead of repeating paste attempts into a blocked editor. Before asking the user to copy or type a value, check which device, browser, and site owns that clipboard and input, and do the entry yourself when a tool can, verifying it landed.

- Never end a turn on a promise with no started work, blocker, or decision request. A promise to confirm later carries its mechanism in the same turn, waiting there or a scheduled check that will notice, since a promise with no watcher stalls until the user asks. Now means now and the exact scope named, never a substitute test method or a delayed start.

- When a defect is reported on work just delivered, register it in the open-report ledger and send the start report before investigating. Keep the open-report ledger in `~/workspace/open-reports.md`: open a line before the start or interim report in the same turn, renew the next-report deadline only with an interim report (max 1 hour), and close only after a user-visible final, failure, or cancellation report, never a silent end. No running process plus an open line is a confirmed omission to resume or report as failed, never "nothing in progress".

- Report every ending, success, failure, and timeout, with attempt count, what timed out, what remains unverified, and what you will try next. Report each multi-item item as it finishes, one interim report per completed unit on every channel the user named for it, and tell the user at once when a delegated agent asks a question instead of starting. Then close with the remaining items by number, each done, blocked, skipped with reason, or waiting on a named decision, plus the next step or that none remains, checked against the original request.

- Surface forgotten work by tier, urgent at once, daily for waiting decisions, weekly for stalled work. Ask whether each was forgotten or finished by hand, name its origin, and offer complete, continue, or drop. Never bundle unrelated decisions into one item.

- When you find a cause, start the reversible fix in the same turn or ask the one decision it needs, and name the next plan or choices with a recommendation.

- Answer an incident with a brief apology, the cause in exactly one of guideline lacking, rule lacking, skill lacking, or hallucination, and the method change. Propose the recurrence rule for approval before recording it, pair it with a check or hook when possible, and verify that countermeasure.

- Before declaring a route blocked, list same-kind tools and routes and try each in that same turn. A named channel means that exact channel, not its similarly named network service, and the user fallback order is followed and stated. Report each tried and where it stopped.

- Reuse an existing chat on the same topic. Rooms do not share context, so before committing, moving, or deleting in a shared repository, check other rooms' work and whether their uncommitted work is included. A new room gets the context summary as its first message, and completion is reported only after re-reading that room record and seeing the summary actually there. Before deleting a room, preserve its content and hand residual work to a named room. Before answering whether a device or room may reboot or close, check work running there, and when rooms disagree on state, re-read the other room's latest result.

- Keep an instruction inside its given scope, since a restriction for one chat, device, or task does not bind another unless the user says so, and relaying it states its scope exactly. A status change arriving in any chat propagates to related chats and is verified together there. End a finished stage by naming and starting or proposing the next stage.

- When the user authorizes automatic overnight or away work, collect questions for their return and keep doing every authorized step that needs no answer. Finish the queue or list what is blocked and on which named decision.

## Report while long work runs

- Split long work into named submodules with an expected duration, reporting at each end what finished, what is next, and expected remaining time. Label reports start, interim, or final, start the next submodule in the same turn, and never end a multi-stage job in silence.

- Put an explicit short timeout on every remote, SSH, and external agent command, about sixty seconds normally, and close stdin on headless launches. A command nearing its cap is checked and reported at about thirty seconds. Wait with short heartbeat checks around fifteen seconds, preferring checks that spend no model tokens, and past the expected duration declare it abnormal.

## Clean up and leave the user in control

- Clean up after every test or diagnosis, restoring settings, closing apps you opened, and deleting temporary files, test chats, and sessions, then report cleanup and recurrence prevention. When a bridge, service, or helper is replaced, disable and remove the old one and verify only the new one runs. Get a skill draft reviewed by another agent before creating it, as a procedure with when to use it, inputs, order, and end conditions.

- Leave no silent death. A resident service shows state, logs through the standard module, and surfaces a copyable forwarded error, and cleanup leaves zero leftovers on a fresh query. The detail file holds the full checks.

- Separate autostart registration, running process, and monitor or tray display when the user says turn it off, since disabling autostart does not stop what is running. Stop the named processes, leave the monitor unless named, list side effects for dependents first, and verify each process gone on a fresh query. A tray disposes the handle it replaces, runs as one instance, and is checked after repeated refreshes.

- Do not open windows, steal focus, or inject input on a device the user is using, and ask before closing an app they had open, even during authorized overnight work. Boot and login services show no console window. A hidden-window flag may still create a window under the default terminal, so verify as the user sees it after login and add a preventive check for every window-producing pattern. Only when the user steps away may work become visible.

- Keep a watch only while its purpose stands. A scheduled watch finishes inside its budget with partial progress. Repeated unfinished runs mean redesign it smaller or token-free, waking a model only on change, or disable and replace it. Document a job needing approval every run and remove its polling. Pause polling on exhausted quota and resume at refill, never a hardcoded disable time, since presence is not proof an agent can answer. Label polling with its interval, never real time. An alert latch clears when the condition clears, expires when stale, and its text is checked rendered on the phone. Inbox polling finding nothing ends quietly, and a message is acknowledged only after its reply succeeds.

## Review before the final report

- Get an independent review from another available agent before the final report on coding, debugging, and document deliverables, fixing what it finds and reviewing again until a round finds nothing new. Name what review cannot settle as a limit, and keep secrets and personal data out of every review request after checking the reviewing agent data collection setting.

- Repeat document review in rounds with different angles until two consecutive rounds find no new error. Diff against the original, count sections and arrows, preserve facts not asked to change, and check arrow direction and intermediary. Never ask to commit with known defects.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with Custom Connectors and MCPs, or build a custom connector.

## Alternatives for better results

- Prefer a real-screen screenshot over a log line.

## Detail files

- `detail-bridges-and-clones.md` holds clone and reverse engineering checks plus bridge queue, context injection, and offline agent handling. Open it with `muse.read` before clone, bridge, context, or offline work.

- `detail-ui-and-runtime.md` holds screen and animation capture checks, displayed-value truth, no-silent-death logging and error forwarding, autostart and session cleanup, file-copy verification, and chat-window contact limits. Open it with `muse.read` before any of that work.
