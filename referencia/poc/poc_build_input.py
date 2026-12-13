import openpyxl, csv, json, datetime as dt, sys
X='./Modelo_PMC.xlsx'
inputs=dict(Configuracion=2,Rubros=5,Proveedores=5,Cobertura=3,Productos=9,Stock=3,FMG=5,Pendientes=13,Forecast=13,Lanzamientos=10,Acciones=9,PagoEspecial=5,VentasMes=5,Presupuesto=7,OCEmitidas=11,MarcasSinReposicion=4,Esenciales=5)
EP=dt.datetime(1899,12,30)
def v2(x):
    if isinstance(x,dt.datetime): return (x-EP).days+(x-EP).seconds/86400
    if isinstance(x,dt.date): return (dt.datetime(x.year,x.month,x.day)-EP).days
    if isinstance(x,bool): return x
    return x
wb=openpyxl.load_workbook(X,data_only=True,read_only=True)
m={}
for name,w in inputs.items():
    rows=[]
    for r in wb[name].iter_rows(min_row=7,min_col=2,max_col=w+1,values_only=True):
        if r[0] is None or r[0]=='': continue
        rows.append([v2(x) for x in r])
    m[name]=rows
with open('./Historico_PMC.csv',encoding='utf-8-sig') as f:
    m['Historial']=[[r['Mes'],r['Local'],r['SKU'],r['Unidades'],r['Facturacion']] for r in csv.DictReader(f)]
json.dump(m,open('input.json','w'))
print({k:len(v) for k,v in m.items()})
