"""Interactive human tester for the experimental Phase 2 act classifier."""

from __future__ import annotations

from eru.neural.act_model import LoadedActModel, load_act_checkpoint


def format_prediction(text: str, model: LoadedActModel) -> str:
    prediction = model.predict(text)
    unknown = model.vocabulary.unknown_tokens(text)
    lines = [
        f"INPUT: {text}",
        f"PREDICTED ACT: {prediction.communicative_act or 'ABSTAIN'}",
        f"CONFIDENCE: {prediction.confidence:.3f} (model score, not calibrated)",
        f"MARGIN: {prediction.margin:.3f}",
        f"STATUS: {'ABSTAINED' if prediction.abstained else 'CLASSIFIED'}",
        "UNSEEN TOKENS: " + (", ".join(unknown) if unknown else "(none)"),
        "TOP CANDIDATES:",
    ]
    lines.extend(
        f"  {label}: {probability:.3f}"
        for label, probability in prediction.probabilities[:3]
    )
    return "\n".join(lines)


def main() -> None:
    model = load_act_checkpoint()
    print("Phase 2 communicative-act playground. Type help or quit.")
    while True:
        try:
            command = input("act-test> ").strip()
        except EOFError:
            return
        if command.casefold() in {"quit", "exit"}:
            return
        if command.casefold() in {"help", "?"}:
            print("Enter any English utterance to classify; commands: help, info, quit")
            continue
        if command.casefold() == "info":
            print(
                f"Classes: {', '.join(model.labels)}; "
                f"vocabulary: {len(model.vocabulary.tokens)} tokens; "
                f"abstain below confidence {model.confidence_threshold:.2f} "
                f"or margin {model.margin_threshold:.2f}."
            )
            continue
        if command:
            prediction = model.predict(command)
            unknown = model.vocabulary.unknown_tokens(command)
            print(f"PREDICTED ACT: {prediction.communicative_act or 'ABSTAIN'}")
            print(
                f"CONFIDENCE: {prediction.confidence:.3f} "
                "(model score, not calibrated)"
            )
            print(f"MARGIN: {prediction.margin:.3f}")
            print(f"STATUS: {'ABSTAINED' if prediction.abstained else 'CLASSIFIED'}")
            print("UNSEEN TOKENS: " + (", ".join(unknown) if unknown else "(none)"))
            print("TOP CANDIDATES:")
            for label, probability in prediction.probabilities[:3]:
                print(f"  {label}: {probability:.3f}")


if __name__ == "__main__":
    main()
