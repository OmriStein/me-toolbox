# TODO

Things to improve or fix, found while reviewing the codebase.

## Bugs

- [x] Table-file paths built with hardcoded backslashes (`gear.py`, `helical_gear.py`,
  `spring.py` — `os.path.dirname(__file__) + "\\tables\\..."`) — confirmed by actually running
  `examples/gears_examples/Gears_examples.py` on Linux: crashed with `FileNotFoundError` on
  `me_toolbox/gears\tables\...`. Switched all four call sites to `os.path.join`.
- [x] **`BoltPattern`'s fatigue calculation was completely broken.**
  `me_toolbox/fasteners/bolt_pattern.py:301` (`variable_equivalent_stresses`, called from
  `fatigue_safety_factor`) constructed `FatigueAnalysis` with a signature that no longer matched
  `FatigueAnalysis.__init__` at all: passed `endurance_limit=endurance_limit[i]` (an
  `EnduranceLimit` *object*) where the constructor expects `modified_endurance_limit` as a
  **float**; never passed `stress_type` or `ultimate_tensile_strength`, both required with no
  default; passed `Sy=` where the parameter is actually named `yield_strength`. Confirmed by
  executing `examples/fasteners_examples/BoltPattern_example.ipynb`, which crashed at this call
  for every user of `BoltPattern.fatigue_safety_factor`/`variable_equivalent_stresses`. Fixed:
  now passes `modified_endurance_limit=endurance_limit[i].modified`, `stress_type='multiple'`
  (both normal and torsion stress are involved), `ultimate_tensile_strength=fastener.bolt.tensile_strength`,
  `yield_strength=fastener.bolt.yield_strength`. Verified end-to-end via the notebook and a new
  regression test in `test_bolt_pattern.py`.
- [ ] **`ExtensionSpring.weight` always raises `NotImplementedError`.** It's not overridden, so
  it inherits `HelicalCompressionSpring.weight` (helical_compression_spring.py:250-259)
  unchanged, which computes coil volume and multiplies by `self.total_coils`. But
  `ExtensionSpring.total_coils` (extension_spring.py:109-112) deliberately overrides that to
  always raise `NotImplementedError("total_coils is inherited from HelicalCompressionSpring "
  "but has no use in ExtensionSpring")` — total_coils (`active_coils + end_coils`, an
  ends-treatment concept) genuinely doesn't apply to extension springs, which is why
  `ExtensionSpring` already defines the right replacement, `body_coils`
  (extension_spring.py:104-107, `active_coils - shear_modulus/elastic_modulus`), and uses it
  everywhere else that used to reference `total_coils`. `weight` is the one place that swap was
  missed — it was never overridden at all, so it's still silently calling into the
  now-disabled `total_coils`. Net effect: calling `.weight` on *any* `ExtensionSpring` instance,
  with any inputs, unconditionally raises — not an edge case, the property is just dead.
  **Fix:** override `weight` in `ExtensionSpring` using `self.body_coils` in place of
  `self.total_coils` (same formula otherwise). Open judgment call, not part of the bug fix:
  even corrected, this only estimates body-coil mass — extension springs also have hook mass,
  which this formula doesn't account for; whether that's worth modeling is a design decision,
  not a bug. Found while writing `test_extension_spring.py`
  (tracked by `test_weight_uses_body_coils`, an expected failure until fixed).
- [ ] **`ExtensionSpring.__repr__` never shows the actual hook shear yield percent**
  (extension_spring.py:20). `hook_normal_yield_percent` and `hook_shear_yield_percent` are two
  distinct, both-required constructor parameters (extension_spring.py:30-31). But the `__repr__`
  f-string has:
  ```python
  f"hook_normal_yield_percent={self.hook_normal_yield_percent}, "   # line 19
  f"hook_shear_yield_percent={self.hook_normal_yield_percent}, "    # line 20 <- wrong attribute
  ```
  Line 20's label says `hook_shear_yield_percent=` but interpolates `self.hook_normal_yield_percent`
  again (the same attribute line 19 already printed) — so `repr()` prints the normal-yield value
  twice and never shows the real shear-yield value. Purely cosmetic: `hook_shear_yield_percent`
  is stored and used correctly everywhere else, only its display in `__repr__` is wrong.
  **Fix:** change line 20's interpolation to `self.hook_shear_yield_percent`.
