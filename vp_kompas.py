"""Native editable KOMPAS specification document writer, installed style 31."""
from pathlib import Path
from collections import Counter
from vp_core import preview,layout_rows,validate,HEADERS,decimal,fmt
from bom_core import clean
from bom_kompas import Reader
STYLE=31
COLUMN_KEYS=((5,1),(11,1),(4,1),(12,1),(10,6),(10,2),(10,3),(10,4),(10,5),(7,1))
REBUILD_PARSED_KEYS=frozenset(((11,1),(12,1),(10,6)))
def columns(obj):
    return {(int(obj.Columns.Item(i).ColumnType),int(obj.Columns.Item(i).ColumnTypeNumber)):obj.Columns.Item(i) for i in range(int(obj.Columns.Count))}
def text(r,c):return r.cast(c.Text,"IText")
def escape_text(value):
    # Native IText.Str parses #, $, &, @, ^ and ~ as control codes.
    # Double every literal occurrence for each native parsing pass.
    return clean(value).replace("$","$$").replace("&","&&").replace("@","@@").replace("~","~~").replace("#","##").replace("^","^^")
def write_text(t,value,passes=1):
    escaped=clean(value)
    for _ in range(passes):escaped=escape_text(escaped)
    if any(ord(ch)>0xffff for ch in escaped):
        # IText.Str may discard supplementary Unicode; use a plain text item.
        t.Clear();line=t.Add();item=line.Add();item.Str=escaped;item.Update()
    else:t.Str=escaped

def quantity_text(value,width=16):
    # KOMPAS v25 style 31 renders editable user-column text left-aligned,
    # even after its API confirms center alignment. GOST Type AU 5 mm
    # has roughly 2.8 mm digits, 1.2 mm decimal separators, and 2.1 mm
    # nonbreaking spaces. Use a minimal visual inset only for numeric cells.
    # Plain leading spaces are stripped by the form renderer.
    if not value:return ""
    used=sum(1.2 if ch in ".," else 2.8 for ch in value)
    padding=max(0,min(3,round((width-3.2-used)/4.4)))
    return "\u00a0"*padding+value

def canonical_row(values):
    normalized=[]
    for i,v in enumerate(values):
        s=clean(v)
        if i in (5,6,7,8) and s:
            try:s=fmt(decimal(s))
            except ValueError:pass
        normalized.append(s)
    return tuple(normalized)

def differences(got,wanted):
    # Match all equal rows irrespective of native collection order, then explain
    # unmatched rows. Do not silently accept actual text/quantity loss.
    missing=Counter(wanted)-Counter(got);extra=Counter(got)-Counter(wanted)
    if not missing and not extra:return ""
    msg=[f"Не совпали графы ВП. Ожидалось строк: {len(wanted)}, прочитано: {len(got)}; отличающихся: {sum(missing.values())}."]
    remaining=Counter(extra)
    for row,count in list(missing.items())[:5]:
        # Prefer matching name/code/document fields, then greatest cell match.
        if not remaining:break
        actual_row=max(remaining,key=lambda x:(sum(a==b for a,b in zip(x[:3],row[:3])),sum(a==b for a,b in zip(x,row))))
        remaining[actual_row]-=1
        if not remaining[actual_row]:del remaining[actual_row]
        index=next((i+1 for i,v in enumerate(wanted) if v==row),0)
        cols=[]
        for j,(a,b) in enumerate(zip(row,actual_row)):
            if a==b:continue
            first=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
            ac=("U+%04X"%ord(a[first])) if first<len(a) else "конец"
            bc=("U+%04X"%ord(b[first])) if first<len(b) else "конец"
            cols.append(f"{HEADERS[j]} (длина {len(a)} → {len(b)}, знак {first+1}: {ac} → {bc})")
        msg.append(f"Строка данных {index}: "+", ".join(cols))
    return "\n".join(msg)

def actual(r,obj):
    c=columns(obj)
    return tuple(str(text(r,c[k]).Str or "") for k in COLUMN_KEYS)
def api5_spec(r):
    from win32com.client import gencache
    from connection import bind
    api5=gencache.EnsureModule('{0422828C-F174-495E-AC5D-D31014DBBE87}',0,1,0,bForDemand=False)
    d=bind(r.a5.SpcActiveDocument(),api5,"ksSpcDocument",r.cache,r.iid)
    return bind(d.GetSpecification(),api5,"ksSpecification",r.cache,r.iid)
