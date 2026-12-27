from __future__ import annotations

import unittest

from eru.knowledge.core.backstory_instances import (
    apply_shared_curriculum_to_instances,
    create_backstory_instances,
)
from eru.knowledge.core.foundation_curriculum import foundation_curriculum_v1
from eru.knowledge.core.semantic_core import PropositionAssessment
from eru.knowledge.core.triple_rules import (
    RuleSafety,
    TriplePattern,
    TripleRule,
    Variable,
)


class CurriculumInferenceTests(unittest.TestCase):
    def test_explicit_two_premise_rule_derives_with_context_and_trace(self):
        ai_eru, human_eru = create_backstory_instances()
        apply_shared_curriculum_to_instances(
            (ai_eru, human_eru),
            foundation_curriculum_v1(),
        )

        workspace = ai_eru.interface.workspace
        core = workspace.reasoner.core
        context = ai_eru.instance_id

        gene = Variable("gene")
        dna = Variable("dna")
        information = Variable("information")
        scoped = {"context": context, "context_is_set": True}

        # This is an explicitly supplied, defeasible experimental rule. It is
        # not part of the curriculum and is not presented as a discovered rule.
        rule = TripleRule(
            "experimental gene-region information inheritance",
            (
                TriplePattern(gene, "IS_REGION_OF", dna, **scoped),
                TriplePattern(dna, "CARRIES", information, **scoped),
            ),
            TriplePattern(gene, "CARRIES", information, **scoped),
            safety=RuleSafety.DEFEASIBLE,
        )

        run = workspace.infer(
            (rule,),
            context_scope=(context,),
        )

        self.assertTrue(run.converged)
        self.assertEqual(len(run.inferences), 1)
        conclusion = run.inferences[0].conclusion

        subject = core.resolve_referent(conclusion.subject)
        obj = core.resolve_referent(conclusion.object)
        self.assertEqual(subject.label, "GENE")
        self.assertEqual(conclusion.predicate, "CARRIES")
        self.assertEqual(obj.label, "HEREDITARY_INFORMATION")
        self.assertEqual(conclusion.context, context)
        self.assertIs(
            core.assessment_for(conclusion.id),
            PropositionAssessment.INFERRED,
        )

        # The conclusion has a derivation, not fabricated direct evidence.
        self.assertEqual(core.evidence_for(conclusion.id), ())
        trace = workspace.reasoner.explain(conclusion.id)
        self.assertEqual(len(trace.derivations), 1)
        derivation = trace.derivations[0]
        self.assertEqual(
            derivation.rule,
            "experimental gene-region information inheritance",
        )
        self.assertEqual(
            tuple(premise.statement.predicate for premise in derivation.premises),
            ("IS_REGION_OF", "CARRIES"),
        )
        self.assertEqual(
            tuple(premise.statement.assessment for premise in derivation.premises),
            (PropositionAssessment.SUPPORTED, PropositionAssessment.SUPPORTED),
        )
        premise_labels = tuple(
            (
                core.resolve_referent(premise.statement.subject).label,
                premise.statement.predicate,
                core.resolve_referent(premise.statement.object).label,
            )
            for premise in derivation.premises
        )
        self.assertEqual(
            premise_labels,
            (
                ("GENE", "IS_REGION_OF", "DNA"),
                ("DNA", "CARRIES", "HEREDITARY_INFORMATION"),
            ),
        )

        # The other Eru has the same curriculum but a separate core. The
        # derived proposition is not copied or shared across instances.
        human_core = human_eru.interface.workspace.reasoner.core
        human_has_conclusion = any(
            proposition.predicate == "CARRIES"
            and proposition.context == human_eru.instance_id
            and human_core.resolve_referent(proposition.subject).label == "GENE"
            and human_core.resolve_referent(proposition.object).label
            == "HEREDITARY_INFORMATION"
            for proposition in human_core.propositions()
        )
        self.assertFalse(human_has_conclusion)


if __name__ == "__main__":
    unittest.main()
