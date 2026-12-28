# Scenario Lab: Absurd Trolley Problems

The manually authored dataset at
`domains/scenarios/absurd_trolley.json` contains 28 hypothetical scenarios.
It is a test fixture, not a global knowledge package and not an executable
decision policy.

## Data boundaries

Each scenario has:

- A stable scenario ID used as its reasoning context.
- A title.
- A list of CBit tuple fact templates.
- Two named choices.
- An outcome record for each choice.
- Optional uncertainty notes.

Fact templates are intentionally context-free in the JSON file. A scenario
loader must attach the scenario ID as the CBit context when creating
propositions. This prevents facts from one hypothetical world from being
matched against facts from another.

The choice and outcome records are scenario metadata. They are not asserted
facts, action schemas, or evidence that an outcome actually occurred. A future
runner must model each choice hypothetically, retain its outcome provenance,
and avoid writing hypothetical effects into persistent world knowledge.

## Running the dataset tests

From the repository root:

```bash
python -m pytest -q tests/scenarios/test_absurd_trolley_dataset.py
```

The tests check all 28 IDs, uniqueness, CBit parser compatibility, context
isolation, two-choice structure, outcome references, and preservation of
uncertainty in the probability, poor-visibility, eternal-loop, and free-will
cases.

## Important limitations

- This is a manually structured scenario dataset, not a natural-language
  translator or general scenario parser.
- The current CBit parser accepts legacy component options beyond the latest
  intended TRIPLE / QUAD / PENTA model. These scenario facts use simple triples
  only to avoid relying on those disputed legacy shapes.
- The dataset does not assign moral priorities or provide a gold-standard
  answer key.
- Scenario outcome metadata is not yet connected to a hypothetical planner.
  Implementing that safely requires a runner that can branch hypothetical
  states without persisting them as observed facts.
- Some scenario details are intentionally marked unspecified. Do not fill
  those gaps with assumptions and then report the assumptions as supplied
  facts.
