"""Consolidated BOM for general-purpose assemblies; no geometry read."""
from dataclasses import dataclass, field, replace
from collections import defaultdict
from decimal import Decimal,InvalidOperation
import re
import xml.etree.ElementTree as ET

SECTIONS=("Документация","Комплексы","Сборочные единицы","Детали","Стандартные изделия","Прочие изделия","Материалы","Комплекты")
ORDER={s:i for i,s in enumerate(SECTIONS)}
STANDARD=re.compile(r"(?i)(?<![\w])(?:ГОСТ\s+Р|ГОСТ|ОСТ|СТО|ТУ|ISO|DIN|EN|IEC|ANSI|ASME|ASTM)\s*[A-ZА-Я]*\s*\d[\dA-ZА-Я.\-/]*(?:\s*[-–:]\s*\d+)?")

def clean(value):
    return " ".join(str(value).split()) if value is not None else ""

def section_value(raw):
    """Read named sections in KOMPAS complex property 20, without guessing numeric codes."""
    if raw is None or not str(raw).strip():return ""
    raw=str(raw).strip()
    if not raw.startswith("<"):return clean(raw)
    if len(raw)>100000 or "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        raise ValueError("Недопустимый XML раздела")
    e=ET.fromstring(raw)
    byname={n.casefold():n for n in SECTIONS}
    direct=clean(e.get("value"))
    if direct.casefold() in byname:return byname[direct.casefold()]
    found=set()
    for node in e.iter():
        for v in [node.text,*node.attrib.values()]:
            val=clean(v).casefold()
            if val in byname:found.add(byname[val])
    if len(found)==1:return next(iter(found))
    if len(found)>1:raise ValueError("Указано несколько разделов спецификации")
    if "value" in e.attrib:return direct
    if not list(e) and e.tag.rsplit("}",1)[-1]=="document" and clean(e.text):return clean(e.text)
    # Named section field can also have a custom name.
    for node in e.iter():
        if node.tag.rsplit("}",1)[-1].casefold() in ("section","specificationsection"):
            name=clean(node.get("name") or node.get("title") or node.text)
            if name:return name
            number=clean(node.get("number") or node.get("code") or node.get("id"))
            if number.isdigit():return number
    raise ValueError("Неизвестная структура свойства раздела")

def default_section(is_detail=True,is_standard=False):
    return "Стандартные изделия" if is_standard else "Детали" if is_detail else "Сборочные единицы"

def classify(raw,is_detail=True,is_standard=False):
    value=section_value(raw)
    if not value:return default_section(is_detail,is_standard),""
    for s in SECTIONS:
        if value.casefold()==s.casefold():
            return s,("Раздел задан явно; нативный признак стандартного изделия отличается" if is_standard and s!="Стандартные изделия" else "")
    if not value.isdigit():return value,"Нестандартный раздел: проверьте"
    if is_standard:return "Стандартные изделия",""
    return "Не определён",f"Числовой код раздела {value}: проверьте стиль"

def parse_quantity(raw,custom_unit="",section=""):
    # Property 6 is usually an int or a string including the decimal or a unit.
    unit=clean(custom_unit)
    val=clean(raw)
    if not val:
        return Decimal(1),unit or "шт.","Количество не задано: принята 1 вставка"
    m=re.fullmatch(r"([+]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+))(?:\s*([A-Za-zА-Яа-яЁёµμ°%][A-Za-zА-Яа-яЁёµμ°%0-9²³. /-]*))?",val)
    if not m:raise ValueError("Нечисловое количество в свойствах")
    q=Decimal(m.group(1).replace(",","."))
    if not q.is_finite() or q<=0:raise ValueError("Недопустимое количество в свойствах")
    textunit=clean(m.group(2))
    def norm(u):
        u=clean(u).casefold()
        return "шт." if u in ("шт","шт.","штука","штук","pcs","pc","piece") else u
    warning=""
    if textunit and unit and norm(textunit)!=norm(unit):
        warning="Единицы количества и свойства единицы измерения различаются"
    unit=norm(textunit or unit) or "шт."
    if section=="Материалы" and not textunit and not custom_unit:
        warning="Единица материала не задана, количество из свойства 6"
    return q,unit,warning

# A standard reference or ordinary metric fastener name can flag a likely conflict
# without ever classifying an arbitrary electronic product by the first word.
def fastener_section(section,name,designation,document):
    if section!="Прочие изделия":return section,""
    fastener=re.match(r"(?i)^\s*(винт|болт|гайка|шпилька)\s+[mм]\s*\d+(?:[.,]\d+)?(?:\b|[xх×])",clean(name))
    if not fastener:return section,""
    norm=re.search(r"(?i)\b(?:ГОСТ(?:\s+Р)?|DIN|ISO|EN|ANSI|ASME)\s*\d",clean(document))
    if norm or (not clean(designation) or clean(designation).casefold()==clean(name).casefold()):
        return "Стандартные изделия","Крепёж отнесён к стандартным по наименованию; проверьте стандарт и раздел."
    return section,"Проверьте раздел: наименование похоже на стандартный крепёж."