- [ ] `me_toolbox/gears/gear.py` `Kb` property (see `FIXME` at
  `me_toolbox/fatigue/endurance_limit.py:76`) — falls through and returns `None` silently when
  `de` is outside `2.79-254`, instead of raising or covering the full range.
- [ ] `me_toolbox/gears/gear.py` `YN` property (~line 258) — returns the string `"Error"` on a
  bad hardness key instead of raising, so callers doing math on `YN` get a `TypeError` far from
  the real cause instead of a clear error at the source.
- [ ] `me_toolbox/gears/transmission.py` `ZE` property — swallows a `TypeError` (raised when a
  gear's `material` string isn't in the known elastic-modulus table) and silently returns
  `None` instead of raising. Same family of bug as `Kb`/`YN` above. Found while writing
  `test_transmission.py`; tracked by `test_ZE_raises_for_invalid_material`, an expected
  failure until fixed.
- [ ] `me_toolbox/fatigue/fatigue_analysis.py` `miner_rule` (~line 461) — when
  `reversible_stress` falls outside both the LCF and HCF ranges, the code prints a warning but
  appends nothing, so `group[-1]` stays the raw `reversible_stress` instead of a cycle count.
  The final `group[0]/group[-1]` division then silently produces a dimensionally-wrong result
  instead of failing loudly.
- [ ] README usage example: `pattern = fasteners.BoltPattern(fasteners, ...)` passes the
  `fasteners` module itself as the first argument — looks like a copy-paste typo, should be a
  list of fastener/location data.

## Formula bugs found by checking against the references

