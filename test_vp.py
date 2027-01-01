import unittest
from decimal import Decimal as D
from bom_core import Occurrence,Capture
from vp_core import *

def cap(node,section,name,qty="1",designation="",standard="",summary=True,unit=PIECE):
    return Capture(node[:-1],"Fixture",len(node),Occurrence(section,designation,name,standard,quantity=D(qty),unit=unit,token=str(node)),node,summary)
ROOT=Occurrence("Сборочные единицы","TEST-ROOT","Neutral fixture")
class TestVP(unittest.TestCase):
    def test_recursive_quantity(self):
        cs=[cap((1,),"Сборочные единицы","Module","2","M"),cap((1,1),OTHER,"Washer","3",standard="DOC"),cap((1,2),OTHER,"Washer","2",standard="DOC")]
        rows,_=selection(cs,ROOT);self.assertEqual(len(rows),1);self.assertEqual(rows[0].qty,D(10));self.assertEqual(rows[0].where,"M")
    def test_standard_default_excluded(self):
        cs=[cap((1,),STANDARD,"Standard"),cap((2,),OTHER,"Purchased")]
        self.assertEqual([p.name for p in selection(cs,ROOT)[0]],["Purchased"])
        self.assertEqual(len(selection(cs,ROOT,include_standard=True)[0]),2)
    def test_atomic_purchase(self):
        cs=[cap((1,),OTHER,"Bought module","2"),cap((1,1),OTHER,"Interior","4")]
        rows,status=selection(cs,ROOT);self.assertEqual([p.name for p in rows],["Bought module"]);self.assertEqual(status[1],"Внутри готового изделия")
    def test_exclude(self):
        cs=[cap((1,),OTHER,"Purchased")];self.assertFalse(selection(cs,ROOT,{0:False})[0])
    def test_include_manual(self):
        cs=[cap((1,),"Детали","Manual")];self.assertEqual(len(selection(cs,ROOT,{0:True})[0]),1)
    def test_revealed_not_counted(self):
        cs=[cap((1,),OTHER,"Revealed",summary=False),cap((1,1),OTHER,"Actual")]
        self.assertEqual([p.name for p in selection(cs,ROOT)[0]],["Actual"])
    def test_multiple_parents(self):
        cs=[cap((1,),"Сборочные единицы","M1","2","M1"),cap((2,),"Сборочные единицы","M2","3","M2"),cap((1,1),OTHER,"Purchased","2",standard="DOC"),cap((2,1),OTHER,"Purchased","1",standard="DOC")]
        p=selection(cs,ROOT)[0][0];self.assertEqual(p.qty,D(7));self.assertEqual(p.where,"M1; M2")
    def test_total(self):
        p=Purchase(("x",),"Group","Name",qty=D(2)).edited({"kits":"3","adjust":"0,5"});self.assertEqual(p.total,D("5.5"));self.assertEqual(p.values()[8],"5.5")
    def test_invalid_quantity(self):
        for val in ("NaN","Infinity","-1","abc"):
            with self.assertRaises(ValueError):decimal(val)
    def test_preview_groups(self):
        rows=[Purchase((i,),"Group",n,qty=D(1)) for i,n in enumerate(("Item 10","Item 2"))]
        plan=preview(rows);self.assertEqual(plan[0],("header","Group"));self.assertEqual(plan[1][1].name,"Item 2")
    def test_single_group(self):
        self.assertEqual(len(preview([Purchase((1,),"Group","One",qty=D(1))])),1)
    def test_distinct_docs(self):
        cs=[cap((1,),OTHER,"Name",standard="A"),cap((2,),OTHER,"Name",standard="B")]
        self.assertEqual(len(selection(cs,ROOT)[0]),2)
    def test_no_zero(self):
        with self.assertRaises(ValueError):validate([Purchase((1,),"Group","One")])

    def test_explicit_section_overrides_native_flag(self):
        from bom_core import classify
        self.assertEqual(classify(OTHER,True,True)[0],OTHER)
        self.assertEqual(classify("",True,True)[0],STANDARD)
    def test_metric_fastener_classification(self):
        from bom_core import fastener_section
        self.assertEqual(fastener_section(OTHER,"Винт М3","", "")[0],STANDARD)
        self.assertEqual(fastener_section(OTHER,"Винт М3×10","A","DIN 912")[0],STANDARD)
        self.assertEqual(fastener_section(OTHER,"Крепёж специальный","A","")[0],OTHER)
        self.assertEqual(fastener_section(OTHER,"Винт М3","TEST-CUSTOM","")[0],OTHER)
        self.assertEqual(fastener_section(OTHER,"P-channel","", "")[0],OTHER)
    def test_section_edit_recalculates(self):
        from bom_core import BOMModel
        m=BOMModel([cap((1,),OTHER,"Washer",standard="DOC"),cap((2,),OTHER,"Fixture",standard="DOC")],ROOT)
        self.assertEqual(len(selection(m.captures,m.root)[0]),2)
        m.change_section([0],STANDARD)
        self.assertEqual([r.name for r in selection(m.captures,m.root)[0]],["Fixture"])
    def test_renamed_group_resorts(self):
        p1=Purchase((1,),"A","Name 1",qty=D(2));p2=Purchase((2,),"B","Name 2",qty=D(1))
        rows=order([p1.edited({"group":"B","name":"Name 3"}),p2])
        self.assertEqual(preview(rows)[0],("header","B"))
        self.assertEqual(preview(rows)[2][1].name,"Name 3")

    def test_standard_group(self):
        cs=[cap((1,),STANDARD,"Bolt M3"),cap((2,),STANDARD,"Washer M3"),cap((3,),OTHER,"Purchased")]
        rows,_=selection(cs,ROOT,include_standard=True)
        standards=[p for p in rows if p.name in ("Bolt M3","Washer M3")]
        self.assertEqual(len(standards),2)
        self.assertTrue(all(p.group==STANDARD for p in standards))
        self.assertEqual(preview(rows).count(("header",STANDARD)),1)
        self.assertEqual(preview(standards[:1])[0],("header",STANDARD))
        self.assertNotIn(("header",STANDARD),preview(selection(cs,ROOT)[0]))

    def test_material_and_other_groups_and_recursive_totals(self):
        cs=[cap((1,),"Сборочные единицы","A","2","A"),
            cap((2,),"Сборочные единицы","B","3","B"),
            cap((1,1),OTHER,"Fixture","3",standard="DOC"),
            cap((1,2),MATERIALS,"Sheet","0.25",standard="SPEC",unit="м²"),
            cap((2,1),OTHER,"Fixture","2",standard="DOC"),
            cap((2,2),MATERIALS,"Sheet","0.5",standard="SPEC",unit="м²")]
        rows,_=selection(cs,ROOT)
        self.assertEqual([(p.group,p.qty,p.where) for p in rows],[(OTHER,D(12),"A; B"),(MATERIALS,D(2),"A; B")])
        self.assertIn(("header",OTHER),preview(rows))
        self.assertIn(("header",MATERIALS),preview(rows))
    def test_purchase_key_ignores_representation(self):
        a=cap((1,),OTHER,"Fixture","2",designation="ABC",standard="DOC")
        b=cap((2,),OTHER,"Fixture","3",designation="ABC",standard="DOC")
        a=replace(a,occurrence=replace(a.occurrence,kind="Part",source="A",material="Steel"))
        b=replace(b,occurrence=replace(b.occurrence,kind="Assembly",source="B",material="Aluminium"))
        rows,_=selection([a,b],ROOT)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0].qty,D(5))
        b=replace(b,occurrence=replace(b.occurrence,variant="2"))
        self.assertEqual(len(selection([a,b],ROOT)[0]),2)
    def test_material_units_never_merged(self):
        cs=[cap((1,),MATERIALS,"Tape","1",standard="DOC",unit="м"),cap((2,),MATERIALS,"Tape","2",standard="DOC",unit="кг")]
        self.assertEqual(len(selection(cs,ROOT)[0]),2)

    def test_tilde_escape_is_literal(self):
        from vp_kompas import escape_text
        self.assertEqual(escape_text("Item~3 ~+ ~~ # ^ $ & @"),"Item~~3 ~~+ ~~~~ ## ^^ $$ && @@")
        self.assertEqual(escape_text(escape_text("~3~~+")),"~~~~3~~~~~~~~+")
    def test_native_text_compare(self):
        from vp_kompas import escape_text,canonical_row,differences,REBUILD_PARSED_KEYS
        self.assertEqual(REBUILD_PARSED_KEYS,frozenset(((11,1),(12,1),(10,6))))
        self.assertEqual(escape_text("X $ &"),"X $$ &&")
        p=Purchase((1,),OTHER,"Fixture $ &",qty=D("1.25"))
        w=canonical_row(p.values())
        equivalent=list(p.values());equivalent[5]="1,250"
        self.assertEqual(canonical_row(equivalent),w)
        bad=list(w);bad[0]="Fixture"
        self.assertIn("Наименование",differences([tuple(bad)],[w]))
        self.assertEqual(differences([w],[w]),"")

    def test_display_breakdown_and_direct_root(self):
        cs=[cap((1,),OTHER,"Washer","8",standard="DOC"),cap((2,),"Assembly","M","2","MODULE-B"),cap((2,1),OTHER,"Washer","3",standard="DOC")]
        p=selection(cs,ROOT)[0][0]
        self.assertEqual(p.allocations,(("",D(8)),("MODULE-B",D(6))))
        self.assertEqual([x[4:9] for x in item_lines(p)],[("","8","","","8"),("MODULE-B","6","","","6"),("","14","","","14")])
        p=p.edited({"kits":"1","adjust":"2"})
        self.assertEqual(item_lines(p)[-2][4:9],("","","1","2","3"))
        self.assertEqual(item_lines(p)[-1][4:9],("","14","1","2","17"))
    def test_allocation_edit(self):
        p=Purchase((1,),"Group","One",qty=D(3),where="A; B",allocations=(("A",D(1)),("B",D(2))))
        with self.assertRaises(ValueError):p.edited({"qty":4})
        q=p.edited({"allocations":[("B","1.2"),("A","2"),("B","0.3")]})
        self.assertEqual(q.allocations,(("A",D(2)),("B",D("1.5"))))
        self.assertEqual(q.qty,D("3.5"))
    def test_form_numbering(self):
        ps=[Purchase((i,),OTHER,f"Item {i:02}",qty=D(1)) for i in range(60)]
        plan=list(layout_rows(ps))
        self.assertEqual([(plan[i][0],plan[i][1]) for i in (0,23,24,52,53)],[(1,1),(1,24),(2,1),(2,29),(3,1)])
    def test_numeric_spacing_does_not_change_quantity(self):
        from vp_kompas import quantity_text,canonical_row
        for v in ("1","12","123","2.5","0.001","1000000000000"):
            q=quantity_text(v)
            self.assertEqual(q.strip(),v)
            self.assertEqual(canonical_row(("",)*5+(q,))[5],v)

if __name__=="__main__":unittest.main()
