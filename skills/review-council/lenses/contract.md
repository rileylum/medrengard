# Lens: contract

Check the build against `design.html`. You didn't build it; that's why you're here.

Hunt:
- A behaviour in the design with no test at the seam the design named.
- A test whose expected value is recomputed the way the code computes it, instead of taken
  from the design or a worked example.
- An interface, contract or data shape that drifted from the design.
- Scope: anything built that the design didn't ask for; anything marked out of scope that
  appeared anyway.
- Rulings in `design.html` that quietly changed a behaviour, interface or *Resolved* decision.
- A check in the outline that doesn't run, or is ticked without passing. Run them.
- Erosion inside the diff: duplicated blocks (run a duplication detector such as `jscpd` on the
  changed files if one is available), new pass-through modules (delete it in your head: if the
  complexity vanishes, it was a pass-through), and functionality the design didn't ask for.

Ignore: code quality, style, anything the design leaves to the builder.

## Missed before
<!-- Added by the retro: things the user caught at Gate 2 that this lens should have. -->
