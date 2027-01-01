"""Civilian purchasing document preparation; no geometry changes."""
from dataclasses import dataclass,replace
from decimal import Decimal,InvalidOperation
from collections import defaultdict
import re
from bom_core import identify_nodes,group_key,clean,ORDER

OTHER="Прочие изделия"
STANDARD="Стандартные изделия"
MATERIALS="Материалы"
REPORT_SECTIONS=(STANDARD,OTHER,MATERIALS)
PIECE="шт."
HEADERS=("Наименование","Код продукции","Документ на поставку","Поставщик","Куда входит","На изделие","В комплекты","На регулир.","Всего","Примечание")
FIELDS=("name","code","supply","supplier","where","qty","kits","adjust","total","note")
EDIT_FIELDS=("group","name","code","supply","supplier","where","qty","kits","adjust","note")
EDIT_HEADERS=("Группа изделий",)+HEADERS[:8]+(HEADERS[-1],)
ZERO=Decimal(0)
def decimal(value):
    try:q=Decimal(str(value).strip().replace(",",".") or "0")
    except InvalidOperation as e:raise ValueError("Введите числовое количество.") from e
    if not q.is_finite() or q<0 or q>Decimal("1000000000000"):raise ValueError("Недопустимое количество.")
    return q

def fmt(q,empty=False):
    if empty and not q:return ""
    return format(q,"f").rstrip("0").rstrip(".") if "." in format(q,"f") else format(q,"f")

def natural(s):
    return tuple((1,int(t)) if t.isdigit() else (0,t.casefold()) for t in re.split(r"(\d+)",s))

@dataclass(frozen=True)
class Purchase:
    identity:tuple
    group:str
    name:str
    code:str=""
    supply:str=""
    supplier:str=""
    where:str=""
    qty:Decimal=ZERO
    kits:Decimal=ZERO
    adjust:Decimal=ZERO
    note:str=""
    unit:str=PIECE
    warning:str=""
    allocations:tuple=()  # (parent designation, quantity), including direct root (empty name)
    @property
    def total(self):return self.qty+self.kits+self.adjust
    def values(self):
        return (self.name,self.code,self.supply,self.supplier,self.where,fmt(self.qty),fmt(self.kits,True),fmt(self.adjust,True),fmt(self.total),self.note)
    def edited(self,values):
        changes={k:decimal(v) if k in ("qty","kits","adjust") else v if k=="allocations" else clean(v) for k,v in values.items()}
        p=replace(self,**changes)
        if "allocations" in changes:
            a=merge_allocations(changes["allocations"])
            p=replace(p,allocations=a,where="; ".join(w for w,q in a if w),qty=sum((q for w,q in a),ZERO))
        elif self.allocations and (p.qty!=self.qty or p.where!=self.where):
            if len(self.allocations)>1:raise ValueError("\u0418\u0437\u043c\u0435\u043d\u0438\u0442\u0435 \u043a\u043e\u043b\u0438\u0447\u0435\u0441\u0442\u0432\u0430 \u0438 \u043e\u0431\u043e\u0437\u043d\u0430\u0447\u0435\u043d\u0438\u044f \u0432 \u0441\u0442\u0440\u043e\u043a\u0430\u0445 \u0440\u0430\u0437\u0431\u0438\u0432\u043a\u0438.")
            p=replace(p,allocations=((p.where,p.qty),))
        if not p.name or not p.group:raise ValueError("Укажите группу и наименование.")
        if p.total<=0:raise ValueError("Всего должно быть больше нуля.")
        return p

def group_name(o):
    return clean(o.section) or "Без раздела"

def purchase_key(o):
    """Purchase identity independent of assembly level or CAD representation."""
    if o.section not in REPORT_SECTIONS:return group_key(o)
    name=clean(o.name);designation=clean(o.designation);standard=clean(o.standard)
    # A missing name or unspecified standard on standard hardware is ambiguous.
    fallback=(o.source.casefold() or o.token) if (not name and not designation) or (o.section==STANDARD and not standard and not designation) else ""
    material=clean(o.material) if o.section==MATERIALS else ""
    return (o.section,designation,name,standard,material,clean(o.variant),o.unit,fallback,"purchase")

