"""Explicit generated-interface binding; no global cache deletion."""
API5='{0422828C-F174-495E-AC5D-D31014DBBE87}'
API7='{69AC2981-37C0-4379-84FD-5DD2F3C0A520}'
C3='{2CAF168C-7961-4B90-9DA2-701419BEEFE3}'

def bind(obj, module, name, cache, iid_dispatch):
    if obj is None: raise RuntimeError('Пустой интерфейс: '+name)
    cls=getattr(module,name,None)
    if cls is None:
        iid=module.NamesToIIDMap.get(name)
        if iid is not None: cls=cache.GetClassForCLSID(iid)
    if cls is None: raise RuntimeError('Интерфейс отсутствует в библиотеке типов: '+name)
    cls=getattr(cls,'default_interface',cls)
    raw=getattr(obj,'_oleobj_',obj)
    return cls(raw.QueryInterface(cls.CLSID,iid_dispatch))

def connect():
    import pythoncom as pc
    from win32com.client import gencache
    api5=gencache.EnsureModule(API5,0,1,0,bForDemand=False)
    api7=gencache.EnsureModule(API7,0,1,0,bForDemand=False)
    c3=gencache.EnsureModule(C3,0,1,0,bForDemand=False).constants
    # One running KOMPAS instance, never start a second one.
    a5=bind(pc.connect('Kompas.Application.5'),api5,'KompasObject',gencache,pc.IID_IDispatch)
    a7=bind(a5.ksGetApplication7(),api7,'IApplication',gencache,pc.IID_IDispatch)
    return a5,a7,api7,c3,gencache,pc.IID_IDispatch
