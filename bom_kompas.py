"""Read-only native API7 BOM adapter. No rebuild, load, save or geometry."""
from pathlib import Path
import os
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from dataclasses import replace
from time import perf_counter
from bom_core import Aggregator,Occurrence,Capture,clean,classify,section_value,standard_from_text,parse_quantity,default_section,fastener_section
from connection import connect,bind

def array(v):
    return () if v is None else v if isinstance(v,(tuple,list)) else (v,)

class Reader:
    def __init__(self):
        self.a5,self.a7,self.api7,self.c3,self.cache,self.iid=connect()
        self.manager=self.cast(self.a7,"IPropertyMng")
    def cast(self,obj,name):
        # Native generated objects already expose the correct interface in common cases.
        if isinstance(obj,getattr(self.api7,name,())):return obj
        return bind(obj,self.api7,name,self.cache,self.iid)
    def setup(self,doc):
        self.doc=doc
        self.props={}
        self.custom={}
        for p in array(self.manager.GetProperties(doc)):
            if p is None:continue
            p=self.cast(p,"IProperty")
            self.props[int(p.Id)]=p
            self.custom[clean(p.Name).casefold()]=p
        for k in (4,5,6,7,9,20,60):
            if k not in self.props:self.props[k]=self.manager.GetProperty(doc,float(k))
    def simple(self,keeper,p):
        if p is None:return None
        result=keeper.GetPropertyValue(p,None,False,None)
        if not isinstance(result,tuple) or len(result)!=3:raise RuntimeError("Неизвестный ответ GetPropertyValue")
        ok,value,_=result
        return value if ok else None
    def text(self,keeper,p):
        v=self.simple(keeper,p)
        if v is not None:return clean(v)
        if p is not None:
            raw,_=keeper.GetComplexPropertyValue(p,None)
            if raw:
                try:return section_value(raw)
                except Exception:raise ValueError("Нечитаемое сложное свойство "+str(p.Name))
        return ""
    def custom_value(self,keeper,*names):
        for name in names:
            p=self.custom.get(name.casefold())
            if p is not None:
                value=self.text(keeper,p)
                if value:return value
        return ""
    def raw_section(self,keeper,prop,is_standard=False):
        try:
            raw,_=keeper.GetComplexPropertyValue(prop,None)
            if raw:return section_value(raw)
        except Exception as complex_error:
            # Library sections may have a structured representation, but a display
            # value or the native Standard flag can still resolve them.
            try:
                simple=self.simple(keeper,prop)
                if simple is not None and clean(simple):return section_value(simple)
            except Exception:pass
            if is_standard:return "Стандартные изделия"
            raise complex_error
        return section_value(self.simple(keeper,prop))
    def style_sections(self,doc):
        """Read active style only, never create/rebuild a specification to obtain a code."""
        key=str(doc.PathName or "")
        if key in self.style_cache:return self.style_cache[key]
        result={}
        try:
            desc=doc.SpecificationDescriptions.Active
            if desc is not None:
                sections=desc.SpecificationStyle.Sections
                for i in range(int(sections.Count)):
                    item=sections.Item(i);n=str(int(item.Number));name=clean(item.Name)
                    if name:
                        if n in result and result[n]!=name:result[n]=""
                        else:result[n]=name
        except Exception:pass
        self.style_cache[key]=result
        return result
    def resolve_code(self,raw,doc):
        return self.style_sections(doc).get(raw) or raw if raw.isdigit() else raw
    @staticmethod
    def is_standard(part):
        try:return bool(part.Standard)
        except Exception:return bool(getattr(part,"IsStandard",False))
    @staticmethod
    def local_identity(parent,part,parent_id,cache,default):
        # KOMPAS itself identifies copies of a local component. Never group
        # unrelated local parts by identical names alone.
        try:
            ref=int(part.Reference)
            if ref<=0:return default
            if ref in cache:return cache[ref]
            refs={ref}
            for obj in array(parent.GetSimilarInstances(part)):
                r=int(obj.Reference)
                if r>0:refs.add(r)
            token=f"local:{parent_id}:{min(refs)}"
            for r in refs:cache[r]=token
            return token
        except Exception:return default
    @staticmethod
    def source_key(part):
        source=str(part.FileName or "").strip()
        return (os.path.normcase(source) if not bool(part.IsLocal) else "",clean(part.Marking),clean(part.Name))
    def source_sections(self,parent,root_doc):
        # KOMPAS v25 may return an empty section for nested occurrences even
        # though it is present in their immediate parent document. Read that
        # parent once, never save/rebuild, and cache the direct-child metadata.
        path=str(parent.FileName or "").strip()
        if bool(parent.IsLocal) or not path or Path(path).suffix.casefold()!=".a3d":
            return {}, "Локальная подсборка: раздел взят из доступной вставки"
        key=os.path.normcase(os.path.abspath(path))
        if key in self.section_cache:return self.section_cache[key]
        result=defaultdict(set);src=None;owned=False
        why=""
        try:
            docs=self.a7.Documents
            # Find only the named source among already-open documents.
            for i in range(int(docs.Count)):
                q=docs.Item(i)
                if q is not None and os.path.normcase(os.path.abspath(str(q.PathName or "")))==key:
                    src=q;break
            if src is None:
                if not Path(path).is_file():raise FileNotFoundError("Файл подсборки недоступен")
                src=docs.Open(path,False,True)
                if src is None or os.path.normcase(os.path.abspath(str(src.PathName or "")))!=key:
                    raise RuntimeError("Не подтверждён открытый источник")
                owned=True
            prop=self.manager.GetProperty(src,20.)
            custom={}
            for q in array(self.manager.GetProperties(src)):
                if q is not None:custom[clean(q.Name).casefold()]=q
            def get_custom(keeper,names):
                for n in names:
                    q=custom.get(n.casefold())
                    if q is not None:
                        value=self.text(keeper,q)
                        if value:return value
                return ""
            source_top=self.cast(src,"IKompasDocument3D").TopPart
            for child in array(source_top.PartsEx(0)):
                child=self.cast(child,"IPart7")
                keeper=self.cast(child,"IPropertyKeeper")
                try:section=self.resolve_code(self.raw_section(keeper,prop,self.is_standard(child)),src)
                except Exception:continue
                if not section and self.is_standard(child):section="Стандартные изделия"
                std=unit=""
                if section in ("Стандартные изделия","Прочие изделия","Материалы"):
                    std=get_custom(keeper,("Стандарт","Нормативный документ","ГОСТ","ТУ","Обозначение стандарта","Документ поставки"))
                    unit=get_custom(keeper,("Единица измерения","Ед. измерения","Ед. изм.","Единица"))
                result[self.source_key(child)].add((section,std,unit))
            self.source_reads+=1
        except Exception as e:
            result={};why="Не удалось уточнить раздел по источнику: "+str(e)
        finally:
            if owned and src is not None:
                # Close only the read-only document actually opened here.
                active=self.a7.ActiveDocument
                was_active=active is not None and os.path.normcase(os.path.abspath(str(active.PathName or "")))==key
                try:src.Close(0)
                except Exception as e:
                    why="Не удалось закрыть временный источник: "+str(e)
                if was_active:root_doc.Active=True
        self.section_cache[key]=(result,why)
        return result,why

    def read(self,expected_path=None,progress=lambda n:None,cancel=lambda:False,include_unlisted=False,explode_purchased=False):
        start=perf_counter();a=Aggregator()
        d=self.a7.ActiveDocument
        if d is None or int(d.DocumentType)!=5:raise ValueError("Откройте сборку A3D в КОМПАС-3D.")
        path=str(d.PathName or "")
        if expected_path is not None and Path(path).resolve()!=Path(expected_path).resolve():
            raise RuntimeError("Активный документ отличается от выбранной тестовой сборки.")
        self.section_cache={};self.style_cache={};self.source_reads=0;self.setup(d);root=self.cast(d,"IKompasDocument3D").TopPart
        if root is None:raise RuntimeError("Не прочитан верхний компонент")
        # A bulk array at each level preserves occurrence overrides and includes pattern copies.
        # No deduplication by reference across different parent occurrences.
        a.captures=[]
        root_label=clean(root.Marking)+" "+clean(root.Name)
        root_label=root_label.strip() or Path(path).stem or "Верхняя сборка"
        root_section="Сборочные единицы"
        try:
            root_raw=self.resolve_code(self.raw_section(self.cast(root,"IPropertyKeeper"),self.props[20]),d)
            if root_raw:
                classified=classify(root_raw,False)[0]
                if classified!="Не определён":root_section=classified
        except Exception:pass
        a.root=Occurrence(root_section,clean(root.Marking),clean(root.Name) or root_label,kind="Главная сборка")
        stack=[(root,0,(),root_label,Decimal(1))]
        while stack:
            if cancel():raise InterruptedError("Анализ отменён")
            parent,depth,parent_id,parent_label,parent_factor=stack.pop()
            if depth>128:raise RuntimeError("Слишком большая глубина состава")
            parent=self.cast(parent,"IPart7")
            try:
                parts=array(parent.PartsEx(0))
                missing=array(parent.PartsEx(2))
                if missing:a.issues.append(f"Уровень {depth+1}: исключено/выгружено по API {len(missing)}; состав не раскрыт.")
            except Exception as e:raise RuntimeError(f"Не прочитан состав уровня {depth+1}: {e}") from e
            descendants=[];local_ids={}
            for occurrence_no,obj in enumerate(parts,1):
                if cancel():raise InterruptedError("Анализ отменён")
                a.scanned+=1
                if a.scanned>500000:raise RuntimeError("Превышен предел 500 000 вставок; выгрузка прервана без частичного результата.")
                part=self.cast(obj,"IPart7")
                if part.IsLayoutGeometry:
                    a.excluded+=1;continue
                is_detail=bool(part.Detail);is_standard=self.is_standard(part)
                reveal=not is_detail and bool(getattr(part,"RevealComposition",False))
                if not bool(part.CreateSpcObjects) and not include_unlisted and not reveal:
                    a.excluded+=1;continue
                kind="Подсборка (составными частями)" if reveal else "Стандартное изделие" if is_standard else "Деталь" if is_detail else "Сборочная единица"
                keeper=self.cast(part,"IPropertyKeeper")
                warnings=[];fallback_std=fallback_unit=""
                try:
                    raw=self.resolve_code(self.raw_section(keeper,self.props[20],is_standard),d)
                    fallback_std=fallback_unit=""
                    if not raw and depth>0:
                        known,problem=self.source_sections(parent,d)
                        match=known.get(self.source_key(part),set())
                        if len(match)==1:
                            raw,fallback_std,fallback_unit=next(iter(match))
                        elif len(match)>1:
                            raw="";warnings.append("Разные разделы у одинаковых вставок в источнике; принят тип компонента")
                        elif problem and not bool(parent.IsLocal):
                            raw="";warnings.append(problem+"; принят тип компонента")
                        elif known and not match:
                            raw="";warnings.append("Не найдено однозначное соответствие в файле подсборки; принят тип компонента")
                    section,w=classify(raw,is_detail,is_standard)
                    if section=="Не определён":
                        section=default_section(is_detail,is_standard)
                        warnings.append((w+"; " if w else "")+"Раздел принят по нативному типу компонента")
                    elif w:warnings.append(w)
                except Exception as e:
                    if is_standard:section="Стандартные изделия"
                    else:
                        section=default_section(is_detail,False)
                        warnings.append("Раздел определён по типу; исходное значение не прочитано: "+str(e))
                def get(id):
                    try:return self.text(keeper,self.props[id])
                    except Exception as e:
                        warnings.append(f"Свойство {id}: не прочитано");return ""
                designation=get(4) or clean(part.Marking)
                property_name=get(5);native_name=clean(part.Name)
                name=native_name or property_name
                if native_name and property_name and native_name!=property_name:
                    warnings.append("Имя вставки отличается от свойства Наименование; использовано имя вставки.")
                if not name:
                    warnings.append("Наименование не задано")
                if not designation and section in ("Детали","Сборочные единицы","Комплексы","Комплекты"):
                    warnings.append("Обозначение не задано")
                mat=get(9)
                variant=get(60)
                note=get(7)
                try:
                    doc_standard=self.custom_value(keeper,"Стандарт","Нормативный документ","ГОСТ","ТУ","Обозначение стандарта","Документ поставки")
                except Exception:
                    doc_standard="";warnings.append("Не прочитано дополнительное свойство стандарта")
                doc_standard=doc_standard or fallback_std
                if not doc_standard and section in ("Стандартные изделия","Прочие изделия","Материалы"):
                    doc_standard=standard_from_text(name,designation)
                    if not doc_standard and section=="Материалы":doc_standard=standard_from_text(mat)
                    if not doc_standard:warnings.append("Стандарт / ТУ не найден")
                suggested,fastener_warning=fastener_section(section,name,designation,doc_standard)
                if fastener_warning:
                    warnings.append("Проверьте раздел крепежа: явное свойство сохранено; предполагаемый раздел "+suggested)
                qty=Decimal(1);unit="шт."
                try:
                    unit_found=self.custom_value(keeper,"Единица измерения","Ед. измерения","Ед. изм.","Единица") or fallback_unit
                    val=self.simple(keeper,self.props[6])
                    if val is None:val=self.text(keeper,self.props[6])
                    qty,unit,qwarn=parse_quantity(val,unit_found,section)
                    if qwarn:warnings.append(qwarn)
                except Exception as e:
                    warnings.append("Количество не прочитано: "+str(e)+"; условно 1 вставка")
                if reveal:warnings.append("Подсборка представлена составными частями; сама не включена в сводный состав")
                if int(part.LoadState)!=0:warnings.append("Компонент имеет неполную загрузку; проверьте состав")
                if not bool(part.Valid):warnings.append("Компонент не подтверждён КОМПАСом")
                source=str(part.FileName or "").strip()
                # Local parts sharing the assembly file must not merge on file name alone.
                token=str(a.scanned)
                if bool(part.IsLocal):
                    source=""
                    if not designation:token=self.local_identity(parent,part,parent_id,local_ids,token)
                o=Occurrence(section,designation,name,doc_standard,mat,variant,unit,qty,note,source,token,"; ".join(warnings),kind)
                if not reveal:a.add(replace(o,quantity=qty*parent_factor) if parent_factor!=1 else o)
                a.captures.append(Capture(parent_id,parent_label,depth+1,o,parent_id+(occurrence_no,),not reveal))
                if not is_detail and (reveal or explode_purchased or section not in ("Стандартные изделия","Прочие изделия","Материалы")):
                    label=(designation+" "+name).strip() or "Подсборка"
                    child_id=parent_id+(occurrence_no,)
                    child_path=f"{parent_label} / {label} [{occurrence_no}]"
                    child_factor=parent_factor*(qty if unit=="шт." else Decimal(1))
                    descendants.append((part,depth+1,child_id,child_path,child_factor))
                if a.scanned%200==0:progress(a.scanned)
            stack.extend(reversed(descendants))
        active=self.a7.ActiveDocument
        if active is None or str(active.PathName or "")!=path:
            raise RuntimeError("Активная сборка изменилась; повторите анализ.")
        rows=a.finish();progress(a.scanned);a.source_reads=self.source_reads
        return rows,a,path,perf_counter()-start
