# Learning loop

Use this when Magnus asks to update his voice from his edits, or when
`voice-ledger.py report --unreviewed` lists ten or more edited pairs.

The ledger lives at `~/.local/share/write-in-my-voice/ledger.jsonl`, outside
every repository. This skill sits in a public repo, so a rule may describe a
pattern but must carry no names, addresses, quotes from other people or
details of a conversation.

1. Run `voice-ledger.py harvest`, then `voice-ledger.py report --unreviewed`.
   Each pair shows his feedback and a word diff: `[-draft-]` and `{+sent+}`.
2. Group the edits into patterns. A pattern needs at least two pairs, or one
   piece of explicit feedback. Pairs sent unchanged confirm the current rules.
3. For each pattern, write the rule change: the file and section it belongs
   in (a hard ban, a shared rule, or a language profile), the new wording, and
   the pair ids that support it. Prefer tightening an existing rule over adding
   one.
4. Show Magnus the proposed rules with one short before/after example each,
   paraphrased so it carries no personal detail. Edit the skill files only
   after he approves; commit them in `~/dotfiles`.
5. Run `voice-ledger.py mark-reviewed <ids>` for the pairs you learned from,
   including those that only confirmed a rule.

The loop is done when every unreviewed pair is either marked reviewed or named
to Magnus as unclear.