Checked 2026-12-08: springs against Shigley 9th ed. Ch. 10, gears against ANSI/AGMA 2001-D04
(and Shigley Ch. 14 where AGMA defers to AGMA 908). Several existing tests assert the current
(wrong) values; update them with each fix, and add tests from the book examples
(Ex 10-4, 10-6/10-7, 10-8; Ex 14-4, 14-5, 14-8 with AGMA's Cma).

### Springs (Shigley Ch. 10)

- [ ] `spring.py:166-171` torsion `Se` returns `Sr` (`percent_to_decimal` never raises), Eq 10-58.
  Ex 10-8: nf 1.72 vs the book's 1.13 (unsafe).
- [ ] `helical_torsion_spring.py:82` loaded diameter uses radians; Eq 10-53/54 need turns.
  Ex 10-8 clearance -2.16 vs +0.56.
- [ ] `helical_compression_spring.py:361` natural frequency 1000x low (G in MPa, d and D in m).
  Ex 10-4: 0.287 vs 281 Hz.
- [ ] `helical_torsion_spring.py:220` weight: leg term 1000x too big (mm * m^2).
- [ ] `helical_torsion_spring.py:158-159` `Ko` is a copy of `Ki`; Eq 10-43 gives
  (4C^2 + C - 1) / (4C(C + 1)).
- [ ] `springs/tables` phosphor-bronze row 2 `min_d_in` 0.044 -> 0.022 (Table 10-4).
- [ ] Decide: Goodman `Sse` uses the Gerber intercept (the course booklet's way); Shigley
  Ex 10-4c gives nf 1.23 vs the code's 1.00.
- [ ] Minor: extension spring index check never runs; C range 3-12 vs Shigley's 4-12;
  extension fatigue with min == max force divides by zero.

### Gears (AGMA 2001-D04)

- [ ] G1 `transmission.py:205` contact stress uses each gear's own d; eq 1 uses the pinion's
  operating pitch diameter for both. Gear's SH +78..105% in Ex 14-4/14-5/14-8 (unsafe).
- [ ] G2 `gear.py:152` Cpf for 432 < F <= 1020 mm: `0.00815` -> `0.000815` (eq 41).
- [ ] G4 `transmission.py:100` Ko medium shock / uniform: `15` -> `1.5`.
- [ ] G5 `helical_gear.py:177` helical `Wr` applies `radians()` twice.
- [ ] G6 `helical_gear.py:115-122` the helical gear gets the pinion's J.
- [ ] G7 `gear.py:142` KH uses each gear's own d; Cpf uses the pinion's d (eq 39-41).
- [ ] G8 `transmission.py:314` `minimal_hardness` contact branch uses `bending_stress`.
- [ ] G9 gear2 passed without `gear_ratio` leaves it 0: the gear's CH (`Zw`) becomes 1 - A
  (eq 32 needs mG), `check_undercut` divides by zero, center distance is 0.
- [ ] G10 `transmission.py:414-419` an auto-generated gear2 copies the pinion's
  `number_of_cycles` instead of dividing by the gear ratio.
- [ ] G11 `gear.py:93` Kv at Qv = 5 uses the old C95 formula; D04 eq 21-23 cover it
  (Av = 17 - Qv = 12). Qv = 12 is outside D04 (Kv = 1 is our choice).
- [ ] G12 `gear.py` ZN knee at 3e6 should be 1e7 (Fig 17); YN knee at 2e6 should be 3e6 (Fig 18).
- [ ] G13 `gear.py:348` N = 60 L n q, q = contacts per revolution (eq 48), not the contact ratio.
- [ ] Decide: Ks - AGMA clause 20.2 says 1 for most gears; code uses 1/1.189 p^0.097 above
  p = 8 mm (not AGMA).
- [ ] Decide: Ytheta (KT) - AGMA clause 19 says 1 up to 250 F (121 C); code uses (273+T)/344
  above 71 C (not AGMA).
- [ ] Unverified (needs AGMA 908): 20 deg spur J table reads 3-11% above Shigley Fig 14-6;
  Yz branch ranges; helical contact ratio mixes normal/transverse; `spur_gear.py:136`
  `initial_width` uses `gear_ratio`; `helical_gear.py:266,271` normal module / `2*pi*px`.

## Dependency & packaging hygiene

- [x] `icecream` is imported by `fatigue_analysis.py` but declared in neither
  `requirements.txt` nor `setup.py` — fresh installs broke on import. Added to both.
- [x] `requirements.txt`'s pinned `numpy==1.20.1` **failed to build at all on Python 3.11**
  (confirmed: no wheel available, source build errored out) — not just staleness risk, it
  actively blocked installing the project from `requirements.txt` on any recent Python.
  Dropped all exact version pins from `requirements.txt` (now just `numpy`/`sympy`/`mpmath`/
  `icecream`, unpinned), matching `setup.py`'s already-unpinned `install_requires` (which now
  also lists `icecream`). Whole suite validated running against `numpy 2.4.6`/`sympy 1.14.0`.
- [ ] `examples/fasteners_examples/*.ipynb` import `inflect` (used only for cosmetic "1st/2nd/3rd"
  ordinal formatting in printed output) without declaring it anywhere — blocks running the
  example notebooks from a fresh environment.

## Confirmed by actually running the examples and test suite

Ran every example script/notebook and the full `unittest` suite against the code as of this
pass. Two of the bugs above (hardcoded paths, `BoltPattern` fatigue) were caught this way. Also
found and fixed some now-stale examples, and found the existing test suite is significantly out
of sync with the current API:

- [x] `examples/fatigue_examples/FatigueAnalysis_example.py` imported `uniform_stress`/
  `torsion_stress` from `me_toolbox.fatigue` — broken since `stress.py` moved to `me_toolbox.tools`
  (commit `ffbd80e`). Fixed the import. (Confirms the symbolic `Symbol`/`Eq`/`solveset` pattern in
  this file still works end-to-end today, for what it's worth.)
- [x] `examples/fasteners_examples/BoltPattern_example.ipynb` and `BoltPattern_example2.ipynb`
  had an f-string nesting `"` inside a `"`-delimited f-string
  (`f"...{["%.2f" % x for x in ...]}..."`) — a syntax error on Python < 3.12 (PEP 701's relaxed
  f-string grammar is 3.12+ only), so these notebooks couldn't even parse despite `setup.py`
  claiming `python_requires=">=3.9"`. Requoted to single quotes.
- [x] `examples/fasteners_examples/BoltPattern_example.ipynb` called
  `fastener.separation_safety_factor(...)`/`load_safety_factor(...)`/`proof_safety_factor(...)`
  on individual `ThreadedFastener` objects — those methods only exist on `BoltPattern` now (see
  `BoltPattern_example2.ipynb`, which already calls them correctly at the pattern level).
  Replaced with `pattern.<method>(verbose=True)`, matching example2's working style.
- [x] **The existing test suite was stale against the current API — 14 of 45 tests failed/errored.**
  Confirmed the owner: trust the current code, fix the tests. Fixed:
  - `test_bolt.py` (4 failures): was testing the *old* approximate geometry formulas
    (`diameter - (5/8)*height` etc.) and an *old* constructor semantics where the 4th
    positional arg was a raw `threaded_length` and `thread_length` was a separately computed
    standard value. Updated to the current code's Shigley Table 8-1 precise minor/pitch
    diameter constants (`d - 1.226869*pitch`, `d - 0.649519*pitch`) and `thread_length` being a
    direct constructor input (verified the new expected values by actually running the code).
  - `test_threaded_fastener.py` (5 errors, all `test_substrate_stiffness_*`): renamed to
    `member_stiffness` (both the assertions and the test method names).
  - `test_helical_compression_spring.py` `test_static_safety_factor_*` (2 errors): renamed to
    `test_static_analysis_*`, calling `static_analysis()` (values unchanged — confirmed by
    running the renamed method, same numbers as before).
  - `test_helical_compression_spring.py` `test_buckling`/`test_natural_frequency_*` (3
    failures): root cause identified precisely — `buckling()`/`natural_frequency()` use
    `sympy.sqrt` internally and return `sympy.Float`, and `unittest.assertAlmostEqual`'s
    `round(diff, places) == 0` check does not collapse a tiny (~1e-17) sympy `Float` residual to
    exactly 0 the way it does for a plain Python float (confirmed directly:
    `round(sympy.Float(-2.8e-17), 7) == 0` is `False`). Fixed by wrapping the actual value in
    `float(...)` before asserting. This is a concrete, reproduced instance of the general
    symbolic/numeric boundary hazard already logged under "Symbolic support" below.
  - All 45 tests pass now.

## Test coverage gaps

- [x] Every previously-untested class now has tests: `fatigue` (`EnduranceLimit`,
  `FatigueAnalysis`, `FailureCriteria` — 67 tests), `ExtensionSpring`/`HelicalTorsionSpring` (61
  tests), `gears` (`Gear`, `SpurGear`, `HelicalGear`, `Transmission` — 118 tests), `BoltPattern`
  (30 tests). Whole repo: 321 tests, all passing. All expected values were generated by
  actually running the current code (never invented), independently re-deriving closed-form
  formulas inline in assertions wherever natural, per instruction to trust current code over
  stale test expectations.
  - Surfaced along the way (logged separately above/below where relevant): the two
    `ExtensionSpring` bugs (`weight`/`__repr__`), and `Transmission.ZE` silently returning
    `None` instead of raising for an unrecognized gear material (documented as current
    behavior via `test_ZE_returns_none_for_invalid_material` in `test_transmission.py`, not
    fixed — decide if that should actually raise).
- [ ] No CI workflow to run the existing tests on push/PR.

## Existing TODOs left in the code

- [ ] `spur_gear.py`: low-cycle `YN` solution missing for hardness not in the graph; no way to
  calculate `Qv` per AGMA 2001-D04.
- [ ] `transmission.py`: no strength-improvement advice, no minimum-volume optimization, no
  multi-stage gear-train support.
- [ ] `threaded_fastener.py`: pre-torque calculation not implemented.
- [ ] `tools/stress.py`: stress calculations marked as needing improvement.

## Symbolic support (sympy)

- [ ] Typecheck inputs so it's clear which functions/properties tolerate a `sympy.Symbol` in
  place of a number and which don't. Right now symbolic support is an accident of not
  type-checking anywhere — a `Symbol` rides through plain arithmetic fine, but silently breaks
  (`TypeError: cannot determine truth value of Relational`, or a `numpy` type error) the moment
  it hits `np.interp`, `table_interpolation`, or any `if x > threshold:` branch. Deciding and
  enforcing which paths are numeric-only vs. symbolic-safe would turn that into a clear error at
  the call site instead of a confusing one deep in `numpy`/`sympy`.
- [ ] Build an actual supported way to get a symbolic report out of a calculation (equation with
  values substituted in, for hand-calc documentation), instead of it only working ad hoc when a
  `Symbol` happens to be passed in and nothing symbolic-unsafe is hit along the way. See the
  `HelicalCompressionSpring`/`HelicalTorsionSpring` pattern that used to live in
  `examples/springs_examples/old/` (deleted in `c27aa2c`) and still lives in
  `examples/fatigue_examples/FatigueAnalysis_example.py` — solve for a design variable via
  `sympy.Eq`/`solveset` and `.subs()` it back in. Worth deciding whether this is a first-class
  API (e.g. an opt-in symbolic mode on the closed-form Shigley formulas: `fatigue`,
  `stress.py`, spring/bolt geometry) rather than something that only works by accident.

## Getter/setter validation

- [ ] The only four `@x.setter`s in the codebase (`Spring.wire_diameter`, `Spring.diameter`,
  `Spring.spring_rate` in `me_toolbox/springs/spring.py`, and `EnduranceLimit.A95` in
  `me_toolbox/fatigue/endurance_limit.py`) are pure passthroughs — `self._x = x`, no validation.
  Add real checks in each setter (e.g. reject negative/zero geometry values, whatever range each
  quantity is physically valid in) instead of removing the setters — keep the encapsulation,
  give it a job.

## Assumptions to make configurable

- [ ] `Bolt.get_strength_prop`: stainless (A2/A4) proof strength is `Sp = 0.85 * Rp0.2`
  (`STAINLESS_PROOF_RATIO` in `fasteners/bolt.py`). ISO 3506-1 gives no proof strength, so the
  0.85 is our choice. Let the caller pass the ratio (or Sp directly), e.g.
  `get_strength_prop(d, 'A2-70', proof_ratio=0.9)`, and show it as an input on the Fasteners
  page. It feeds `estimate_preload` (0.75/0.90 * Fp) and the proof safety factor `np`.

## Smaller code-quality items

- [ ] `tools/helpers.py:23` has a bare `except Exception: continue` inside `print_atributes`
  that silently swallows any attribute-access error — narrow it to `AttributeError`.
- [ ] Delete leftover commented-out code (`bolt_pattern.py`, `helical_torsion_spring.py`,
  `extension_spring.py`, `bolt.py`) now that git history preserves it.
- [ ] Mixed error-reporting style throughout (`print()` warnings vs. raised exceptions vs.
  returned `None`/`"Error"` sentinels) — makes failure modes inconsistent across the same class
  hierarchy.
