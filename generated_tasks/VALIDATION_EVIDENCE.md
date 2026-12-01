# Harbor v0.25.x Validation & Mutation Evidence

- **Repository:** `https://github.com/pallets/click.git`
- **Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Generator Mode:** `blueprint` (`ast-blueprint-catalog-v1`)
- **Tasks Validated:** `5/5`
- **Distinct Subsystems:** `5/5`
- **Instruction Token Jaccard:** avg=`0.1581`, max=`0.2129`
- **Modified Symbol Jaccard:** max=`0.0` (`22` unique symbols)

| Task ID | Harbor Lint | `nop` (2x) | `oracle` (2x) | Mutation Score | Docker (`nop`/`oracle`) | Valid |
|---|---|---|---|---|---|---|
| `click-choice-completion-descriptions` | PASS | `0.0 / 0.0` | `1.0 / 1.0` | `8/8 (100%)` | `0.0 / 1.0` | YES |
| `click-group-command-aliases` | PASS | `0.0 / 0.0` | `1.0 / 1.0` | `8/8 (100%)` | `0.0 / 1.0` | YES |
| `click-help-examples-section` | PASS | `0.0 / 0.0` | `1.0 / 1.0` | `2/2 (100%)` | `0.0 / 1.0` | YES |
| `click-ip-network-param-type` | PASS | `0.0 / 0.0` | `1.0 / 1.0` | `8/8 (100%)` | `0.0 / 1.0` | YES |
| `click-option-conflicts-with` | PASS | `0.0 / 0.0` | `1.0 / 1.0` | `8/8 (100%)` | `0.0 / 1.0` | YES |

## `click-choice-completion-descriptions`
- **Harbor Lint Findings:** 0
- **nop Run 1 (`0/3` f2p, `734/734` p2p, `6.941s`):** reward `0.0`
- **oracle Run 1 (`3/3` f2p, `734/734` p2p, `5.632s`):** reward `1.0`
- **Docker Harbor Run (`harbor run -a nop/oracle`):** nop=`0.0`, oracle=`1.0`
- **AST Mutants (8/8 killed):**
  - `M01` (`src/click/types.py:385`, `negate_branch`): **KILLED** — Negate if condition: `isinstance(choices, cabc.Mapping)` -> `not (isinstance(choices, cabc.Mapping))`
  - `M02` (`src/click/types.py:389`, `negate_branch`): **KILLED** — Negate if condition: `descriptions is not None` -> `not (descriptions is not None)`
  - `M03` (`src/click/types.py:512`, `negate_branch`): **KILLED** — Negate if condition: `choice in self.descriptions` -> `not (choice in self.descriptions)`
  - `M04` (`src/click/types.py:379`, `flip_bool`): **KILLED** — Flip boolean constant `True` -> `False`
  - `M05` (`src/click/types.py:389`, `flip_comparison`): **KILLED** — Swap comparison: `descriptions is not None` -> `descriptions is None`
  - `M06` (`src/click/types.py:512`, `flip_comparison`): **KILLED** — Swap comparison: `choice in self.descriptions` -> `choice not in self.descriptions`
  - `M07` (`src/click/types.py:516`, `negate_branch`): **KILLED** — Negate if condition: `self.normalize_choice(key, ctx) == target` -> `not (self.normalize_choice(key, ctx) == target)`
  - `M08` (`src/click/types.py:387`, `negate_branch`): **KILLED** — Negate if condition: `desc` -> `not (desc)`

## `click-group-command-aliases`
- **Harbor Lint Findings:** 0
- **nop Run 1 (`0/3` f2p, `129/129` p2p, `3.958s`):** reward `0.0`
- **oracle Run 1 (`3/3` f2p, `129/129` p2p, `3.684s`):** reward `1.0`
- **Docker Harbor Run (`harbor run -a nop/oracle`):** nop=`0.0`, oracle=`1.0`
- **AST Mutants (8/8 killed):**
  - `M01` (`src/click/core.py:1820`, `negate_branch`): **KILLED** — Negate if condition: `name in self._aliases` -> `not (name in self._aliases)`
  - `M02` (`src/click/core.py:1847`, `negate_branch`): **KILLED** — Negate if condition: `clean_aliases` -> `not (clean_aliases)`
  - `M03` (`src/click/core.py:2009`, `negate_branch`): **KILLED** — Negate if condition: `cmd is not None` -> `not (cmd is not None)`
  - `M04` (`src/click/core.py:2012`, `negate_branch`): **KILLED** — Negate if condition: `canonical is not None` -> `not (canonical is not None)`
  - `M05` (`src/click/core.py:1820`, `flip_comparison`): **KILLED** — Swap comparison: `name in self._aliases` -> `name not in self._aliases`
  - `M06` (`src/click/core.py:1821`, `drop_raise`): **KILLED** — Suppress exception raise: `raise ValueError(f'Command name {name!r} conflicts with an existing alias.')` -> `pass`
  - `M07` (`src/click/core.py:1826`, `flip_bool_op`): **KILLED** — Replace `or` with `and`
  - `M08` (`src/click/core.py:1828`, `negate_branch`): **KILLED** — Negate if condition: `not alias` -> `not (not alias)`

