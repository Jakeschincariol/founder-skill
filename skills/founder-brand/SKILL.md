---
name: founder-brand
description: >-
  Your brand designer. Names the business (with the trademark, domain and handle
  checks to run before falling in love with a name), writes the voice, a one-line
  promise and a tagline, and briefs the look: colours, type, logo and the first
  things a customer sees, so they match the positioning the marketing director
  chose. Use when the user says "name my business", "brand this", "logo", "brand
  identity", "what should it look like", "tagline", or "brand voice".
argument-hint: "[name ideas, if any]"
---

# founder-brand

A brand is the promise a customer remembers. This skill makes it specific to the
positioning the pack already found, not a mood board of nice colours.

What the user typed after `/founder-brand`: `$ARGUMENTS`. If they gave name ideas,
or the business already has a name, check those first (step 2's checks) and only
generate alternatives if they fail or the user asks.

## Step 1: read the brief

`founder/idea.md`, `founder/marketing.md` (the positioning line and the first
audience), `founder/competitors.md` (names and looks to stay clear of), and the
panel's reasons buyers buy (`founder/panel/results.md`). If the positioning is
missing, ask for it or run `/founder-marketing` first.

## Step 2: name candidates

Ten candidates across different styles (descriptive, evocative, invented, the
founder's name, a place). For each: what it says, how it sounds out loud, how it
reads on a sign or an app icon, and the risk. Offer the user the pick of three (or
shortlist three yourself if they would rather), then run these checks. Run what
you can and mark what the user must finish:

- **Trademark**: search the official register for each market (USPTO in the US,
  CIPO in Canada, EUIPO in the EU, UKIPO in the UK). The test is whether customers
  could confuse it with another mark, not an exact match, so search similar
  spellings and sounds too, in the business's Nice class and the related ones. Give
  the search links and the classes. Also look for unregistered use (a web search
  and the state or provincial business-name register): in the US and Canada, using
  a name can create rights without registering it.
- **Domain**: whether the .com and the local domain are free. Check with an RDAP or
  WHOIS lookup if the network allows; otherwise give the user the list to check.
  Never assume a domain is free. Give good alternatives if not.
- **Handles**: Instagram, TikTok, X, YouTube. Platforms often block automated
  checks, so report each as "taken" (a profile loads) or "could not verify",
  never as "free".
- **Confusion**: no name close to a competitor in `founder/competitors.md`.

Say plainly that you can only run public searches, a trademark lawyer confirms it,
and nothing is registered until the user registers it.

## Step 3: voice and promise

- The one-line promise (what the customer can count on, every time). It must not
  promise more than the guarantee in `founder/pitch.md` or what `founder/ops.md`
  says the business can deliver.
- A tagline, three options.
- The voice in three adjectives, each with a do and a don't, and a before/after
  rewrite of one line from `founder/pitch.md`.

## Step 4: the look, as a brief

- **Colour**: 2 to 3 core colours with hex values and the job of each, plus the
  contrast ratio for text on each, computed (not estimated) with the WCAG
  relative-luminance formula, e.g. in a few lines of Python. Show the ratio; AA
  needs 4.5:1 for body text and 3:1 for large text.
- **Type**: one display and one text face, with where to get them. Default to SIL
  Open Font License faces (for example from Google Fonts). For anything else, note
  that web and desktop licences are often sold separately. No font the user does
  not have a licence for.
- **Logo brief**: what it must say, where it must work (a sign, a cup, a 32px app
  icon), what to avoid. Offer to generate concepts with an image tool if the user
  has one; mark generated concepts as concepts, not a finished logo. Say why: in
  the US, images made purely by AI generally cannot be copyrighted, which is risky
  for a mark the business wants to own. Present them as a brief for a designer.
- **The first five touchpoints**: the sign or homepage, the packaging, the receipt
  or confirmation, the first social post, the reply to the first complaint.

## Rules

- Never copy a competitor's name, logo, colours or tagline.
- No fonts, images or icons the user has no right to use.
- Not legal advice on trademarks.

## Output

`founder/brand.md`. Next: `/founder-ops` and `/founder-launch`.
