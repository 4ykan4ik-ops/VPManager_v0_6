# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
import queue,threading,traceback,sys
from dataclasses import replace
from bom_core import BOMModel
from vp_core import *
from stk_theme import STKTheme
from column_widths import ColumnWidths

TITLE="KOMPAS VP Manager 0.6"

class Tooltip:
    def __init__(self,widget,description):
        self.widget=widget;self.description=description;self.timer=None;self.win=None
        widget.bind("<Enter>",self.enter,add="+");widget.bind("<Leave>",self.hide,add="+")
        widget.bind("<ButtonPress>",self.hide,add="+");widget.bind("<Destroy>",self.hide,add="+")
    def enter(self,event=None):
        self.hide();self.timer=self.widget.after(450,self.show)
    def show(self):
        self.timer=None
        if not self.widget.winfo_exists():return
        self.win=tk.Toplevel(self.widget);self.win.wm_overrideredirect(True)
        self.win.wm_geometry(f"+{self.widget.winfo_rootx()+10}+{self.widget.winfo_rooty()+self.widget.winfo_height()+5}")
        tk.Label(self.win,text=self.description,justify="left",wraplength=360,bg="#fffbe5",fg="#25384b",relief="solid",bd=1,padx=9,pady=7).pack()
    def hide(self,event=None):
        if self.timer is not None:self.widget.after_cancel(self.timer);self.timer=None
        if self.win is not None:self.win.destroy();self.win=None