def header(r,doc,desc,previous,name,sp):
    # A first unbound auxiliary row is stored before the first base row.
    # Every later heading is a native comment attached AFTER the preceding group.
    if previous is None:
        if not sp.ksSpcObjectCreate("",0,1,0,0,1):raise RuntimeError("Cannot create first group heading.")
        if not sp.ksSetSpcObjectColumnText(5,1,0,escape_text(name)):raise RuntimeError("Cannot write first group heading.")
        ref=sp.ksSpcObjectEnd()
        co=next((desc.CommentObjects.Item(i) for i in range(int(desc.CommentObjects.Count)) if int(desc.CommentObjects.Item(i).Reference)==ref),None)
    else:
        par=r.cast(r.cast(doc,"IKompasDocument1").GetInterface(10128),"ISpecificationObjectCreateParam")
        par.Section=1;par.Subsection=0
        co=desc.CommentObjects.AddWithParam(par,previous)
        if co is not None:
            write_text(text(r,columns(co)[(5,1)]),name)
            if not co.Update():raise RuntimeError("Cannot save group heading.")
    if co is None:raise RuntimeError("Cannot create group heading.")
    c=columns(co)[(5,1)]
    t=text(r,c)
    for i in range(int(t.Count)):
        line=t.TextLine(i);line.Align=1
        for j in range(int(line.Count)):
            item=line.TextItem(j);r.cast(item,"ITextFont").Underline=True;item.Update()
    if not co.Update():raise RuntimeError("Cannot update heading typography.")
    ref=int(co.Reference);n=sp.ksGetSpcColumnNumb(ref,5,1,0)
    if n<=0 or not sp.ksSetSpcObjectColumnTextAlign(ref,n,0,1):raise RuntimeError("Cannot center group heading.")
    return co
def check(r,doc,rows):
    d=r.cast(doc,"ISpecificationDocument");desc=d.SpecificationDescriptions.Active
    if int(desc.StyleID)!=STYLE:raise RuntimeError("КОМПАС не подтвердил стиль ВП.")
    tune=desc.SpecificationTuning
    if not tune.CalculatePosition or tune.InitialPosition!=1 or not tune.Sections.Item(0).PutPosition:raise RuntimeError("Native line numbering not enabled.")
    objects=desc.BaseObjects
    # Base cells are parsed once when rendering. Code, supplier and parent
    # designation are parsed earlier by rebuild, with one fewer stored escape layer.
    got=[]
    doc.Active=True;sp=api5_spec(r)
    for i in range(int(objects.Count)):
        obj=r.cast(objects.Item(i),"ISpecificationBaseObject")
        if not obj.Draw or not obj.IsFirstObject or obj.GroupObject:
            raise RuntimeError(f"КОМПАС объединил или скрыл строку данных {i+1}. Проверьте настройки группирования.")
        raw=actual(r,obj)
        got.append(canonical_row(raw))
        for v in raw[5:9]:
            if v and v!=quantity_text(clean(v)):
                raise RuntimeError("Не сохранилось оформление количества.")
        for k,v in zip(COLUMN_KEYS[5:9],got[-1][5:9]):
            if v:
                n=sp.ksGetSpcColumnNumb(int(obj.Reference),*k,0)
                if sp.ksGetSpcObjectColumnTextAlign(int(obj.Reference),n,0)!=1:
                    raise RuntimeError("Не подтверждено выравнивание количества.")
    wanted=[canonical_row(tuple(v if k in REBUILD_PARSED_KEYS else escape_text(v) for k,v in zip(COLUMN_KEYS,cells))) for _,_,kind,p,cells in layout_rows(rows) if kind!="header"]
    mismatch=differences(got,wanted)
    if mismatch:raise RuntimeError(mismatch)
    if got!=wanted:raise RuntimeError('Порядок строк в КОМПАСе отличается от предпросмотра.')
    wanted_headers=Counter(clean(v) for kind,v in preview(rows) if kind=="header")
    found=Counter()
    comments=desc.CommentObjects
    for i in range(int(comments.Count)):
        co=comments.Item(i);t=text(r,columns(co)[(5,1)])
        if not t.Count:continue
        item=t.TextLine(0).TextItem(0)
        if int(t.TextLine(0).Align)!=1 or not r.cast(item,"ITextFont").Underline:raise RuntimeError("Не подтверждено подчёркивание заголовка.")
        found[clean(t.Str)]+=1
    if found!=wanted_headers:raise RuntimeError("Не подтверждены заголовки разделов.")
    actual_sheets=int(d.LayoutSheets.Count)
    expected_sheets=max(page for page,_,_,_,_ in layout_rows(rows))
    if actual_sheets!=expected_sheets:raise RuntimeError(f"Native page count {actual_sheets} differs from preview {expected_sheets}.")
    return actual_sheets
