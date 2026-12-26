"""Small synthetic lab for inspecting Eru's relational-rule discoveries.

Run with:
    python -m demos.relational_rule_lab

The labels and measurements are deliberately generic. No domain rule is
provided; the learner searches the recorded numeric observations.
"""
from eru.knowledge.core.relational_rule_discoverer import RelationalRuleDiscoverer
from eru.knowledge.core.scientific_learning import ScientificLearningSystem


def record(learning, environment, values, outcome, source):
    learning.record_observation(
        environment, values, "observe", outcome, source=source
    )


def main():
    learning = ScientificLearningSystem()

    # Case A: different numeric values and irrelevant noise, same relationship.
    record(learning, "equality-lab",
           {"measure_a": "1", "measure_b": "1", "noise": "17"}, "CLASS_RED", "case-a1")
    record(learning, "equality-lab",
           {"measure_a": "4", "measure_b": "4", "noise": "203"}, "CLASS_RED", "case-a2")
    record(learning, "equality-lab",
           {"measure_a": "9", "measure_b": "9", "noise": "2"}, "CLASS_RED", "case-a3")
    # A same-expression counterexample: the association is no longer perfect.
    record(learning, "equality-lab",
           {"measure_a": "6", "measure_b": "6", "noise": "88"}, "CLASS_BLUE", "case-a4")

    # Case B: an independently generated arithmetic relationship.
    record(learning, "arithmetic-lab",
           {"part_x": "1", "part_y": "2", "combined": "3"}, "MATCH", "case-b1")
    record(learning, "arithmetic-lab",
           {"part_x": "5", "part_y": "7", "combined": "12"}, "MATCH", "case-b2")
    record(learning, "arithmetic-lab",
           {"part_x": "2", "part_y": "4", "combined": "9"}, "NO_MATCH", "case-b3")

    discoverer = RelationalRuleDiscoverer(learning)
    reports = (
        discoverer.discover(environment_id="equality-lab", action="observe"),
        discoverer.discover(environment_id="arithmetic-lab", action="observe"),
    )

    labels = {
        "PROMISING_IN_THIS_SAMPLE": "Promising in these examples",
        "MIXED_EVIDENCE": "Mixed evidence",
        "DOES_NOT_DISTINGUISH_OUTCOME": "Does not distinguish the outcome",
        "NOT_TESTED_AGAINST_COUNTEREXAMPLES": "Not tested against counterexamples",
    }

    for report in reports:
        print("\\n" + "=" * 72)
        print(f"EXPERIMENT: {report.environment_id}")
        print(f"I examined {report.observations_considered} examples.")
        print("=" * 72)
        if not report.candidates:
            print("I have not found a pattern repeated enough to investigate yet.")
            continue

        # Keep the first explanation readable. The full candidate list remains
        # available in the report for technical inspection and later testing.
        visible = report.candidates[:2]
        for index, candidate in enumerate(visible, start=1):
            print(f"\\nPATTERN {index} — {labels[candidate.assessment]}")
            print(candidate.plain_language_reasoning)
            print(f"Technical expression: {candidate.expression.text}")
            print("A couple of examples I checked:")
            for trace in candidate.traces[:2]:
                values = ", ".join(f"{name} was {value}" for name, value in trace.property_values)
                result = "supports this pattern" if trace.supports_candidate else "is an exception"
                print(f" - {values}; result: {trace.observed_outcome} ({result})")
        hidden_count = len(report.candidates) - len(visible)
        if hidden_count:
            print(f"\\nI found {hidden_count} other candidate patterns. "
                  "They are omitted here to keep this explanation readable.")
        print("\\nImportant: these are patterns in a small set of examples, "
              "not proven rules.")


if __name__ == "__main__":
    main()