def standard_from_text(*values):
    result=[]
    for value in values:
        for match in STANDARD.finditer(clean(value)):
            name=clean(match.group())
            if name not in result:result.append(name)
    return "; ".join(result)

@dataclass(frozen=True)
class Occurrence:
    section:str
    designation:str
    name:str
    standard:str=""
    material:str=""
    variant:str=""
    unit:str="шт."
    quantity:Decimal=Decimal(1)
    note:str=""
    source:str=""
    token:str=""
    warning:str=""
    kind:str=""

@dataclass
class Row:
    data:Occurrence
    quantity:Decimal=Decimal(0)
    occurrences:int=0
    notes:set=field(default_factory=set)
    sources:set=field(default_factory=set)
    warnings:set=field(default_factory=set)
    members:list=field(default_factory=list)
    def values(self,show_control=False,show_kind=False):
        d=self.data
        values=[d.section,d.designation,d.name,d.standard,self.quantity,d.unit,"; ".join(sorted(self.notes))]
        if show_control:values.append("; ".join(sorted(self.warnings)))
        if show_kind:values.append(d.kind)
        return values

HEADERS=["Раздел спецификации","Обозначение","Наименование","Стандарт / ТУ","Кол-во","Ед.","Примечание"]
DETAIL_HEADERS=["Уровень","Сборка (путь)"]+HEADERS
SERVICE_HEADERS=["Контроль","Тип объекта"]
def visible_headers(base,show_control=False,show_kind=False):
    return list(base)+([SERVICE_HEADERS[0]] if show_control else [])+([SERVICE_HEADERS[1]] if show_kind else [])

def group_key(o):
    # Retain explicit distinctions; missing identifying metadata does not justify merging unrelated sources.
    missing_identity=(not o.designation if o.section in ("Комплексы","Сборочные единицы","Детали","Комплекты","Документация") else not o.name or (o.section=="Стандартные изделия" and not o.standard))
    fallback=(o.source.casefold() or o.token) if missing_identity else ""
    return (o.section,o.designation,o.name,o.standard,o.material,o.variant,o.unit,fallback,o.kind)

class Aggregator:
    def __init__(self):
        self.rows={};self.scanned=0;self.excluded=0;self.issues=[]
    def add(self,o,index=None):
        if not o.quantity.is_finite() or o.quantity<=0:raise ValueError("Недопустимое количество")
        key=group_key(o)
        row=self.rows.get(key)
        if row is None:row=self.rows[key]=Row(o)
        row.quantity+=o.quantity;row.occurrences+=1
        if index is not None:row.members.append(index)
        if o.note:row.notes.add(o.note)
        if o.source:row.sources.add(o.source)
        if o.warning:row.warnings.add(o.warning)
        return row
    def finish(self):
        designations=defaultdict(list)
        for row in self.rows.values():
            d=row.data
            if d.designation and d.section in ("Комплексы","Сборочные единицы","Детали","Комплекты"):
                designations[(d.section,d.designation)].append(row)
            if len(row.sources)>1:row.warnings.add("Одна позиция из нескольких файлов")
        for rows in designations.values():
            if len(rows)>1:
                for row in rows:row.warnings.add("Одинаковое обозначение, разные свойства: строки не объединены")
        return sorted(self.rows.values(),key=lambda r:(ORDER.get(r.data.section,len(ORDER)),r.data.section.casefold(),r.data.designation.casefold(),r.data.name.casefold(),r.data.standard.casefold(),r.data.variant.casefold()))

@dataclass(frozen=True)
class Capture:
    parent_id:tuple
    parent_label:str
    level:int
    occurrence:Occurrence
    node_id:tuple=()
    summary_include:bool=True

@dataclass
class DetailRow:
    parent_id:tuple
    parent_label:str
    level:int
    row:Row
    @property
    def members(self):return self.row.members
    @property
    def data(self):return self.row.data
    def values(self,show_control=False,show_kind=False):return [self.level,self.parent_label]+self.row.values(show_control,show_kind)

