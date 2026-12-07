# Optional series rules

Each series is required unless its `optional` rule says it may be absent from a session:

- `true`: the series may always be absent; `false`: it must always be present;
- an expression evaluated, when the series is absent, against the metadata of the session's other acquisitions (their own sidecars). Only the fields named in the rule are looked up.

<!-- rules: validated by tests/test_readme.py -->
| rule | GE 1.5T session | Siemens 3T session |
|---|---|---|
| `Manufacturer == 'GE'` | may be absent | required |
| `Manufacturer in ['GE', 'Philips'] and MagneticFieldStrength < 3` | may be absent | required |
| `not (Manufacturer == 'Siemens')` | may be absent | required |
| `(Manufacturer == 'Siemens' and MagneticFieldStrength >= 3) or Manufacturer == 'Philips'` | required | may be absent |

Grammar: comparisons of a metadata field with a string or number (`==`, `!=`, `<`, `<=`, `>`, `>=`), membership in a list (`Field in ['a', 'b']`), `and`, `or`, `not`, parentheses, and `true`/`false`. Nothing else is accepted (no function calls, attributes, arithmetic); rules are checked when the protocol is loaded, before any session is validated.

A rule cannot be evaluated, and validation reports an error, when a named field is absent from all the session's acquisitions, or has different values among them (e.g. two scanners in one session).

`forbids init` derives each series' rule from the exemplar data: the rule is true exactly for the instrument groups where some session lacks the series (a warning reports series present in only some sessions of a group, for review).
