"""Tiny interactive conversation over the proof-driven response layer."""

from __future__ import annotations

import argparse
from pathlib import Path

from eru.retrieval.cold_hot_query import ColdHotProofQuery
from eru.knowledge.stores.knowledge_store import PersistentKnowledgeStore
from eru.runtime.response import ResponseLayer


class ConversationSession:
    """Route statements to teaching and questions to proof-backed responses."""

    def __init__(self, database: str | Path = "conversation.sqlite") -> None:
        self.store = PersistentKnowledgeStore(database)
        self.responder = ResponseLayer(ColdHotProofQuery(self.store))

    def handle(self, text: str) -> str:
        stripped = text.strip()
        if not stripped:
            return ""
        if stripped.endswith("?"):
            return self.responder.respond(stripped)
        return self.responder.acknowledge(stripped)

    def close(self) -> None:
        self.store.close()

    def __enter__(self) -> "ConversationSession":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the small proof-driven conversation demo.")
    parser.add_argument(
        "--database",
        default="conversation.sqlite",
        help="SQLite knowledge file (default: conversation.sqlite)",
    )
    args = parser.parse_args()
    print("Type a statement or question. Type 'quit' to exit.")
    with ConversationSession(args.database) as session:
        while True:
            try:
                text = input("> ")
            except EOFError:
                print()
                break
            if text.strip().lower() in {"quit", "exit"}:
                break
            response = session.handle(text)
            if response:
                print(response)


if __name__ == "__main__":
    main()
