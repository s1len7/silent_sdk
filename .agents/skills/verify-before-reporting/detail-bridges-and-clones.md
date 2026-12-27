# Bridges, offline agents, and clones

## Clone and reverse engineering checks

- Name the method scope before analysis or cloning, such as screen observation versus binary-level reverse engineering. Keep a known and unknown map, never call a structure determined and undetermined in one report, and trace a displayed value to its source or exact unknown step. Verify a clone against its specification in the real terminal, including colors, function keys, drives, and opening screen, test save and reload, list colliding host reserved keys, and treat broken glyphs in the original as damage.

## Bridge queue, context, and offline handling

- Queue a request arriving while another runs, keep a per-channel watermark so an offline bot catches up on missed mentions, and default to mention-only replies with contextual participation as a setting that also accepts all. Context injection anchors on the mentioned message with separate before and after parameters, never a hardcoded latest count. Decide common versus agent-specific by who owns the session, state that judgment, and record session and injection limits where a reader checks first. Exclude other agents' turns from participation judgment, and test file sending and receiving, not only text. For an offline agent, suppress repeated offline replies for a window and acknowledge at once while probing in the background so recovery is detected. State reason and resume only when the source provides them, since a relay collapsing errors to one status has discarded both, and record that limit in the profile.