class BOMModel:
    """One immutable-occurrence snapshot feeds the two independently exported views."""
    def __init__(self,captures,root=None):
        self.captures=list(captures)
        self.root=root or Occurrence('Сборочные единицы','',self.captures[0].parent_label if self.captures else 'Главная сборка')
        self.rebuild()
    def rebuild(self):
        indexed=identify_nodes(self.captures)
        summary=Aggregator();weights={():Decimal(1)}
        for node,i,c in indexed:
            parent_weight=weights.get(c.parent_id)
            if parent_weight is None:raise ValueError("Нарушена последовательность родительских сборок")
            o=c.occurrence
            if c.summary_include:summary.add(replace(o,quantity=o.quantity*parent_weight) if parent_weight!=1 else o,i)
            weights[node]=parent_weight*(o.quantity if o.unit=="шт." else Decimal(1))
        self.summary=summary.finish()
        self.tree_rows=build_tree(self.captures,self.root,indexed)
        self._details=None
    @property
    def details(self):
        # Legacy grouped export API is still available, but the new UI does not
        # aggregate the same occurrences a second time just to render its tree.
        if self._details is None:
            groups={};labels={}
            for i,c in enumerate(self.captures):
                if c.parent_id not in groups:
                    groups[c.parent_id]=Aggregator()
                    labels[c.parent_id]=(c.parent_label,c.level)
                groups[c.parent_id].add(c.occurrence,i)
            self._details=[]
            for pid in sorted(groups):
                label,level=labels[pid]
                self._details.extend(DetailRow(pid,label,level,r) for r in groups[pid].finish())
        return self._details
    def change_section(self,indices,section):
        section=clean(section)
        if not section or len(section)>200:raise ValueError("Введите корректное название раздела")
        for value in SECTIONS:
            if section.casefold()==value.casefold():section=value;break
        count=0
        for i in set(indices):
            c=self.captures[i];o=c.occurrence
            if o.section==section:continue
            warnings=[w for w in o.warning.split("; ") if w and not w.startswith(("Раздел не задан:","Раздел исправлен в BOM:","Нестандартный раздел:","Не прочитан раздел:","Числовой код раздела","Не найдено однозначное соответствие","Разные разделы у одинаковых вставок","Не удалось уточнить раздел по источнику"))]
            warnings.append("Раздел исправлен в BOM: "+o.section+" → "+section)
            standard=o.standard
            if section in ("Стандартные изделия","Прочие изделия","Материалы") and not standard:
                standard=standard_from_text(o.name,o.designation)
                if not standard:warnings.append("Стандарт / ТУ не найден")
            if section=="Материалы" and o.section!="Материалы":warnings.append("Проверьте единицу и физическое количество материала")
            if section!="Материалы" and o.unit!="шт.":warnings.append("Проверьте единицу количества после смены раздела")
            self.captures[i]=replace(c,occurrence=replace(o,section=section,standard=standard,warning="; ".join(dict.fromkeys(warnings))))
            count+=1
        if count:self.rebuild()
        return count

TREE_HEADERS=["Уровень","Обозначение","Наименование","Раздел спецификации","Стандарт / ТУ","Кол-во","Ед.","Примечание"]

@dataclass(frozen=True)
class TreeRow:
    node_id:tuple
    parent_id:tuple
    level:int
    data:Occurrence
    members:tuple
    has_children:bool=False
    def values(self,show_control=False,show_kind=False):
        o=self.data
        values=[self.level,o.designation,o.name,o.section,o.standard,o.quantity,o.unit,o.note]
        if show_control:values.append(o.warning)
        if show_kind:values.append(o.kind)
        return values

def identify_nodes(captures):
    counts=defaultdict(int);seen=set();indexed=[]
    for i,c in enumerate(captures):
        counts[c.parent_id]+=1
        node=c.node_id or c.parent_id+(counts[c.parent_id],)
        if node in seen or node[:-1]!=c.parent_id:
            raise ValueError("Некорректный идентификатор в дереве")
        seen.add(node);indexed.append((node,i,c))
    return indexed

def build_tree(captures,root,indexed=None):
    """Group equal leaf siblings only; keep actual assembly branches distinct."""
    children=defaultdict(list)
    indexed=identify_nodes(captures) if indexed is None else indexed
    parent_ids={c.parent_id for _,_,c in indexed}
    for node,i,c in indexed:children[c.parent_id].append((node,i,c.occurrence))
    rows=[TreeRow((),(),0,root,(),bool(children[()]))]
    consumed=0
    def direct(parent):
        ordered=[];groups={}
        for node,i,o in children.get(parent,()):
            if node in parent_ids:
                ordered.append((node,(i,),o,True));continue
            key=group_key(o)
            if key not in groups:
                row=Row(o)
                groups[key]=(node,row);ordered.append((node,row,None,False))
            row=groups[key][1]
            row.quantity+=o.quantity;row.members.append(i)
            if o.note:row.notes.add(o.note)
            if o.warning:row.warnings.add(o.warning)
        result=[]
        for node,indices,o,branch in ordered:
            if branch:result.append((node,indices,o,True))
            else:
                row=indices
                data=replace(row.data,quantity=row.quantity,note="; ".join(sorted(row.notes)),warning="; ".join(sorted(row.warnings)))
                result.append((node,tuple(row.members),data,False))
        return result
    stack=list(reversed(direct(())))
    while stack:
        node,members,o,branch=stack.pop();consumed+=len(members)
        rows.append(TreeRow(node,node[:-1],len(node),o,members,branch))
        if branch:stack.extend(reversed(direct(node)))
    if consumed!=len(captures):
        raise ValueError("В дереве есть компоненты без родительской сборки")
    return rows
