from __future__ import annotations
import unittest
from eru.translation.scope_resolution import resolve_quantifier_scope_readings
class EP:
    def __init__(self,predicate,args,label): self.predicate,self.args,self.label=predicate,dict(args),label
class HC:
    def __init__(self,hi,relation,lo): self.hi,self.relation,self.lo=hi,relation,lo
class MRS:
    def __init__(self,rels,hcons,top="h0"): self.rels,self.hcons,self.top=rels,hcons,top
def fixture():
    rels=[EP("_chase_v_1",{"ARG0":"e1","ARG1":"x1","ARG2":"x2"},"h1"),
      EP("_dog_n_1",{"ARG0":"x1"},"h2"),EP("_cat_n_1",{"ARG0":"x2"},"h3"),
      EP("_every_q",{"ARG0":"x1","RSTR":"h10","BODY":"h11"},"h4"),
      EP("_a_q",{"ARG0":"x2","RSTR":"h12","BODY":"h13"},"h5")]
    hcs=[HC("h0","qeq","h1"),HC("h10","qeq","h2"),HC("h11","qeq","h1"),
      HC("h12","qeq","h3"),HC("h13","qeq","h1")]
    return MRS(rels,hcs),{id(ep):f"p{i}" for i,ep in enumerate(rels,1)}
class ScopeResolverTests(unittest.TestCase):
    def test_two_quantifiers_enumerate_both_orders(self):
        m,ids=fixture(); r=resolve_quantifier_scope_readings(m,ids,"c1")
        self.assertEqual(r["scope_resolution"]["status"],"COMPLETE")
        self.assertEqual({tuple(x["quantifier_order"]) for x in r["scope_readings"]},{("p4","p5"),("p5","p4")})
    def test_single_quantifier(self):
        m,ids=fixture(); m.rels=[e for e in m.rels if e.predicate not in {"_a_q","_cat_n_1"}]
        m.hcons=[h for h in m.hcons if h.hi not in {"h12","h13"}]; ids={id(e):ids[id(e)] for e in m.rels}
        self.assertEqual(len(resolve_quantifier_scope_readings(m,ids,"c1")["scope_readings"]),1)
    def test_no_quantifiers_not_applicable(self):
        m,ids=fixture(); m.rels=[e for e in m.rels if not e.predicate.endswith("_q")]
        self.assertEqual(resolve_quantifier_scope_readings(m,ids,"c1")["scope_resolution"]["status"],"NOT_APPLICABLE")
    def test_extra_scope_abstains(self):
        m,ids=fixture(); e=EP("_neg_a_1",{"ARG0":"e2","ARG1":"h20"},"h6")
        m.rels.append(e); m.hcons.append(HC("h20","qeq","h1")); ids[id(e)]="p6"
        r=resolve_quantifier_scope_readings(m,ids,"c1")
        self.assertEqual(r["scope_resolution"]["status"],"UNSUPPORTED_STRUCTURE"); self.assertEqual(r["scope_readings"],[])
    def test_cap_is_non_exhaustive(self):
        m,ids=fixture(); r=resolve_quantifier_scope_readings(m,ids,"c1",max_readings=1)
        self.assertEqual(r["scope_resolution"]["status"],"LIMIT_REACHED")
        self.assertFalse(r["scope_resolution"]["enumeration_complete"]); self.assertEqual(len(r["scope_readings"]),1)
    def test_invalid_cap(self):
        m,ids=fixture()
        with self.assertRaises(ValueError): resolve_quantifier_scope_readings(m,ids,"c1",max_readings=0)
if __name__=="__main__": unittest.main()
