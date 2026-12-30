"""Run a small multi-turn dialogue using explicit CBIT message content.

From the repository root:
    python examples/cbit_dialogue_demo.py
"""
from __future__ import annotations

from eru.dev.interface import DeveloperInterface
from eru.runtime.conversation_loop import ConversationLoop


def main() -> None:
    loop = ConversationLoop(DeveloperInterface())
    dialogue = (
        "ASSERTION: (DOG CAN BARK)",
        "QUESTION: ASK (DOG CAN BARK)",
        "QUESTION: ASK (DOG CAN FLY)",
        "ASSERTION: (DOG CAN FLY)",
        "QUESTION: ASK (DOG CAN FLY)",
        "QUESTION: ASK (DOG CAN BARK)",
    )

    for index, message in enumerate(dialogue, start=1):
        print(f"\nTURN {index}")
        print(f"USER> {message}")
        turn = loop.handle(message)
        if turn.cbit_output is None:
            print(f"ERU> STATUS: {turn.status}; CBIT: NONE")
        else:
            print(f"ERU> STATUS: {turn.status}; CBIT: {turn.cbit_output}")
        print(f"     {turn.english}")
        print(f"     reasoning-cycle: {turn.reasoning_cycle.final_status}")


if __name__ == "__main__":
    main()
