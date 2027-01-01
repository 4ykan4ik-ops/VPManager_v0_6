# -*- coding: utf-8 -*-
"""Local table preferences only; no document data is stored."""
from pathlib import Path
import json,os,tempfile
import tkinter as tk
from tkinter import ttk,messagebox,font

MIN_WIDTH=45
MAX_WIDTH=2000
def clamp(n,minimum=MIN_WIDTH):
    return max(minimum,min(MAX_WIDTH,int(n)))

class ColumnWidths:
    def __init__(self,root,path=None,log=None):
        self.root=root;self.log=log if log is not None else []
        self.path=Path(path) if path is not None else Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"KOMPAS_VP_Manager"/"column_widths.json"
        self.tables={};self.defaults={};self.drag=None
        try:
            raw=json.loads(self.path.read_text(encoding="utf-8"))
            self.saved={k:v for k,v in raw.items() if isinstance(v,dict)} if isinstance(raw,dict) else {}
        except (OSError,ValueError):self.saved={}
    def ids(self,t):
        return (("#0",) if "tree" in tuple(map(str,t["show"])) else ())+tuple(t["columns"])
    def register(self,key,t):
        self.tables[key]=t
        self.defaults[key]={c:int(t.column(c,"width")) for c in self.ids(t)}
        for c,n in self.saved.get(key,{}).items():
            if c in self.defaults[key]:
                try:t.column(c,width=clamp(n,int(t.column(c,"minwidth"))),stretch=False)
                except (ValueError,TypeError,OverflowError,tk.TclError):pass
        t.bind("<ButtonPress-1>",lambda e:self.press(key,e))
        t.bind("<B1-Motion>",lambda e:self.motion(key,e))
        t.bind("<ButtonRelease-1>",lambda e:self.release(key,e))
        t.bind("<Motion>",lambda e:self.hover(t,e),add="+")
        t.bind("<Leave>",lambda e:t.configure(cursor=""),add="+")
    def save(self,key):
        t=self.tables[key]
        self.saved[key]={c:int(t.column(c,"width")) for c in self.ids(t)}
        tmp=None
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",prefix="widths_",suffix=".tmp",dir=self.path.parent,delete=False) as f:
                tmp=Path(f.name);json.dump(self.saved,f,ensure_ascii=False,indent=2)
            os.replace(tmp,self.path);return True
        except OSError as e:
            self.log.append("Column width settings could not be saved: "+str(e));return False
        finally:
            if tmp is not None and tmp.exists():
                try:tmp.unlink()
                except OSError:pass
    def separator(self,t,e):
        if t.identify_region(e.x,e.y)!="separator":return None
        c=t.identify_column(e.x)
        if not c:return None
        try:return "#0" if c=="#0" else t.column(c,"id")
        except tk.TclError:return None
    def hover(self,t,e):
        t.configure(cursor="sb_h_double_arrow" if self.separator(t,e) else "")
    def press(self,key,e):
        t=self.tables[key];c=self.separator(t,e)
        if c:
            self.drag=(key,c,e.x_root,int(t.column(c,"width")))
            return "break"
    def motion(self,key,e):
        if self.drag is None or self.drag[0]!=key:return
        _,c,start,width=self.drag;t=self.tables[key]
        t.column(c,width=clamp(width+e.x_root-start,int(t.column(c,"minwidth"))),stretch=False)
        return "break"
    def release(self,key,e):
        if self.drag is None or self.drag[0]!=key:return
        self.motion(key,e);self.drag=None;self.save(key)
        return "break"
    def visible(self,t):
        d=tuple(map(str,t["displaycolumns"]))
        return (("#0",) if "tree" in tuple(map(str,t["show"])) else ())+tuple(t["columns"] if d==("#all",) else d)
    def sample(self,t,limit=500):
        stack=list(reversed(t.get_children()));rows=[]
        while stack and len(rows)<limit:
            i=stack.pop();rows.append(i);stack.extend(reversed(t.get_children(i)))
        return rows
    def fitted(self,t,c,rows):
        f=font.Font(root=self.root,font=ttk.Style(self.root).lookup("VP.Treeview","font") or "TkDefaultFont")
        hf=font.Font(root=self.root,font=ttk.Style(self.root).lookup("VP.Treeview.Heading","font") or "TkHeadingFont")
        w=hf.measure(str(t.heading(c,"text")))+32
        for i in rows:
            s=t.item(i,"text") if c=="#0" else t.set(i,c)
            w=max(w,max((f.measure(line) for line in str(s).splitlines()),default=0)+24+(80 if c=="#0" else 0))
        return clamp(min(w,1000),int(t.column(c,"minwidth")))
    def double(self,key,e,edit):
        t=self.tables[key];c=self.separator(t,e)
        if c:
            self.drag=None;t.column(c,width=self.fitted(t,c,self.sample(t)),stretch=False);self.save(key);return "break"
        if t.identify_region(e.x,e.y) in ("cell","tree"):return edit(e)
    def dialog(self,key,title):
        t=self.tables[key];w=tk.Toplevel(self.root);w.title("Ширина столбцов — "+title);w.transient(self.root);w.grab_set()
        box=ttk.Frame(w,padding=12);box.pack(fill="both",expand=True)
        ttk.Label(box,text="Задайте ширину в пикселях. Настройки сохраняются отдельно для этой вкладки.").grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,8))
        vs={}
        for r,c in enumerate(self.ids(t),1):
            label=t.heading(c,"text") or c
            if c not in self.visible(t):label+=" (скрыт)"
            v=tk.StringVar(value=str(t.column(c,"width")));vs[c]=v
            ttk.Label(box,text=label).grid(row=r,column=0,sticky="w",pady=2)
            ttk.Spinbox(box,textvariable=v,from_=int(t.column(c,"minwidth")),to=MAX_WIDTH,increment=10,width=9).grid(row=r,column=1,sticky="e",padx=8,pady=2)
        def reset():
            for c,v in vs.items():v.set(str(self.defaults[key][c]))
        def autofit():
            rows=self.sample(t)
            for c,v in vs.items():v.set(str(self.fitted(t,c,rows)))
        def commit():
            try:widths={c:clamp(v.get().strip(),int(t.column(c,"minwidth"))) for c,v in vs.items()}
            except (ValueError,TypeError):messagebox.showwarning("Ширина столбцов","Введите целые числа.",parent=w);return
            for c,n in widths.items():t.column(c,width=n,stretch=False)
            if not self.save(key):messagebox.showwarning("Ширина столбцов","Ширина изменена, но не удалось сохранить настройки. См. журнал.",parent=w)
            w.destroy()
        bar=ttk.Frame(box);bar.grid(row=len(vs)+1,column=0,columnspan=2,pady=(12,0),sticky="ew")
        ttk.Button(bar,text="Автоподбор",command=autofit).pack(side="left",padx=3)
        ttk.Button(bar,text="По умолчанию",command=reset).pack(side="left",padx=3)
        ttk.Button(bar,text="Применить",style="Primary.TButton",command=commit).pack(side="right",padx=3)
        ttk.Button(bar,text="Отмена",command=w.destroy).pack(side="right",padx=3)
        w.bind("<Return>",lambda e:commit());w.bind("<Escape>",lambda e:w.destroy())
