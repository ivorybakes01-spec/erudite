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

    for report in reports:
        print("\n" + "=" * 72)
        print(f"TEST ENVIRONMENT: {report.environment_id}")
        print(f"Observations examined: {report.observations_considered}")
        print("=" * 72)
        if not report.candidates:
            print("No candidate reached the minimum support threshold.")
            continue
        for candidate in report.candidates:
            print(f"\nCandidate: {candidate.expression.text} -> {candidate.outcome}")
            print(f"Evidence: {candidate.support_count} supporting; "
                  f"{candidate.challenge_count} challenging")
            print("Eru's explanation:")
            print(candidate.english_reasoning)
            print("Evidence trace:")
            for trace in candidate.traces:
                print(" - " + trace.explanation)


if __name__ == "__main__":
    main()
