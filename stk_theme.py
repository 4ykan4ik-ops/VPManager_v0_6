# -*- coding: utf-8 -*-
"""Corporate STK theme ported from Assembly Color Manager v2.5.
No CAD calls, no changes to the engineering backend.
"""
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, font as tkfont
THEMES={'Тёмная': dict(bg='#091A30',head='#002147',panel='#102842',entry='#0C223B',row2='#112B46',border='#34536D',text='#EEF2F4',muted='#B0C3D0',ink='#002147',error='#FF9D9D',ok='#43CA2B',warning='#F4C47C',accent='#43CA2B',accent_active='#65E14F',accent_pressed='#33B522',secondary='#A9C5D6',tertiary='#B0C3D0',select='#234C70',button='#245578',hover='#32688D',pressed='#19405F',disabled='#23384C',disabled_text='#A0B1BF',heading='#183B59',scroll='#607F96',scroll_hover='#7595AD',scroll_pressed='#526E84',scroll_track='#172D43',focus='#43CA2B',select_text='#FFFFFF')}
BRAND_COLORS=['#002147','#43CA2B','#7496AA','#00B2F5','#EEF2F4','#000AFF','#00F5A5']

ASSETS=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))

class STKTheme:
    def __init__(self,root):
        self.root=root
        families={name.casefold():name for name in tkfont.families(root)}
        self.font_family=next((families[n] for n in ('montserrat','arial','segoe ui','noto sans','dejavu sans') if n in families),tkfont.nametofont('TkDefaultFont').actual('family'))
        self.font_available='montserrat' in families
        self.font_medium=families.get('montserrat medium',self.font_family)
        self.font_semibold=self.font_medium
        self.font_extra=families.get('montserrat extrabold',families.get('montserrat extra bold',self.font_family))
        self.fonts={
            'body':(self.font_family,9),
            'small':(self.font_family,8),
            'medium':(self.font_medium,9),
            'section':(self.font_semibold,10,'normal' if self.font_semibold!=self.font_family else 'bold'),
            'panel':(self.font_semibold,13,'normal' if self.font_semibold!=self.font_family else 'bold'),
            'title':(self.font_extra,17,'normal' if self.font_extra!=self.font_family else 'bold'),
            'command':(self.font_semibold,10,'normal' if self.font_semibold!=self.font_family else 'bold'),
            'heading':(self.font_semibold,9,'normal' if self.font_semibold!=self.font_family else 'bold'),
        }
        for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont','TkCaptionFont','TkSmallCaptionFont','TkIconFont','TkTooltipFont'):
            try: tkfont.nametofont(name).configure(family=self.font_family,size=9)
            except tk.TclError: pass
        self.ui=self.setup_theme()
        C=self.ui
        root.configure(bg=C['bg'])
        style=ttk.Style(root)
        # Hole Table has notebooks and native Tk dialogs, unlike the Color Manager.
        style.configure('TFrame',background=C['panel'])
        style.configure('Workspace.TFrame',background=C['bg'])
        style.configure('TNotebook',background=C['bg'],bordercolor=C['border'],borderwidth=1,tabmargins=(0,0,0,0))
        style.configure('TNotebook.Tab',background=C['heading'],foreground=C['muted'],padding=(14,8),font=self.fonts['section'])
        style.map('TNotebook.Tab',background=[('selected',C['panel']),('active',C['hover'])],foreground=[('selected',C['text']),('active',C['text'])])
        style.configure('TRadiobutton',background=C['panel'],foreground=C['text'],indicatorbackground=C['entry'],indicatorforeground=C['accent'])
        style.map('TRadiobutton',background=[('active',C['panel'])],foreground=[('disabled',C['muted'])])
        style.configure('Treeview',rowheight=28)
        style.configure('Treeview.Heading',padding=(5,6))
        style.configure('Primary.TButton',padding=(10,5))
        for cls in ('Text','Entry','Listbox'):
            for k,v in {'background':C['entry'],'foreground':C['text'],'insertBackground':C['text'],'selectBackground':C['select'],'selectForeground':C['select_text'],'highlightBackground':C['border'],'highlightColor':C['focus']}.items():
                root.option_add(f'*{cls}.{k}',v)
        for cls in ('Toplevel','Dialog'):
            root.option_add(f'*{cls}.background',C['panel'])
        for k,v in {'background':C['panel'],'foreground':C['text'],'activeBackground':C['select'],'activeForeground':C['select_text'],'disabledForeground':C['muted']}.items():
            root.option_add(f'*Menu.{k}',v)
        root.option_add('*Dialog.Label.foreground',C['text'])
        root.option_add('*Dialog.Label.background',C['panel'])
        self.brand_logo=tk.PhotoImage(master=root,file=str(ASSETS/'stk_logo.png'))
        self.app_icon=tk.PhotoImage(master=root,file=str(ASSETS/'stk_icon.png'))
        root.iconphoto(True,self.app_icon)
        self.brand_line=tk.PhotoImage(master=root,file=str(ASSETS/'ui_assets'/'brand_line.png'))
    def header(self, journal):
        C=self.ui
        header=ttk.Frame(self.root,padding=(20,7),style='Header.TFrame');header.pack(fill='x')
        brand=ttk.Frame(header,style='Header.TFrame');brand.pack(side='left')
        ttk.Label(brand,image=self.brand_logo,style='Title.TLabel').pack(side='left',padx=(0,18))
        labels=ttk.Frame(brand,style='Header.TFrame');labels.pack(side='left')
        ttk.Label(labels,text='KOMPAS VP Manager',style='Title.TLabel').pack(anchor='w')
        ttk.Label(labels,text='СТК / Инженерные инструменты  ·  КОМПАС-3D v25 / API 7',style='Subtitle.TLabel').pack(anchor='w')
        ttk.Button(header,text='Журнал',image=self.icons['log'],compound='left',style='HeaderNormal.TButton',command=journal).pack(side='right',padx=(16,0))
        ttk.Label(header,text='СТК ENTERPRISE   /   0.1',style='Subtitle.TLabel').pack(side='right')
        line=tk.Canvas(self.root,height=3,bg=C['bg'],highlightthickness=0,bd=0);line.pack(fill='x');line.create_image(0,0,image=self.brand_line,anchor='nw')
    def workspace(self):
        C=self.ui
        work=ttk.Frame(self.root,style='Workspace.TFrame');work.pack(fill='both',expand=True);self.work=work
        return work
    def style_row(self,tree,iid,index):
        tree.item(iid,tags=('stk_even' if index%2==0 else 'stk_odd',))
    def style_tree(self,tree):
        tree.tag_configure('stk_even',background=self.ui['entry'])
        tree.tag_configure('stk_odd',background=self.ui['row2'])
    def icon(self,name,fg):
        # Small native raster line icons; no external files or font glyph dependency.
        im=tk.PhotoImage(master=self.root,width=20,height=20)
        paths={
          'play':[[(5,3),(16,10),(5,17),(5,3)]],
          'layers':[[(2,7),(10,2),(18,7),(10,12),(2,7)],[(2,11),(10,16),(18,11)],[(2,14),(10,19),(18,14)]],
          'restore':[[(4,6),(8,3),(13,3),(17,7),(17,12),(13,17),(7,17),(3,13)],[(4,2),(4,7),(9,7)]],
          'navigator':[[(10,2),(18,6),(18,14),(10,18),(2,14),(2,6),(10,2)],[(2,6),(10,10),(18,6)],[(10,10),(10,18)]],
          'components':[[(3,3),(17,3),(17,17),(3,17),(3,3)],[(3,8),(17,8)],[(3,13),(17,13)],[(9,3),(9,17)]],
          'settings':[[(3,5),(17,5)],[(3,10),(17,10)],[(3,15),(17,15)],[(7,3),(7,7)],[(13,8),(13,12)],[(8,13),(8,17)]],
          'properties':[[(4,2),(16,2),(16,18),(4,18),(4,2)],[(7,6),(13,6)],[(7,10),(13,10)],[(7,14),(13,14)]],
          'color':[[(10,2),(17,5),(18,12),(14,18),(6,18),(2,12),(3,5),(10,2)],[(6,7),(7,7)],[(12,6),(13,6)],[(14,11),(15,11)],[(7,13),(8,13)]],
          'files':[[(3,5),(8,5),(10,7),(18,7),(18,17),(3,17),(3,5)],[(3,5),(3,3),(9,3),(11,5),(16,5)]],
          'log':[[(4,2),(13,2),(17,6),(17,18),(4,18),(4,2)],[(13,2),(13,6),(17,6)],[(7,9),(14,9)],[(7,12),(14,12)],[(7,15),(12,15)]]}
        for path in paths[name]:
            for (x,y),(xx,yy) in zip(path,path[1:]):
                n=max(abs(xx-x),abs(yy-y),1)
                for k in range(n+1): im.put(fg,(round(x+(xx-x)*k/n),round(y+(yy-y)*k/n)))
        return im

    def setup_theme(self):
        C=THEMES['Тёмная']
        s=ttk.Style(self.root); s.theme_use('clam')
        s.configure('.',font=self.fonts['body'],background=C['panel'],foreground=C['text'],bordercolor=C['border'],lightcolor=C['border'],darkcolor=C['border'],focuscolor=C['focus'],troughcolor=C['entry'],fieldbackground=C['entry'],selectbackground=C['select'],selectforeground=C['select_text'])
        s.configure('TFrame',background=C['bg']); s.configure('Panel.TFrame',background=C['panel']); s.configure('Header.TFrame',background=C['head']); s.configure('TLabel',background=C['panel'],foreground=C['text']); s.configure('Muted.TLabel',foreground=C['muted']); s.configure('Status.TLabel',foreground=C['muted'],font=self.fonts['body'])
        s.configure('Title.TLabel',background=C['head'],foreground=C['text'],font=self.fonts['title']); s.configure('Subtitle.TLabel',background=C['head'],foreground=C['muted'],font=self.fonts['body'])
        s.configure('TButton',font=self.fonts['medium'],background=C['button'],foreground=C['text'],padding=(10,4),borderwidth=1,relief='flat'); s.map('TButton',background=[('disabled',C['disabled']),('pressed',C['pressed']),('active',C['hover'])],foreground=[('disabled',C['disabled_text'])],bordercolor=[('focus',C['focus'])])
        s.configure('Action.TButton',font=self.fonts['command'],padding=(14,5))
        s.configure('Muted.TLabel',font=self.fonts['small'])
        for name in ('Accent.TButton','Primary.TButton','HeaderPrimary.TButton','CommandPrimary.TButton'):
            s.configure(name,background=C['accent'],foreground=C['ink'],font=self.fonts['command'],padding=(14,5),borderwidth=1); s.map(name,background=[('disabled',C['disabled']),('pressed',C['accent_pressed']),('active',C['accent_active'])],foreground=[('disabled',C['disabled_text']),('!disabled',C['ink'])],bordercolor=[('focus',C['focus'])])
        
        self.icons={name:self.icon(name,C['ink'] if name=='play' else C['tertiary'] if name in ('layers','navigator','components','settings','log') else C['text']) for name in ('play','layers','restore','navigator','components','settings','log','properties','color','files')}
        # Native clam controls, except cached nine-slice button backgrounds.
        s.configure('Card.TFrame',background=C['panel'],borderwidth=1,relief='solid')
        for name,base,fg,hot in [('Transfer.TButton','#133A50',C['text'],'#1B5369'),('Restore.TButton','#1B3047',C['text'],'#294B62')]:
            s.configure(name,background=base,foreground=fg,font=self.fonts['command'],padding=(12,5),relief='flat',borderwidth=1)
            s.map(name,background=[('disabled',C['disabled']),('pressed',C['pressed']),('active',hot)],foreground=[('disabled',C['disabled_text']),('!disabled',fg)])
        s.configure('HeaderNormal.TButton',font=self.fonts['medium'],padding=(10,4))
        self.install_rounded_buttons(s)
        s.configure('TCheckbutton',background=C['panel'],foreground=C['text'],padding=(1,2),indicatorbackground=C['entry'],indicatorforeground=C['ink'])
        s.map('TCheckbutton',background=[('active',C['panel'])],foreground=[('disabled',C['muted'])])
        self.install_checkbuttons(s)
        s.configure('HeaderStatus.TLabel',background=C['head'],foreground=C['muted'])
        s.configure('TEntry',padding=4,insertcolor=C['text'],fieldbackground=C['entry']); s.map('TEntry',fieldbackground=[('disabled',C['disabled'])],foreground=[('disabled',C['disabled_text'])],bordercolor=[('focus',C['focus'])])
        s.configure('TCombobox',padding=4,arrowsize=13,arrowcolor=C['muted'],background=C['button']); s.map('TCombobox',fieldbackground=[('readonly',C['entry'])],foreground=[('readonly',C['text'])],selectbackground=[('readonly',C['entry'])],selectforeground=[('readonly',C['text'])],bordercolor=[('focus',C['focus'])],background=[('active',C['hover'])])
        self.root.option_add('*TCombobox*Listbox.font',self.fonts['body']); self.root.option_add('*TCombobox*Listbox.background',C['entry']); self.root.option_add('*TCombobox*Listbox.foreground',C['text']); self.root.option_add('*TCombobox*Listbox.selectBackground',C['select']); self.root.option_add('*TCombobox*Listbox.selectForeground',C['select_text'])
        s.configure('Treeview',background=C['entry'],fieldbackground=C['entry'],foreground=C['text'],rowheight=32,borderwidth=0); s.map('Treeview',background=[('selected',C['select'])],foreground=[('selected',C['select_text'])]); s.configure('Treeview.Heading',background=C['heading'],foreground=C['text'],font=self.fonts['heading'],padding=(5,9),relief='flat'); s.map('Treeview.Heading',background=[('active',C['hover'])])
        for orient in ('Vertical','Horizontal'):
            s.configure(orient+'.TScrollbar',background=C['scroll'],troughcolor=C['scroll_track'],arrowcolor=C['muted'],lightcolor=C['scroll'],darkcolor=C['scroll'],bordercolor=C['scroll_track'],borderwidth=0,arrowsize=14,gripcount=0); s.map(orient+'.TScrollbar',background=[('pressed',C['scroll_pressed']),('active',C['scroll_hover'])],lightcolor=[('pressed',C['scroll_pressed']),('active',C['scroll_hover'])],darkcolor=[('pressed',C['scroll_pressed']),('active',C['scroll_hover'])])
        s.configure('Treeview',font=self.fonts['body'])
        s.configure('TSeparator',background=C['border'],bordercolor=C['border'],lightcolor=C['border'],darkcolor=C['border']); s.configure('Dock.TLabel',foreground=C['muted'],font=self.fonts['heading']); s.configure('DockHead.TFrame',background=C['panel']); s.configure('DockTitle.TLabel',foreground=C['text'],font=self.fonts['panel']); s.configure('Section.TLabel',foreground=C['secondary'],font=self.fonts['section']); return C

    def install_checkbuttons(self,style):
        # Cached anti-aliased check marks; native ttk keyboard and mouse binding.
        states=('off','on','off_hover','on_hover','off_focus','on_focus','off_disabled','on_disabled','alternate')
        self.check_images={state:tk.PhotoImage(master=self.root,file=str(ASSETS/'ui_assets'/f'check_{state}.png')) for state in states}
        im=self.check_images
        style.element_create('STK.Check.indicator','image',im['off'],
            ('disabled','selected',im['on_disabled']),('disabled',im['off_disabled']),
            ('alternate',im['alternate']),('selected','focus',im['on_focus']),
            ('focus',im['off_focus']),('selected','active',im['on_hover']),
            ('active',im['off_hover']),('selected',im['on']),sticky='w')
        style.layout('TCheckbutton',[('Checkbutton.padding',{'sticky':'nswe','children':[
            ('STK.Check.indicator',{'side':'left','sticky':'w'}),
            ('Checkbutton.label',{'side':'left','sticky':'nswe'})]})])

    def install_rounded_buttons(self,style):
        # Shared immutable images; ttk handles hover/press/focus and stretching natively.
        self.button_images={}
        for kind,names in {'normal':('TButton','Action.TButton'),'primary':('Accent.TButton','Primary.TButton'),'header_normal':('HeaderNormal.TButton',),'header_primary':('HeaderPrimary.TButton',),'command_primary':('CommandPrimary.TButton',),'transfer':('Transfer.TButton',),'restore':('Restore.TButton',)}.items():
            images={state:tk.PhotoImage(master=self.root,file=str(ASSETS/'ui_assets'/f'{kind}_{state}.png')) for state in ('normal','active','pressed','disabled','focus')}
            self.button_images[kind]=images
            element=f'STK.{kind}.border'
            style.element_create(element,'image',images['normal'],('disabled',images['disabled']),('pressed',images['pressed']),('focus',images['focus']),('active',images['active']),border=(7,7,7,7),sticky='nsew')
            layout=[(element,{'sticky':'nsew','children':[('Button.padding',{'sticky':'nsew','children':[('Button.label',{'sticky':'nsew'})]})]})]
            for name in names: style.layout(name,layout)