## `click-help-examples-section`
- **Harbor Lint Findings:** 0
- **nop Run 1 (`0/3` f2p, `179/179` p2p, `3.878s`):** reward `0.0`
- **oracle Run 1 (`3/3` f2p, `179/179` p2p, `3.566s`):** reward `1.0`
- **Docker Harbor Run (`harbor run -a nop/oracle`):** nop=`0.0`, oracle=`1.0`
- **AST Mutants (2/2 killed):**
  - `M01` (`src/click/core.py:1327`, `negate_branch`): **KILLED** — Negate if condition: `self.examples` -> `not (self.examples)`
  - `M02` (`src/click/formatting.py:283`, `negate_branch`): **KILLED** — Negate if condition: `not examples` -> `not (not examples)`

## `click-ip-network-param-type`
- **Harbor Lint Findings:** 0
- **nop Run 1 (`0/3` f2p, `71/71` p2p, `2.926s`):** reward `0.0`
- **oracle Run 1 (`3/3` f2p, `71/71` p2p, `2.809s`):** reward `1.0`
- **Docker Harbor Run (`harbor run -a nop/oracle`):** nop=`0.0`, oracle=`1.0`
- **AST Mutants (8/8 killed):**
  - `M01` (`src/click/types.py:910`, `negate_branch`): **KILLED** — Negate if condition: `version not in (None, 4, 6)` -> `not (version not in (None, 4, 6))`
  - `M02` (`src/click/types.py:923`, `negate_branch`): **KILLED** — Negate if condition: `self.version == 4` -> `not (self.version == 4)`
  - `M03` (`src/click/types.py:925`, `negate_branch`): **KILLED** — Negate if condition: `self.version == 6` -> `not (self.version == 6)`
  - `M04` (`src/click/types.py:937`, `negate_branch`): **KILLED** — Negate if condition: `isinstance(value, ipaddress.IPv4Network)` -> `not (isinstance(value, ipaddress.IPv4Network))`
  - `M05` (`src/click/types.py:946`, `negate_branch`): **KILLED** — Negate if condition: `isinstance(value, ipaddress.IPv6Network)` -> `not (isinstance(value, ipaddress.IPv6Network))`
  - `M06` (`src/click/types.py:955`, `negate_branch`): **KILLED** — Negate if condition: `not isinstance(value, str)` -> `not (not isinstance(value, str))`
  - `M07` (`src/click/types.py:908`, `flip_bool`): **KILLED** — Flip boolean constant `False` -> `True`
  - `M08` (`src/click/types.py:910`, `flip_comparison`): **KILLED** — Swap comparison: `version not in (None, 4, 6)` -> `version in (None, 4, 6)`

## `click-option-conflicts-with`
- **Harbor Lint Findings:** 0
- **nop Run 1 (`0/4` f2p, `817/817` p2p, `7.857s`):** reward `0.0`
- **oracle Run 1 (`4/4` f2p, `817/817` p2p, `4.738s`):** reward `1.0`
- **Docker Harbor Run (`harbor run -a nop/oracle`):** nop=`0.0`, oracle=`1.0`
- **AST Mutants (8/8 killed):**
  - `M01` (`src/click/core.py:177`, `negate_branch`): **KILLED** — Negate if condition: `not conflicts_with` -> `not (not conflicts_with)`
  - `M02` (`src/click/core.py:182`, `negate_branch`): **KILLED** — Negate if condition: `norm and norm not in seen` -> `not (norm and norm not in seen)`
  - `M03` (`src/click/core.py:197`, `negate_branch`): **KILLED** — Negate if condition: `not param.name or not param.conflicts_with` -> `not (not param.name or not param.conflicts_with)`
  - `M04` (`src/click/core.py:199`, `negate_branch`): **KILLED** — Negate if condition: `not _is_explicit(param.name)` -> `not (not _is_explicit(param.name))`
  - `M05` (`src/click/core.py:1421`, `negate_branch`): **KILLED** — Negate if condition: `not ctx.resilient_parsing` -> `not (not ctx.resilient_parsing)`
  - `M06` (`src/click/core.py:2435`, `negate_branch`): **KILLED** — Negate if condition: `self.name and self.name in self.conflicts_with` -> `not (self.name and self.name in self.conflicts_with)`
  - `M07` (`src/click/core.py:3470`, `negate_branch`): **KILLED** — Negate if condition: `'conflicts_with' in extra` -> `not ('conflicts_with' in extra)`
  - `M08` (`src/click/core.py:3562`, `negate_branch`): **KILLED** — Negate if condition: `self.conflicts_with` -> `not (self.conflicts_with)`
