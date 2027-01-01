"""Run a short, open-ended 2D object-world exploration.

Run:
    python -m demos.object_world_lab

No objective or terminal state exists. The run stops only because the demo
uses a fixed action budget.
"""
from eru.knowledge.core.interactive_scientific_exploration import (
    InteractiveScientificExplorationSession,
)
from eru.knowledge.core.scientific_learning_cycle import ScientificLearningCycle
from eru.knowledge.core.object_world_environment import (
    LeastTriedActionPolicy,
    ObjectWorldAdapter,
)


def main():
    world = ObjectWorldAdapter()
    policy = LeastTriedActionPolicy()
    cycle = ScientificLearningCycle()

    print("OPEN-ENDED OBJECT WORLD")
    print("There is no goal, score, win, or loss. Watching the world is the point.")
    print("\nStarting world:")
    print(world.render())

    max_actions = 12
    for step in range(max_actions):
        state = world.observe()
        actions = world.available_actions()
        action = policy(state, actions)
        print(f"\nSTEP {step + 1}")
        print("Visible actions:", ", ".join(actions))
        print("Eru's exploration choice:", action)
        print("Explanation:", policy.last_explanation)

        # The session performs one action at a time, preserving the live world.
        # Use a one-action session call so the changing state is visible.
        one_step = InteractiveScientificExplorationSession(
            cycle,
            world,
            action_policy=lambda _state, _actions, selected=action: selected,
            use_discriminating_experiments=False,
            # This is an isolated local simulation. The demo explicitly
            # authorizes only actions still exposed by the live adapter.
            action_guard=lambda candidate, visible: (
                not world.is_terminal and candidate in world.available_actions()
            ),
        ).run(max_actions=1)
        transition = world.history[-1]
        print("What happened:", transition.outcome.replace("_", " ").lower())
        print("World now:")
        print(world.render())

    print("\nRUN SUMMARY")
    print(f"Actions performed: {len(world.history)}")
    print(f"Observations recorded by Eru: {len(cycle.learning.observations())}")
    print("Stop reason: ACTION_BUDGET_REACHED (the world itself did not end)")
    print("\nRecorded discoveries remain provisional; no rule was promoted to truth.")


if __name__ == "__main__":
    main()