def create(path,rows,designation,name,progress=lambda n:None):
    validate(rows)
    path=Path(path).resolve() if path else None
    if path is not None and (path.suffix.lower()!=".spw" or path.exists() or not path.parent.is_dir()):raise ValueError("Нужен новый файл .spw в существующей папке. Перезапись запрещена.")
    r=Reader();doc=r.a7.Documents.Add(3,True)
    if doc is None or int(doc.DocumentType)!=3:raise RuntimeError("КОМПАС не создал спецификацию.")
    doc.Active=True
    if not doc.Active:raise RuntimeError("Не удалось активировать новый документ ВП.")
    d=r.cast(doc,"ISpecificationDocument");desc=d.SpecificationDescriptions.Active
    try:
        # The original native template remains installed and untouched. Only this new document changes.
        current=Path(str(desc.LayoutName))
        default=Path(r"C:\Program Files\ASCON\KOMPAS-3D v25\Sys\GRAPHIC_2023.LYT")
        if default.is_file():desc.LayoutName=str(default)
        elif current.name.casefold()!="graphic_2023.lyt":raise RuntimeError("Не найдена штатная библиотека оформления GRAPHIC_2023.LYT.")
        desc.StyleID=STYLE;desc.Update()
        style=desc.SpecificationStyle
        keys={(int(style.Columns.Item(i).ColumnType),int(style.Columns.Item(i).Number)) for i in range(int(style.Columns.Count))}
        if int(desc.StyleID)!=STYLE or not set(COLUMN_KEYS).issubset(keys) or int(style.Columns.Count)!=11:
            raise RuntimeError("Не найден штатный стиль ведомости покупных изделий ГОСТ Р 2.106-2019.")
        # The app sorts by functional group and natural name. Turn native automatic sorting off for this document.
        tuning=desc.SpecificationTuning
        section=tuning.Sections.Item(0)
        section.SortObjects=False;section.PutPosition=True;section.IndependentPosition=False
        tuning.CalculatePosition=True;tuning.InitialPosition=1;tuning.PositionUp=False
        for k in COLUMN_KEYS:
            idx=tuning.GetColumnIndex(*k)
            if idx>=0:tuning.SetColumnWordWrap(idx,False)
        tuning.Update()
        if desc.SpecificationTuning.Sections.Item(0).SortObjects:
            raise RuntimeError("Нельзя подтвердить ручной порядок групп ВП.")
        previous=None;n=0;sp=api5_spec(r)
        for page,line,kind,value,cells in layout_rows(rows):
            if kind=="header":header(r,doc,desc,previous,value,sp);n+=1;continue
            obj=desc.BaseObjects.Add(1,0)
            if obj is None:raise RuntimeError("Не создан объект спецификации.")
            obj=r.cast(obj,"ISpecificationBaseObject")
            obj.GroupObject=False;obj.Draw=True
            c=columns(obj)
            if not set(COLUMN_KEYS).issubset(c):raise RuntimeError("Не совпали графы штатного бланка.")
            for k,v in zip(COLUMN_KEYS,cells):
                if v:
                    if k in COLUMN_KEYS[5:9]:text(r,c[k]).Str=quantity_text(v)
                    else:write_text(text(r,c[k]),v,2)
            if not obj.Update():raise RuntimeError("Не записана строка ВП.")
            for k,v in zip(COLUMN_KEYS[5:9],cells[5:9]):
                if v:
                    ref=int(obj.Reference);idx=sp.ksGetSpcColumnNumb(ref,*k,0)
                    if idx<=0 or not sp.ksSetSpcObjectColumnTextAlign(ref,idx,0,1):
                        raise RuntimeError("Не удалось задать выравнивание количества.")
            previous=obj
            n+=1
            if n%25==0:progress(n)
        d.RebuildDocument()
        sheet=d.LayoutSheets.Item(0);stamp=sheet.Stamp
        for cid,value in ((1,name),(2,designation)):
            if value and stamp.IsCellPresent(cid):write_text(r.cast(stamp.Text(cid),"IText"),value)
        if not stamp.Update():raise RuntimeError("Не записана основная надпись.")
        # Reapply numbering after all rows and headings were created.
        tune=desc.SpecificationTuning
        tune.CalculatePosition=True;tune.InitialPosition=1;tune.PositionUp=False
        sec=tune.Sections.Item(0);sec.SortObjects=False;sec.PutPosition=True;sec.IndependentPosition=False;tune.Update()
        d.RebuildDocument();doc.Active=True
        try:r.a5.ksRefreshActiveWindow()
        except Exception:pass
        sheets=check(r,doc,rows)
        if path is None:
            progress(n)
            return "Новый открытый документ (без сохранения)",n,sheets
        if path.exists():raise FileExistsError(str(path))
        doc.SaveAs(str(path))
        if not path.is_file():raise RuntimeError("Файл ВП не сохранён.")
        doc.Close(0)
        doc=r.a7.Documents.Open(str(path),True,False)
        if doc is None:raise RuntimeError("Не удалось открыть созданную ведомость для проверки.")
        sheets=check(r,doc,rows)
        progress(n)
        return str(path),n,sheets
    except Exception as exc:
        # Let the user inspect the newly created draft even if verification failed.
        # Never save an unverified result automatically.
        try:
            if doc is not None:doc.Active=True
        except Exception:pass
        raise RuntimeError(str(exc)+"\nНовый документ ВП оставлен открытым для проверки. Не считайте его подтверждённым.") from exc
