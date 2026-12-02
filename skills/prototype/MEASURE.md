# Measured spikes

The numbers decide. Reached from step 1 of [`SKILL.md`](SKILL.md) when the question is
feasibility, cost, or correctness — "is this fast enough", "does this hold up", "which of
these techniques actually works".

Each option is built to be run unattended, thousands of times, by a harness rather than a
person. Return to step 4 of `SKILL.md` once every option carries its evidence.

## 1. Build the harness alongside the option

Every option ships one command that produces its own evidence, named in its brief so all
options report comparably. Give the agent building it three properties:

- **Headless.** The evidence comes from a script, not from watching a screen. A spike you
  have to sit and observe is judged, not measured — wrong branch.
- **Seeded.** A seed goes in, so a surprising run reproduces. Take the seed as an
  argument; a run you cannot repeat is an anecdote.
- **One command.** `npm run verify`, `cargo bench`, `python bench.py` — no setup ritual
  between the question and the answer.

Trial counts are the point of a harness: run hundreds, and report the count alongside the
result. `200/200` is evidence; "seems to work" is not.

## 2. Get an oracle

An **oracle** is an independent check that an answer is *right*, not merely that the code
ran without throwing. It is the difference between a harness that measures the thing and
one that agrees with itself.

The oracle has to come from outside the implementation — a property that must hold, a
worked example computed by hand, a second method that should agree, a known-good payload.
Derived from the code under test, it only ever confirms the code does what it does.

Where a property holds by construction, assert it: it costs a few lines and retires a
whole class of silent wrongness.

## 3. Measure, and report the spread

A single number hides the case that will bite. For each configuration report the
**median**, the **min**, and a tail (**p90** or max) over enough runs to mean something.

Measure warm and cold separately where startup costs anything. The two answer different
questions — cold is what the user feels once, warm is what they feel every time — and a
blended average answers neither.

Say what each number excludes. A figure from a headless runner is a lower bound with
different noise than the real environment: no rendering, no network, nothing else
competing. Where two environments both ran, report both and say which one to plan
against.

## 4. Provoke the failure mode

Run the configuration designed to break the option, not only the one that suits it: the
crowded case, the degenerate input, the pathological size. An option that never failed
during the spike has usually not been asked a hard enough question.

Report the rate and what triggered it. A failure mode that had to be provoked before it
fired at all is a strong result, and worth saying in those terms.

Where the option has tuning constants, record which ones actually mattered and the value
they settled at. That is the part the implementer cannot re-derive, and it belongs under
**Traps** in `prototype.html`.