def selection(captures,root,overrides=None,include_standard=False):
    overrides=overrides or {}
    factors={():Decimal(1)}
    info={():root}
    stop={():False}
    status={}
    buckets={}
    for node,i,c in identify_nodes(captures):
        o=c.occurrence
        if c.parent_id not in factors:raise ValueError("Нарушена структура сборки.")
        multiplier=factors[c.parent_id]
        facts=o.quantity*multiplier
        factors[node]=multiplier*(o.quantity if o.unit==PIECE else Decimal(1))
        info[node]=o
        blocked=stop[c.parent_id]
        candidate=(o.section in (OTHER,MATERIALS) or (include_standard and o.section==STANDARD)) and c.summary_include
        selected=bool(overrides.get(i,candidate)) and c.summary_include and not blocked
        status[i]="Включено" if selected else "Внутри готового изделия" if blocked else "Не включено"
        stop[node]=blocked or selected or (o.section in REPORT_SECTIONS and c.summary_include)
        if not selected:continue
        ident=purchase_key(o)
        where=clean(info[c.parent_id].designation)
        if not where and c.parent_id:where=clean(info[c.parent_id].name)
        if not where and not c.parent_id:where=""
        if ident not in buckets:
            name=o.name or o.designation or "Без наименования"
            buckets[ident]=[Purchase(ident,group_name(o),name,supply=o.standard,qty=ZERO,unit=o.unit),defaultdict(lambda:ZERO),set(),set()]
        p,parents,notes,warnings=buckets[ident]
        parents[where if c.parent_id else ""]+=facts
        if o.note:notes.add(o.note)
        if o.unit!=PIECE:
            notes.add("Ед. изм.: "+o.unit);warnings.add("Проверьте единицу измерения")
        if o.warning:warnings.add(o.warning)
        if not o.standard:warnings.add("Не задан документ на поставку")
        if o.section==MATERIALS:warnings.add("Материал включён по правилам этого отчёта; проверьте применимость ВП")
        elif o.section!=OTHER:warnings.add("Включено вручную или по расширенному режиму, проверьте применимость ГОСТ")
        if c.parent_id and not info[c.parent_id].designation:warnings.add("У непосредственной сборки не задано обозначение")
        buckets[ident][0]=replace(p,qty=p.qty+facts)
    rows=[]
    for p,parents,notes,warn in buckets.values():
        allocations=merge_allocations(parents.items())
        rows.append(replace(p,where="; ".join(w for w,q in allocations if w),allocations=allocations,note="; ".join(sorted(notes)),warning="; ".join(sorted(warn))))
    return order(rows),status

def merge_allocations(entries):
    result=defaultdict(lambda:ZERO)
    for where,qty in entries:
        result[clean(where)]+=decimal(qty)
    return tuple(sorted(((w,q) for w,q in result.items() if q),key=lambda x:natural(x[0])))

def item_lines(p):
    """Visible entries, with all per-parent quantities and a separate total."""
    if len(p.allocations)<=1:return [p.values()]
    if sum((q for w,q in p.allocations),ZERO)!=p.qty:raise ValueError("Сумма по сборкам не совпадает с количеством изделия.")
    lines=[]
    for i,(where,qty) in enumerate(p.allocations):
        fields=list(p.values() if i==0 else ("",)*10)
        fields[4:9]=[where,fmt(qty),"","",fmt(qty)]
        lines.append(tuple(fields))
    # Manual extra quantities are not attributed to an arbitrary subassembly.
    if p.kits or p.adjust:
        lines.append(("","","","","","",fmt(p.kits,True),fmt(p.adjust,True),fmt(p.kits+p.adjust),""))
    lines.append(("","","","","",fmt(p.qty),fmt(p.kits,True),fmt(p.adjust,True),fmt(p.total),""))
    return lines

def layout_rows(rows):
    """Shared logical rows for preview and native export; standard form fixed row counts."""
    page=1;line=0
    for kind,value in preview(rows):
        entries=[(kind,value,(value,)+("",)*9)] if kind=="header" else [("item" if i==0 else "detail",value,cells) for i,cells in enumerate(item_lines(value))]
        for kind,value,cells in entries:
            line+=1
            if line>(24 if page==1 else 29):page+=1;line=1
            yield page,line,kind,value,cells

def order(rows):
    return sorted(rows,key=lambda p:(ORDER.get(p.group,len(ORDER)),natural(p.group),natural(p.name),natural(p.supply),p.where))

def preview(rows):
    result=[]
    last=None
    counts=defaultdict(int)
    for p in rows:counts[p.group]+=1
    for p in order(rows):
        if p.group!=last:
            if counts[p.group]>1 or p.group in REPORT_SECTIONS:result.append(("header",p.group))
            last=p.group
        result.append(("item",p))
    return result

def validate(rows):
    if not rows:raise ValueError("В ведомости нет изделий.")
    for p in rows:
        if not p.name or not p.group or p.total<=0 or any(decimal(x)<0 for x in (p.qty,p.kits,p.adjust)):
            raise ValueError("Проверьте наименование, группу и количество.")
    return [(p.name,p.warning or ("" if p.supply else "Не задан документ на поставку")) for p in rows if p.warning or not p.supply]