class App:
    def __init__(self,root,widths_path=None):
        self.root=root;root.title(TITLE);root.geometry("1500x805");root.minsize(950,560)
        self.theme=STKTheme(root);self.theme.header(self.journal)
        self.log=[];self.events=queue.Queue();self.busy=False;self.model=None;self.rows=[];self.statuses={};self.overrides={};self.edits={};self.treemembers={};self.rowids={};self.path="";self.section_edited=False;self.previewids={}
        self.widths=ColumnWidths(root,widths_path,self.log)
        work=self.theme.workspace()
        controls=ttk.Frame(work,padding=10,style="Panel.TFrame");controls.pack(fill="x",padx=10,pady=(10,5))
        self.scanbtn=ttk.Button(controls,text="Обновить состав",style="Primary.TButton",command=self.scan);self.scanbtn.pack(side="left",padx=6)
        self.explode=tk.BooleanVar(value=False)
        self.checkbox(controls,"Раскрывать стандартные и покупные сборки",self.explode,"При следующем обновлении показывает внутренний состав готовых изделий. Их внутренние компоненты не суммируются повторно в ВП.")
        self.standard=tk.BooleanVar(value=False)
        self.checkbox(controls,"Включить стандартные (расширенный режим)",self.standard,"Включает стандартные изделия в расширенный отчёт. В штатной ВП по ГОСТ Р 2.106 стандартные изделия исключаются; материалы и прочие изделия группируются по разделам.",self.recalculate)
        opts=ttk.Frame(work,padding=(10,0));opts.pack(fill="x",padx=10)
        self.show_decision=tk.BooleanVar(value=False);self.show_control=tk.BooleanVar(value=False)
        self.checkbox(opts,"Решение",self.show_decision,"Показывает служебный столбец «Решение»: почему позиция включена или исключена.",self.visible_columns)
        self.checkbox(opts,"Контроль",self.show_control,"Показывает служебные замечания чтения, классификации и заполнения данных.",self.visible_columns)
        widths_button=ttk.Button(opts,text="Ширина столбцов",command=self.column_width_dialog);widths_button.pack(side="right",padx=6)
        Tooltip(widths_button,"Настройка ширины столбцов текущей вкладки. Также можно перетаскивать границу заголовка или дважды щёлкнуть по ней для автоподбора.")
        self.status=tk.StringVar(value="Откройте сборку в КОМПАС-3D v25 и нажмите «Обновить состав».")
        ttk.Label(work,textvariable=self.status,style="Section.TLabel",padding=(14,8),wraplength=1450).pack(fill="x")
        self.tabs=ttk.Notebook(work);self.tabs.pack(fill="both",expand=True,padx=10,pady=5)
        a,b,c=[ttk.Frame(self.tabs,style="Panel.TFrame") for _ in range(3)]
        for f,n in zip((a,b,c),("Состав сборки","Покупные изделия","Ведомость покупных изделий")):self.tabs.add(f,text=n)
        s=ttk.Style(root)
        s.configure("VP.Treeview",background="#ffffff",fieldbackground="#ffffff",foreground="#182c40",rowheight=27,borderwidth=1)
        s.configure("VP.Treeview.Heading",background="#e0e7ef",foreground="#183b59")
        s.map("VP.Treeview",background=[("selected","#c9ddf5")],foreground=[("selected","#102a43")])
        bar=ttk.Frame(a,padding=6);bar.pack(fill="x")
        for n,cmd in [("Включить выбранные",lambda:self.choose(True)),("Исключить выбранные",lambda:self.choose(False)),("Сбросить выбор",self.reset_choice),("Изменить раздел",self.edit_section),("Развернуть",lambda:self.expand(True)),("Свернуть",lambda:self.expand(False))]:
            ttk.Button(bar,text=n,command=cmd).pack(side="left",padx=4)
        ttk.Label(a,text="Включение действует только в ведомости, свойства исходной модели не меняются.",style="Muted.TLabel",padding=7).pack(fill="x")
        th=("Уровень","Обозначение","Наименование","Раздел спецификации","Кол-во","Ед.","Решение","Контроль")
        self.structure=self.make_tree(a,th,(65,155,280,175,70,55,175,320),True)
        self.widths.register("structure",self.structure)
        self.structure.bind("<Double-1>",lambda e:self.widths.double("structure",e,self.structure_double))
        bar=ttk.Frame(b,padding=6);bar.pack(fill="x")
        ttk.Button(bar,text="Редактировать выбранное",command=self.edit).pack(side="left",padx=4)
        ttk.Button(bar,text="Изменить группу",command=self.edit_selected_group).pack(side="left",padx=4)
        ttk.Button(bar,text="Изменить раздел",command=self.edit_purchase_section).pack(side="left",padx=4)
        ttk.Button(bar,text="Исключить выбранные изделия",command=self.exclude_purchases).pack(side="left",padx=4)
        ttk.Button(bar,text="Сбросить правки таблицы",command=self.reset_edits).pack(side="left",padx=4)
        ttk.Label(b,text="Двойной щелчок для правки. Суммарное количество по всей сборке; код и поставщик не угадываются.",style="Muted.TLabel",padding=7).pack(fill="x")
        self.purchases=self.make_tree(b,("Группа",)+HEADERS+("Контроль",),(130,270,100,170,135,180,85,85,85,80,200,230))
        self.widths.register("purchases",self.purchases)
        self.purchases.bind("<Double-1>",lambda e:self.widths.double("purchases",e,lambda event:self.edit()))
        bar=ttk.Frame(c,padding=8);bar.pack(fill="x")
        self.designation=tk.StringVar();self.docname=tk.StringVar(value="Ведомость покупных изделий")
        ttk.Label(bar,text="Обозначение ВП:").pack(side="left",padx=5)
        ttk.Entry(bar,textvariable=self.designation,width=28).pack(side="left",padx=5)
        ttk.Label(bar,text="Наименование:").pack(side="left",padx=5)
        ttk.Entry(bar,textvariable=self.docname,width=45).pack(side="left",padx=5)
        bar=ttk.Frame(c,padding=(8,2));bar.pack(fill="x")
        self.exportbtn=ttk.Button(bar,text="Создать ВП в КОМПАС",style="Primary.TButton",command=self.export);self.exportbtn.pack(side="right",padx=5)
        self.savebtn=ttk.Button(bar,text="Создать и сохранить SPW",command=lambda:self.export(True));self.savebtn.pack(side="right",padx=5)
        ttk.Button(bar,text="Редактировать строку",command=self.edit_preview).pack(side="right",padx=5)
        ttk.Label(c,text="Штатная форма ГОСТ Р 2.106-2019 • номера строк на каждом листе. Двойной щелчок по строке или заголовку группы для правки.",style="Section.TLabel",padding=9).pack(fill="x")
        self.previewtree=self.make_tree(c,("№ строки",)+HEADERS+("Лист",),(75,280,100,180,140,180,85,80,85,80,220,55))
        self.widths.register("preview",self.previewtree)
        self.previewtree.bind("<Double-1>",lambda e:self.widths.double("preview",e,lambda event:self.edit_preview()))
        self.visible_columns()
        self.root.after(100,self.poll)
        self.set_busy(False)
    def column_width_dialog(self):
        index=self.tabs.index(self.tabs.select());key=("structure","purchases","preview")[index]
        self.widths.dialog(key,self.tabs.tab(self.tabs.select(),"text"))
    def checkbox(self,host,title,var,description,command=None):
        b=ttk.Checkbutton(host,text=title,variable=var,command=command);b.pack(side="left",padx=6);Tooltip(b,description)
        return b
    def visible_columns(self):
        cols=list(self.structure["columns"]);self.structure["displaycolumns"]=tuple(cols[:6]+([cols[6]] if self.show_decision.get() else [])+([cols[7]] if self.show_control.get() else []))
        cols=list(self.purchases["columns"]);self.purchases["displaycolumns"]=tuple(cols if self.show_control.get() else cols[:-1])
    def structure_double(self,event):
        if self.structure.identify_column(event.x)=="#4" and self.structure.identify_region(event.x,event.y)=="cell":self.edit_section()
    def edit_section(self):
        ids={i for row in self.structure.selection() for i in self.treemembers.get(row,())}
        self.edit_section_ids(ids)
    def edit_purchase_section(self):
        if self.model is None:return
        keys={self.rowids[i].identity for i in self.purchases.selection() if i in self.rowids}
        self.edit_section_ids({i for i,c in enumerate(self.model.captures) if purchase_key(c.occurrence) in keys})
    def edit_section_ids(self,ids):
        if self.busy or self.model is None or not ids:return
        from bom_core import SECTIONS
        w=tk.Toplevel(self.root);w.title("Раздел спецификации");w.transient(self.root);w.grab_set()
        box=ttk.Frame(w,padding=14);box.pack(fill="both",expand=True)
        old={self.model.captures[i].occurrence.section for i in ids}
        v=tk.StringVar(value=next(iter(old)) if len(old)==1 else "")
        ttk.Label(box,text=f"Выбрано вставок: {len(ids)}. Правка действует в отчёте, не в исходной модели.").pack(pady=6)
        editor=ttk.Combobox(box,textvariable=v,values=SECTIONS,state="readonly",width=42);editor.pack(pady=6)
        def commit():
            if v.get() not in SECTIONS:return
            oldkeys={purchase_key(self.model.captures[i].occurrence) for i in ids}
            count=self.model.change_section(ids,v.get())
            for i in ids:self.overrides.pop(i,None)
            for key in oldkeys:self.edits.pop(key,None)
            self.section_edited=bool(count) or self.section_edited
            self.log.append(f"Раздел изменён в отчёте: {count} вставок → {v.get()}")
            self.recalculate();w.destroy()
        ttk.Button(box,text="Применить",command=commit,style="Primary.TButton").pack(pady=8)
        w.bind("<Return>",lambda e:commit())

    def make_tree(self,host,headers,widths,tree=False):
        box=ttk.Frame(host);box.pack(fill="both",expand=True,padx=8,pady=8)
        cols=tuple("c"+str(i) for i in range(len(headers)))
        t=ttk.Treeview(box,columns=cols,show="tree headings" if tree else "headings",style="VP.Treeview",selectmode="extended")
        if tree:t.column("#0",width=110,minwidth=70,stretch=False);t.heading("#0",text="Дерево")
        for col,title,w in zip(cols,headers,widths):t.heading(col,text=title);t.column(col,width=w,minwidth=45,stretch=False,anchor="center" if title in ("№ строки","Лист",*HEADERS[5:9]) else "w")
        t.tag_configure("off",foreground="#8191a0");t.tag_configure("warning",foreground="#926216");t.tag_configure("header",background="#e7eef5",foreground="#173b5d",font=(self.theme.font_family,9,"underline"))
        vs=ttk.Scrollbar(box,orient="vertical",command=t.yview);hs=ttk.Scrollbar(box,orient="horizontal",command=t.xview)
        t.configure(yscrollcommand=vs.set,xscrollcommand=hs.set)
        t.grid(row=0,column=0,sticky="nsew");vs.grid(row=0,column=1,sticky="ns");hs.grid(row=1,column=0,sticky="ew")
        box.columnconfigure(0,weight=1);box.rowconfigure(0,weight=1)
        t.bind("<Control-c>",lambda e:self.copy(t))
        return t
    def copy(self,t):
        value="\n".join("\t".join(map(str,t.item(i,"values"))) for i in t.selection())
        if value:self.root.clipboard_clear();self.root.clipboard_append(value)
        return "break"
    def set_busy(self,v):
        self.busy=v;self.scanbtn.configure(state="disabled" if v else "normal")
        self.exportbtn.configure(state="normal" if not v and self.rows else "disabled")
        self.savebtn.configure(state="normal" if not v and self.rows else "disabled")
    def worker(self,fn):
        def run():
            import pythoncom
            pythoncom.CoInitialize()
            try:self.events.put(("done",fn()))
            except Exception as exc:self.events.put(("error",(str(exc),traceback.format_exc())))
            finally:pythoncom.CoUninitialize()
        self.set_busy(True);threading.Thread(target=run,daemon=True).start()
    def scan(self):
        if self.busy:return
        if (self.edits or self.overrides or self.section_edited) and not messagebox.askyesno(TITLE,"Обновление сбросит ручные правки и выбор. Продолжить?",parent=self.root):return
        explode=self.explode.get()
        self.status.set("Чтение состава сборки...")
        def f():
            from bom_kompas import Reader
            _,a,path,elapsed=Reader().read(explode_purchased=explode,progress=lambda n:self.events.put(("status",f"Чтение: {n} компонентов")))
            return ("scan",BOMModel(a.captures,a.root),path,elapsed,a.scanned,a.issues)
        self.worker(f)
    def poll(self):
        try:
            while True:
                k,v=self.events.get_nowait()
                if k=="status":self.status.set(v)
                elif k=="error":
                    summary,details=v
                    self.log.append(details);self.status.set("Операция не завершена. См. журнал.");self.set_busy(False);messagebox.showerror(TITLE,summary.splitlines()[0]+"\nПодробности в журнале операций.",parent=self.root)
                elif k=="done":
                    if v[0]=="scan":
                        _,self.model,self.path,elapsed,n,issues=v
                        self.edits={};self.overrides={};self.section_edited=False;self.log.extend(issues)
                        self.designation.set((self.model.root.designation+" ВП").strip() if self.model.root.designation else "")
                        self.docname.set((self.model.root.name+"\nВедомость покупных изделий").replace("\n"," "))
                        self.recalculate()
                        self.status.set(f"Прочитано: {n} компонентов за {elapsed:.2f} с. Изделий в ВП: {len(self.rows)}. Замечаний чтения: {len(issues)}.")
                    else:
                        _,path,n,sheets=v
                        self.status.set(f"Ведомость создана и проверена: {n} строк, {sheets} листов.")
                        self.log.append(f"Создано: {path}; строк: {n}; листов: {sheets}")
                    self.set_busy(False)
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def recalculate(self):
        if self.model is None:return
        base,self.statuses=selection(self.model.captures,self.model.root,self.overrides,self.standard.get())
        self.rows=order([p.edited(self.edits[p.identity]) if p.identity in self.edits else p for p in base]);self.render()
    def render(self):
        t=self.structure;t.delete(*t.get_children());self.treemembers={}
        for j,r in enumerate(self.model.tree_rows):
            ids=r.members;oid="n"+(".".join(map(str,r.node_id)) or "root");parent="" if not r.node_id else "n"+(".".join(map(str,r.parent_id)) or "root")
            o=r.data;state="; ".join(sorted({self.statuses.get(i,"") for i in ids}))
            t.insert(parent,"end",iid=oid,text="▸" if r.has_children else "·",values=(r.level,o.designation,o.name,o.section,fmt(o.quantity),o.unit,state,o.warning),open=(r.level<2),tags=("off",) if ids and "Включено" not in state else ())
            self.treemembers[oid]=ids
        self.render_purchases()
    def render_purchases(self):
        t=self.purchases;t.delete(*t.get_children());self.rowids={}
        for i,p in enumerate(self.rows):
            oid=str(i);self.rowids[oid]=p;t.insert("","end",iid=oid,values=(p.group,)+p.values()+(p.warning,),tags=("warning",) if p.warning else ())
        t=self.previewtree;t.delete(*t.get_children());n=0;self.previewids={}
        for page,n,k,v,cells in layout_rows(self.rows):
            oid=t.insert("","end",values=(n,)+cells+(page,),tags=("header",) if k=="header" else ())
            self.previewids[oid]=(k,v)
        self.set_busy(self.busy)
    def choose(self,value):
        if self.busy:return
        ids=[i for row in self.structure.selection() for i in self.treemembers.get(row,())]
        for i in ids:self.overrides[i]=value
        self.recalculate()
    def reset_choice(self):
        if not self.busy:self.overrides={};self.recalculate()
    def expand(self,v):
        stack=list(self.structure.get_children())
        while stack:
            i=stack.pop();self.structure.item(i,open=v);stack.extend(self.structure.get_children(i))
    def reset_edits(self):
        if not self.busy:self.edits={};self.recalculate()
    def exclude_purchases(self):
        if self.busy or self.model is None:return
        ids={self.rowids[i].identity for i in self.purchases.selection() if i in self.rowids}
        for i,c in enumerate(self.model.captures):
            if purchase_key(c.occurrence) in ids:self.overrides[i]=False
        self.recalculate()
    def edit(self):
        if self.busy:return
        items=self.purchases.selection()
        if len(items)!=1:return
        self.edit_purchase(self.rowids[items[0]])
    def edit_selected_group(self):
        if self.busy:return
        rows=[self.rowids[i] for i in self.purchases.selection() if i in self.rowids]
        if rows:self.group_dialog(rows)
    def edit_preview(self):
        if self.busy:return
        chosen=self.previewtree.selection()
        if len(chosen)!=1:return
        kind,value=self.previewids[chosen[0]]
        if kind!="header":self.edit_purchase(value);return
        self.group_dialog([p for p in self.rows if p.group==value])
    def group_dialog(self,rows):
        if not rows:return
        w=tk.Toplevel(self.root);w.title("Редактирование группы");w.transient(self.root);w.grab_set()
        box=ttk.Frame(w,padding=12);box.pack(fill="both",expand=True)
        groups={p.group for p in rows}
        v=tk.StringVar(value=next(iter(groups)) if len(groups)==1 else "");ttk.Entry(box,textvariable=v,width=55).pack(pady=6)
        def commit():
            group=clean(v.get())
            if not group:return
            for p in rows:self.edits.setdefault(p.identity,{})["group"]=group
            self.recalculate();w.destroy()
        ttk.Button(box,text="Применить к выбранным изделиям",command=commit,style="Primary.TButton").pack(pady=6)
        w.bind("<Return>",lambda e:commit())
    def edit_purchase(self,p):
        w=tk.Toplevel(self.root);w.title("Редактирование изделия");w.transient(self.root);w.grab_set()
        box=ttk.Frame(w,padding=14);box.pack(fill="both",expand=True);vs={}
        split=len(p.allocations)>1
        for j,(k,label) in enumerate(zip(EDIT_FIELDS,EDIT_HEADERS)):
            v=tk.StringVar(value=str(getattr(p,k)));vs[k]=v
            ttk.Label(box,text=label).grid(row=j,column=0,sticky="w",pady=4)
            entry=ttk.Entry(box,textvariable=v,width=69);entry.grid(row=j,column=1,sticky="ew",padx=8,pady=4)
            if split and k in ("where","qty"):entry.configure(state="readonly")
        if split:
            ttk.Label(box,text="Куда входит | Кол-во").grid(row=len(vs),column=0,sticky="nw",pady=4)
            detail=tk.Text(box,height=min(8,len(p.allocations)+1),width=60,wrap="none")
            detail.grid(row=len(vs),column=1,sticky="ew",padx=8,pady=4)
            detail.insert("1.0","\n".join(w+" | "+fmt(q) for w,q in p.allocations))
            ttk.Label(box,text="По одной сборке в строке. Пустое обозначение = непосредственно в изделие.").grid(row=len(vs)+1,column=0,columnspan=2,sticky="w")
        def commit():
            try:
                values={k:v.get() for k,v in vs.items()}
                if split:
                    entries=[]
                    for line in detail.get("1.0","end-1c").splitlines():
                        if not line.strip():continue
                        where,sep,qty=line.rpartition("|")
                        if not sep:raise ValueError("Формат строки: обозначение | количество")
                        entries.append((where.strip(),decimal(qty)))
                    values["allocations"]=entries
                q=p.edited(values)
                changes={k:getattr(q,k) for k in EDIT_FIELDS if getattr(p,k)!=getattr(q,k)}
                if q.allocations!=p.allocations:changes["allocations"]=q.allocations
                self.edits.setdefault(p.identity,{}).update(changes);self.rows=order([q if x.identity==q.identity else x for x in self.rows]);self.render_purchases();w.destroy()
            except ValueError as e:messagebox.showwarning(TITLE,str(e),parent=w)
        ttk.Button(box,text="Применить",style="Primary.TButton",command=commit).grid(row=len(vs)+2,column=1,sticky="e",pady=6)
        w.bind("<Return>",lambda e:commit());w.bind("<Escape>",lambda e:w.destroy())
    def export(self,save=False):
        if self.busy:return
        try:issues=validate(self.rows)
        except ValueError as e:messagebox.showwarning(TITLE,str(e),parent=self.root);return
        if issues or any(not p.supplier for p in self.rows):
            if not messagebox.askyesno(TITLE,"Есть незаполненные данные или замечания. Создать черновик ВП для проверки?",parent=self.root):return
        designation=self.designation.get().strip();name=self.docname.get().strip()
        initial=re.sub(r'[<>:"/\\|?*]',"_",designation or "Ведомость покупных изделий")+".spw"
        path=None
        if save:
            path=filedialog.asksaveasfilename(parent=self.root,title="Новый документ ВП",defaultextension=".spw",filetypes=[("Спецификация КОМПАС","*.spw")],initialfile=initial)
            if not path:return
            if Path(path).exists():messagebox.showwarning(TITLE,"Выберите новое имя: существующие файлы не перезаписываются.",parent=self.root);return
        rows=tuple(self.rows);self.status.set("Создание нового документа ВП...")
        def f():
            from vp_kompas import create
            return ("export",*create(path,rows,designation,name,lambda n:self.events.put(("status",f"Создание ВП: {n} строк"))))
        self.worker(f)
    def journal(self):
        w=tk.Toplevel(self.root);w.title("Журнал операций");w.geometry("850x450")
        bar=ttk.Frame(w,padding=6);bar.pack(fill="x")
        t=tk.Text(w,wrap="word");t.pack(fill="both",expand=True,padx=8,pady=8)
        def refresh():
            t.configure(state="normal");t.delete("1.0","end");t.insert("1.0","\n".join(self.log) or "Журнал пуст.");t.configure(state="disabled")
        def copy():
            try:value=t.get("sel.first","sel.last")
            except tk.TclError:value=t.get("1.0","end-1c")
            self.root.clipboard_clear();self.root.clipboard_append(value)
        def save():
            path=filedialog.asksaveasfilename(parent=w,defaultextension=".txt",filetypes=[("Текст UTF-8","*.txt")],initialfile="VP_Manager_log.txt")
            if path:
                try:Path(path).write_text(t.get("1.0","end-1c"),encoding="utf-8")
                except OSError as e:messagebox.showerror(TITLE,str(e),parent=w)
        for title,cmd in (("Копировать",copy),("Сохранить журнал",save),("Обновить",refresh)):
            ttk.Button(bar,text=title,command=cmd).pack(side="left",padx=4)
        t.bind("<Control-a>",lambda e:(t.tag_add("sel","1.0","end-1c"),"break")[1]);t.bind("<Control-c>",lambda e:(copy(),"break")[1])
        refresh()

def main():
    root=tk.Tk();app=App(root)
    if "--self-test" in sys.argv:
        root.update_idletasks();root.update();assert len(app.tabs.tabs())==3;print("UI_OK");root.destroy()
    else:root.mainloop()

if __name__=="__main__":main()
