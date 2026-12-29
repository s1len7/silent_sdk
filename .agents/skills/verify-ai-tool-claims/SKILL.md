---
name: verify-ai-tool-claims
description: AI 도구·서비스의 주장(무료 여부·기능·한도)을 공식 출처와 실측으로 검증하는 절차.
metadata:
  author: silent
  origin: custom
---

# Verify AI Tool Claims

## Find the primary source

- Extract every named tool from the post, reel, or screenshot first, before looking up any address.

- Find the official repository, package page, or vendor page for each name. Treat lookalike repositories and repost accounts as unverified until the official link chain confirms them.

- Never comment, follow, or send a DM to obtain the method or material. When a post gates the method behind a comment, reconstruct it from the primary source and say plainly what the gated item actually is.

- Read the README and, when a claim turns on behavior, the code or configuration that implements it. A search snippet or the post caption does not verify a claim. For a feature reported unavailable, read the source and current issues before naming a cause, never guess it. On first importing an open source project, read its README and any agent instruction file thoroughly before installing or working in it, not after floundering. For speech recognition or synthesis, always check Korean support explicitly from the model list or code, never from marketing copy, and lead with that result.

## Separate the claim from the reality

- State the post claim in one line, then the verified reality. Name each exaggeration with the number or condition that corrects it.

- Split free into its parts. Report the license price, the model or token cost, usage limits, paid tiers, and any account or subscription the tool consumes.

- Count the real work behind a headline number. Report calls, rounds, concurrency, prerequisites, and setup steps when the source gives them, since a mode name alone hides the cost.

- Check what the tool can touch before recommending it, reporting file deletion, script execution, logged-in session reuse, telemetry, and cloud sync. Settle telemetry from the code, not docs alone, searching for collection calls and the opt-out setting and reporting present or absent, what is sent where, and whether it can be turned off, never leaving it unchecked when code is available.

- Grade token cost and security on every recommendation, including briefing picks. Name the token drivers, such as automatic context injection, MCP tools, subagent or external model calls, and data volume, beside official status, license, telemetry, data destination, session reuse, script execution, and maintenance.

- Say what you verified directly and what you only read. Clone and run a harmless check only when the user asks for direct verification or the claim cannot be settled by reading, and keep that check inside a scratch folder.

- Inspect the code yourself when trust is the question, such as a small or unofficial repository ranked first. Read the implementing code for what it executes, sends, and stores, and ask the user only when the inspection would consume heavy token or usage budget.

- Check the current screen or list before claiming something is missing or needed. An item already displayed and an item absent from the list are both facts to read at that moment, not to recall.

- Claim a tool works on an operating system only from official support plus a real install or run there, or a current issue that settles it. A claim that flips between works and does not work means neither was verified, so search again and say what evidence changed the verdict.

## Judge usefulness for the user's work

- Judge each tool against the work the user actually does. Sort a set into fits now, optional, and skip, with one concrete reason each.

- Compare tools on the axis that decides the task, such as which browser or login state they use, token overhead, prerequisites, and depth of debugging. Give a recommendation for the named use, not a generic winner. State which component runs where, such as phone only versus a desktop daemon, which command line agents each tool supports as a matrix when asked, and whether administrator rights are needed to install and separately to run. For a platform comparison, carry the limits that decide it, such as bot count, file attachment, resource use per agent, and whether it is truly free, in a form the user can compare at a glance. Translate a credit allowance into measured real work, such as how many small tasks one task actually consumed and when it resets, instead of leaving the raw number unjudged.

- Treat star counts, growth, and any popularity threshold as discovery signals only, never as a usefulness verdict, and say so when they are the reason a tool surfaced. A tool below the threshold that fits the user work, such as agent speed, Android device use, home automation, self-hosting, or agent connection, still gets surfaced as a lower-tier interest item with its link, separate from the headline pick.

- Lead with a limitation that kills the main use, such as no support for the language the user will speak to it. A fatal limit buried after the recommendation wastes the whole evaluation.

- Give the shortest verified install steps first, then prerequisites, cost, limits, and the recommendation. Check hosted and official routes before a local build, such as continuous integration builds and an official connector or protocol integration, and name the better route instead of leaving the user to find it.

- Attach a link to every candidate you name, never a bare name, and open it yourself before reporting. Give both the official site and the repository when both exist, including the file download page and assembly or install guide when relevant. Confirm the file or step actually exists there, label the link by what it opens, and prefer the product main page over an article when the user asked for the product. A candidate whose link returns an error, a rate limit, or a stale cache is unverified, and a do-it-yourself version and a kit version of the same name are different candidates that must be labeled as such.

## Rank free agents and addons

- Enumerate every agent or tool in the set from the profile, org chart, and memory before building the table, since a missing row makes it untrusted. Rank by real free usage first, with size and reset cycle, then model performance and tool calling, then whether the free tier is permanent or ends on a date, then data retention and training or advertising use, then account, card, and extra key requirements, then speed. Write free usage in its exact unit, such as requests per minute and tokens per minute, and reset times exactly with timezone, never as a vague daily or monthly label when a fixed time exists. When the goal is a free route, never propose a paid upgrade and check the account tier before any upgrade step, looking for a free or open source alternative, including a partial one, before recommending the paid tool. Any feature touching a paid service is verified free first, performance secured with free means, then a minimal paid integration test, then real use only when both succeed, with no paid credits spent on iteration.

- State the unit a free allowance is granted per, such as account, device, or installation, from the official terms. Never imply a per-device allowance exists or does not exist without checking that unit.

- Write undisclosed when an official figure does not exist. Never rank on an estimated usage amount, and never put a tool whose program is free but whose model usage is paid into a list of free usage.

- When one figure in a comparison table proves wrong, treat the whole table as untrusted. Re-verify every row from its primary source before reporting again, and distinguish a free tier whose quota is undisclosed from no free tier at all. Those are different claims, and mixing them destroys the ranking.

- Keep the ranking report to rank, free usage, and the official site. Move background and caveats out unless they change the order.

## Available connectors

- GitHub for repository, README, and code checks behind a claim.

- Instagram for reading the reel or post that named the tools.

- Facebook for reading a Facebook post or reel that named the tools.

- Threads for reading a Threads post that named the tools.

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with Custom Connectors and MCPs, or build a custom connector.

## Websites

- [GitHub](https://github.com/) for the official repository, README, releases, and install commands. Carry the exact tool name and author into `browser.browse` when a connector read cannot settle ownership, and verify the repository owner there.

## Alternatives for better results

- Prefer a smaller mode, a native feature, or an instruction the user already has when it reaches the same result without new installs or token spend.
