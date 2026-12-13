/* Motor del PMC. Compatible con Windows Script Host y Node.js. */
(function () {
  "use strict";
  var dayMs = 86400000, epoch = 25569;
  function list(x) { return x ? (Object.prototype.toString.call(x) === "[object Array]" ? x : [x]) : []; }
  function each(a, f) { for (var i = 0; i < a.length; i++) f(a[i], i); }
  function map(a, f) { var out = []; each(a, function (x, i) { out.push(f(x, i)); }); return out; }
  function keep(a, f) { var out = []; each(a, function (x) { if (f(x)) out.push(x); }); return out; }
  function sum(a, f) { var total = 0; each(a, function (x) { total += f(x); }); return total; }
  function t(x) { return x === null || typeof x === "undefined" ? "" : String(x).replace(/^\s+|\s+$/g, ""); }
  function yes(x) { return t(x).toUpperCase().replace(/\u00cd/g,"I")==="SI"; }
  function n(x) { return t(x) === "" ? 0 : Number(x); }
  function nonneg(x) { return Math.max(0, n(x) || 0); }
  function k() { return "$" + Array.prototype.join.call(arguments, "\u001f"); }
  function bag() { return { index: {}, rows: [] }; }
  function get(b, key, make) {
    if (!b.index[key] && make) { b.index[key] = make(); b.rows.push(b.index[key]); }
    return b.index[key];
  }
  function date(y,m,d) { return Math.floor(Date.UTC(y,m,d)/dayMs)+epoch; }
  function asDate(d) { return new Date((d-epoch)*dayMs); }
  function mo(d, shift) { var v = asDate(d); return date(v.getUTCFullYear(), v.getUTCMonth()+(shift || 0), 1); }
  function rangeEnd(d) { return mo(d, 1)-1; }
  function whole(x) { return Math.max(0, Math.round(nonneg(x))); }
  function fmt(d) { var v = asDate(d); return v.getUTCFullYear()+("0"+(v.getUTCMonth()+1)).slice(-2)+("0"+v.getUTCDate()).slice(-2); }
  function cmp(a,b) { return a < b ? -1 : a > b ? 1 : 0; }
  function ratio(a,b) { return b ? a / b : 0; }
  function coverageEnd(d, months) {
    var full = Math.floor(months), next = mo(d, full+1);
    return next-1+(months-full)*(mo(next, 1)-next);
  }
  function split(amount, items, weight) {
    var total = sum(items, weight), left = amount, out = [], i;
    each(items, function (item, i) {
      var exact = ratio(amount * weight(item), total), base = Math.floor(exact);
      out.push({ i:i, qty:base, rest:exact-base }); left -= base;
    });
    if (total > 0) {
      out.sort(function (a,b) { return b.rest-a.rest || a.i-b.i; });
      for (i=0; i<left && i<out.length; i++) out[i].qty++;
      out.sort(function (a,b) { return a.i-b.i; });
    }
    return map(out, function (x) { return x.qty; });
  }

  function calculate(data) {
    var settings = {}, alerts = [], output = {}, master = bag(), brands = bag(), suppliers = bag(), rubrics = bag();
    var stock = bag(), fmg = bag(), sales = bag(), forecast = bag(), monthly = bag(), groups = bag(), plan = bag(), oc = bag();
    var launches = list(data.Lanzamientos), actions = list(data.Acciones), arrivals = [], transfers = [], fmgDetail = [], fmgBySku=bag();
    var locs = { "$D07":true, "$D10":true, "$D14":true, "$D20":true, "$D25":true, "$D30":true, "$D35":true };
    var depots = {}, month, cut, end, verification, leadAep, leadInterior, toleranceU, toleranceV;
    function warn(type, ref, msg) { alerts.push([type, ref, msg]); }
    function isLocal(x) { return !!locs[k(x)]; }
    function isDepot(x) { return !!depots[k(x)]; }
    function transport(local) { return local === "D07" ? leadAep : leadInterior; }
    each(list(data.Configuracion), function (r) { if(t(r[0])) settings[k(t(r[0]))]=r[1]; });
    month = n(settings[k("Mes PMC")]); cut = n(settings[k("Corte de stock")]);
    if (!(month >= 40000 && month === mo(month) && cut === Math.floor(cut) && cut >= mo(month,-1) && cut < rangeEnd(month))) {
      throw Error("Configurar el primer dia del mes PMC y un corte de stock anterior al ultimo dia del mes PMC.");
    }
    end = rangeEnd(month);
    var configuredTransition=n(settings[k("Inicio transicion")])||month;
    if(configuredTransition>month)throw Error("Inicio de transicion posterior al mes PMC");
    var transition=configuredTransition<mo(month,-1)?month:Math.min(month,Math.max(cut+1,configuredTransition));
    var earliestIssue=Math.max(month,cut+1);
    verification = nonneg(settings[k("Dias verificacion")]);
    leadAep = nonneg(settings[k("Dias AEP")]);
    leadInterior = nonneg(settings[k("Dias Interior")]);
    toleranceU = nonneg(settings[k("Tolerancia unidades")]);
    toleranceV = nonneg(settings[k("Tolerancia pesos")]);
    depots[k(t(settings[k("Deposito 1")]))]=true;
    depots[k(t(settings[k("Deposito 2")]))]=true;
    if (!t(settings[k("Deposito 1")]) || !t(settings[k("Deposito 2")]) || t(settings[k("Deposito 1")]) === t(settings[k("Deposito 2")])) throw Error("Identificar los dos depositos con codigos distintos.");
    each(list(data.Rubros), function (r) {
      if (!t(r[0])) return;
      if (rubrics.index[k(t(r[0]))]) throw Error("Rubro duplicado: "+r[0]);
      get(rubrics,k(t(r[0])),function(){ return { name:t(r[0]), months:nonneg(r[1]), base:whole(r[2]) || 1, max:whole(r[3]) || whole(r[2]) || 1, top:yes(r[4]) }; });
    });
    var defaultLead=t(settings[k("Plazo mediana compania")])===""?null:nonneg(settings[k("Plazo mediana compania")]);
    each(list(data.Proveedores), function (r) {
      if(!t(r[0]))return;
      if(suppliers.index[k(t(r[0]))]) throw Error("Proveedor duplicado: "+r[0]);
      get(suppliers,k(t(r[0])),function(){ return {name:t(r[0]), lead:t(r[1])===""?defaultLead:nonneg(r[1]), verify:t(r[2])===""?verification:nonneg(r[2]), terms:t(r[3]), method:t(r[4]),source:t(r[1])===""?"Mediana compania":"Mediana proveedor"}; });
    });
    var overrides = {};
    each(list(data.Cobertura),function(r){
      if(t(r[0]) && t(r[1]) && t(r[2])!=="") overrides[k(t(r[0]),t(r[1]))]=nonneg(r[2]);
    });
    var blocked={}, usedBlocks={};
    each(list(data.MarcasSinReposicion),function(r){
      var brand=t(r[0]).toUpperCase(), supplier=t(r[1]).toUpperCase();
      if(brand&&yes(r[2]))blocked[k(brand,supplier)]={brand:t(r[0]),supplier:t(r[1])};
    });
    each(list(data.Productos),function(r){
      var id=t(r[0]), rub=t(r[1]), sup=t(r[2]), name=t(r[3]), mode=t(r[4]).toUpperCase();
      if(!id)return;
      if(master.index[k(id)]) throw Error("SKU duplicado en Productos: "+id);
      if(!rub || !sup || !name) throw Error("Completar rubro, proveedor y marca del SKU "+id);
      var hasCost=t(r[6])!==""&&isFinite(n(r[6]))&&n(r[6])>=0;
      var type=hasCost?(n(r[6])===0?"Consignacion":"Compra"):"Sin clasificar";
      if(!hasCost&&yes(r[5]))warn("Maestro",id,"Costo ausente o invalido. Revisar modalidad antes de emitir una orden");
      if(hasCost&&mode&&((mode==="COMPRA")!==(type==="Compra")))warn("Maestro",id,"La modalidad informada difiere del costo. Se usa el costo");
      var b=get(brands,k(rub,sup,name,type),function(){return {rub:rub,sup:sup,name:name,mode:type,skus:[]};});
      var g=get(groups,k(rub,sup,type),function(){return {rub:rub,sup:sup,mode:type,skus:[],target:0,projected:0,fmg:0,regular:0};});
      if(!suppliers.index[k(sup)])get(suppliers,k(sup),function(){return {name:sup,lead:defaultLead,verify:verification,terms:"",method:"",source:"Mediana compania"};});
      var blockId=k(name.toUpperCase(),sup.toUpperCase()), brandId=k(name.toUpperCase(),"");
      var stopped=!!(blocked[blockId]||blocked[brandId]);
      if(blocked[blockId])usedBlocks[blockId]=true;
      if(blocked[brandId])usedBlocks[brandId]=true;
      var sku=get(master,k(id),function(){return {id:id,rub:rub,sup:sup,b:b,g:g,active:yes(r[5]),blocked:stopped,orderable:hasCost&&yes(r[5])&&!stopped,cost:nonneg(r[6]),hasCost:hasCost,start:n(r[7]),weight:nonneg(r[8])||1,daily:bag(),available:[],pending:[],fmg:0,stockTotal:0,recent:0};});
      b.skus.push(sku); g.skus.push(sku);
    });
    var bKey;
    for(bKey in blocked){
      if(Object.prototype.hasOwnProperty.call(blocked,bKey)&&!usedBlocks[bKey])warn("Marca sin reposicion",blocked[bKey].brand,"El bloqueo no encontro coincidencias en Productos");
    }
    each(list(data.Historial),function(r){
      var m=mo(n(r[0])), local=t(r[1]), sku=master.index[k(t(r[2]))], u=n(r[3]), v=n(r[4]);
      if(!t(r[2]) || !isLocal(local) || !sku || m<date(2000,0,1) || m>=mo(cut))return;
      var s=get(sales,k(m,local,sku.id),function(){return {m:m,l:local,s:sku,u:0,v:0};});
      s.u+=u; s.v+=v;
    });
    var rank=bag(), histIdx=bag(), historyStart=mo(cut,-12), recentStart=mo(cut,-3), usedMonths={};
    each(sales.rows,function(s){
      var b=get(histIdx,k(s.l,s.m,s.s.b.rub),function(){return {records:[]};});
      b.records.push(s);
      if(s.m>=historyStart) get(rank,k(s.s.b.name),function(){return {name:s.s.b.name,v:0};}).v+=s.v;
      if(s.m>=recentStart){s.s.recent+=s.u;usedMonths[k(s.m)]=true;}
    });
    rank.rows.sort(function(a,b){return b.v-a.v || cmp(a.name,b.name);});
    var top={};
    each(rank.rows.slice(0,10),function(x,i){if(x.v>0)top[k(x.name)]=i+1;});

    each(list(data.Stock),function(r){
      if(!t(r[0]))return;
      var sku=master.index[k(t(r[0]))], place=t(r[1]);
      if(!sku || (!isLocal(place)&&!isDepot(place))) {warn("Stock",t(r[0]),"SKU o ubicacion fuera del maestro");return;}
      var row=get(stock,k(sku.id,place),function(){return {sku:sku,p:place,u:0};}); row.u+=nonneg(r[2]);sku.stockTotal+=nonneg(r[2]);
    });
    function onHand(sku,p) { var row=stock.index[k(sku.id,p)]; return row?row.u:0; }
    var priorities=bag();
    function addPriority(r,kind){
      var sku=master.index[k(t(r[0]))], local=t(r[1]);
      if(!t(r[0]))return;
      if(!isLocal(local)){warn(kind,t(r[0]),"Local sin correspondencia");return;}
      if(n(r[4])&&n(r[4])<cut+1||n(r[3])&&n(r[3])>end)return;
      var id=k(t(r[0]),local), priority=get(priorities,id,function(){
        return {id:t(r[0]),s:sku,l:local,min:null,fmg:false,essential:false};
      });
      if(kind==="FMG")priority.fmg=true;else priority.essential=true;
      if(t(r[2])!=="")priority.min=priority.min===null?nonneg(r[2]):Math.max(priority.min,nonneg(r[2]));
      if(!sku){warn(kind,t(r[0]),"SKU sin correspondencia");return;}
      if(!sku.orderable)return;
      if(t(r[2])===""){
        var available=onHand(sku,local);
        if(!available&&kind==="FMG")fmgDetail.push([sku.id,sku.b.name,local,null,0,0,null,null,null,"Sin stock. Minimo sin informar"]);
        return;
      }
      var item=get(fmg,id,function(){
        var item={s:sku,l:local,min:0};
        get(fmgBySku,k(sku.id),function(){return {items:[]};}).items.push(item);
        return item;
      });
      item.min=Math.max(nonneg(r[2]),item.min);
      var start=Math.max(cut+1,n(r[3])||cut+1), finish=n(r[4])||0;
      item.start=item.start?Math.min(item.start,start):start;
      item.end=item.end===undefined?finish:(!item.end||!finish?0:Math.max(item.end,finish));
    }
    each(list(data.FMG),function(r){addPriority(r,"FMG");});
    each(list(data.Esenciales),function(r){addPriority(r,"Esencial");});

    each(list(data.Pendientes),function(r){
      var id=t(r[0]), sku=master.index[k(t(r[1]))], dest=t(r[3]);
      if(!id)return;
      if(!sku || !isLocal(dest)){warn("OC pendiente",id,"SKU o destino sin correspondencia");return;}
      var o=get(oc,k(id,sku.sup),function(){return {id:id, received:false, lines:[]};});
      var ordered=nonneg(r[4]), received=Math.max(nonneg(r[5]),nonneg(r[7])), physical=Math.min(received,nonneg(r[9]));
      if(received>0 || yes(r[11]))o.received=true;
      o.lines.push({s:sku,dest:dest,issued:n(r[2]),ordered:ordered,received:received,dep:n(r[6]),verified:nonneg(r[7]),vd:n(r[8]),physical:physical,eta:n(r[10]),hold:yes(r[12])&&!n(r[10])});
    });
    each(oc.rows,function(o){
      each(o.lines,function(x){
        var supplier=suppliers.index[k(x.s.sup)], dep=x.dep||x.eta, ready=0, ordered=x.ordered, arrived=x.received;
        var qty=o.received?Math.max(0,arrived-x.physical):ordered;
        var state=o.received?"Entregada":"Pendiente";
        if(o.received && ordered>arrived)state="Saldo descartado";
        if(qty && !dep && x.issued && supplier && supplier.lead!==null)dep=x.issued+Math.ceil(supplier.lead);
        if(qty > 0){
          if(!o.received && (x.hold || !dep || dep<=cut)){
            state=x.hold?"Confirmar cobertura":(dep?"Demorada sin fecha":"Falta fecha o plazo");
            warn("OC pendiente",o.id,state+" para "+x.s.id);
          } else {
            var verify=supplier?supplier.verify:verification;
            var verified=Math.min(qty,Math.max(0,x.verified-x.physical));
            if(verified>0)x.s.pending.push({u:verified,d:Math.max(cut+1,x.vd||cut+1),p:x.dest,central:x.dest==="D07"});
            if(qty>verified && dep){
              ready=Math.max(cut+1,dep+Math.ceil(verify));
              x.s.pending.push({u:qty-verified,d:ready,p:x.dest,central:x.dest==="D07"});
            } else if(qty>verified && !dep)warn("OC pendiente",o.id,"Falta ingreso a deposito para "+x.s.id);
          }
        }
        arrivals.push([o.id,x.s.id,x.dest,ordered,arrived,x.physical,o.received?Math.max(0,ordered-arrived):0,qty,dep||null,ready||x.vd||null,state]);
      });
    });

    var buckets=bag(), useful={};
    each(list(data.Forecast),function(r){
      var m=n(r[0]), l=t(r[1]), rub=t(r[2]);
      if(!rub)return;
      if(!isLocal(l)||m!==mo(m)){warn("Forecast",rub,"Mes o local invalido");return;}
      if(!rubrics.index[k(rub)]){warn("Forecast",rub,"Rubro sin parametro de cobertura");return;}
      if(forecast.index[k(m,l,rub)])throw Error("Forecast duplicado en "+fmt(m)+" / "+l+" / "+rub);
      var f=get(forecast,k(m,l,rub),function(){return {m:m,l:l,r:rub,raw:r,bu:whole(r[3]),bv:Math.round(nonneg(r[4])*100),final:[],diff:[]};});
      get(buckets,k(m,l),function(){return {rows:[]};}).rows.push(f);
      useful[k(m,rub)]=true;
    });
    function adjust(rows,baseCol,overrideCol,shareCol,field,scale){
      var total=sum(rows,function(f){return f[baseCol];}), fixed=0, useShare=false, free=[], i;
      each(rows,function(f){
        var absol=t(f.raw[overrideCol])!=="", share=t(f.raw[shareCol])!=="";
        if(share)useShare=true;
        if(absol||share){
          f[field]=absol?Math.round(nonneg(f.raw[overrideCol])*scale):Math.round(total*nonneg(f.raw[shareCol]));
          if(absol&&share&&Math.abs(f[field]-total*nonneg(f.raw[shareCol]))>scale*0.01)warn("Share",f.r+"/"+f.l,"El monto editado prevalece sobre el share ingresado");
          fixed+=f[field];
        } else free.push(f);
      });
      var allot=useShare?split(Math.max(0,total-fixed),free,function(f){return f[baseCol];}):map(free,function(f){return f[baseCol];});
      for(i=0;i<free.length;i++)free[i][field]=allot[i];
      if(useShare&&fixed>total)warn("Share",rows[0].l+"/"+fmt(rows[0].m),"Los ajustes fijados superan el total base del local");
      if(useShare&&fixed<total&&!sum(free,function(f){return f[baseCol];}))warn("Share",rows[0].l+"/"+fmt(rows[0].m),"El saldo del total base no tiene categorias libres para repartir");
    }
    var actuals=bag(), actualCut=n(settings[k("Corte ventas")]), tracking=[], applyPace=yes(settings[k("Aplicar ritmo de ventas")]);
    var limitU=nonneg(settings[k("Alerta desvio unidades")]), limitV=nonneg(settings[k("Alerta desvio facturacion")]);
    var minDays=Math.max(1,whole(settings[k("Minimo dias ventas")]));
    if(actualCut&&(!isFinite(actualCut)||actualCut!==Math.floor(actualCut)||actualCut<mo(month,-1)||actualCut>end))throw Error("Corte de ventas fuera del periodo de seguimiento");
    each(list(data.VentasMes),function(r){
      if(!actualCut||n(r[0])!==actualCut)return;
      var local=t(r[1]), rubric=t(r[2]);
      if(!isLocal(local)||!rubric)throw Error("VentasMes requiere local y rubro validos");
      var key=k(local,rubric);
      if(actuals.index[key])throw Error("Venta acumulada duplicada: "+local+"/"+rubric);
      var au=t(r[3])===""?null:n(r[3]), av=t(r[4])===""?null:n(r[4]);
      if((au!==null&&!isFinite(au))||(av!==null&&!isFinite(av)))throw Error("VentasMes contiene importes invalidos");
      get(actuals,key,function(){return {l:local,r:rubric,u:au,v:av,matched:false};});
    });
    each(buckets.rows,function(b){
      adjust(b.rows,"bu",5,7,"u",1); adjust(b.rows,"bv",6,8,"v",100);
      each(b.rows,function(f){
        if(!actualCut||mo(actualCut)!==f.m)return;
        var a=actuals.index[k(f.l,f.r)], days=actualCut-f.m+1, totalDays=rangeEnd(f.m)-f.m+1;
        var expectedU=f.u*days/totalDays, expectedV=f.v/100*days/totalDays;
        var au=a?a.u:null,av=a?a.v:null;
        if(a)a.matched=true;
        var du=au!==null&&expectedU>0?au/expectedU-1:null, dv=av!==null&&expectedV>0?av/expectedV-1:null;
        var pu=au!==null?Math.max(0,au)*totalDays/days:null, pv=av!==null?Math.max(0,av)*totalDays/days:null;
        var alertU=du!==null&&Math.abs(du)>=limitU, alertV=dv!==null&&Math.abs(dv)>=limitV;
        var status=au===null&&av===null?"Falta venta al corte":days<minDays?"Pocos dias":((!expectedU&&au>0)||(!expectedV&&av>0))?"Venta sin forecast":alertU?"Revisar PMC":alertV?"Revisar facturacion":"Dentro del umbral";
        if(applyPace&&days>=minDays&&alertU)f.u=Math.round(pu);
        if(applyPace&&days>=minDays&&alertV)f.v=Math.round(pv*100);
        tracking.push([actualCut,f.l,f.r,expectedU,au,du,expectedV,av,dv,pu,pv,status,f.u,f.v/100]);
      });
      var localU=sum(b.rows,function(f){return f.u;}), localV=sum(b.rows,function(f){return f.v;});
      each(b.rows,function(f){f.su=ratio(f.u,localU);f.sv=ratio(f.v,localV);});
    });
    each(actuals.rows,function(a){
      if(!a.matched)tracking.push([actualCut,a.l,a.r,null,a.u,null,null,a.v,null,null,null,"Sin forecast para el rubro",null,null]);
    });
    var brandByRub=bag();
    each(brands.rows,function(b){get(brandByRub,k(b.rub),function(){return {b:[]};}).b.push(b);});
    function historical(f){
      var eligible=bag(), histMonths=[{m:mo(f.m,-12),w:3},{m:mo(cut,-1),w:1},{m:mo(cut,-2),w:1},{m:mo(cut,-3),w:1}], seen={}, totalU=0, totalV=0;
      each(histMonths,function(h){
        var key=k(h.m);
        if(seen[key])return;seen[key]=true;
        var rows=histIdx.index[k(f.l,h.m,f.r)];
        if(!rows)return;
        var hu=sum(rows.records,function(s){return Math.max(0,s.u);}), hv=sum(rows.records,function(s){return Math.max(0,s.v);});
        if(hu)totalU+=h.w;
        if(hv)totalV+=h.w;
        each(rows.records,function(s){
          var w=get(eligible,k(s.s.id),function(){return {u:0,v:0};});
          w.u+=h.w*ratio(Math.max(0,s.u),hu);w.v+=h.w*ratio(Math.max(0,s.v),hv);
        });
      });
      each(eligible.rows,function(w){w.u=ratio(w.u,totalU);w.v=ratio(w.v,totalV);});
      return eligible;
    }
    var demandBrand=[], control=[], launchIdx=bag(), actionIdx=bag();
    each(launches,function(r){if(t(r[1]))get(launchIdx,k(t(r[0]),t(r[1]),t(r[2]),t(r[3])),function(){return {rows:[]};}).rows.push(r);});
    each(actions,function(r){if(t(r[1]))get(actionIdx,k(t(r[0]),t(r[1]),t(r[2]),t(r[3])),function(){return {rows:[]};}).rows.push(r);});
    each(forecast.rows,function(f){
      var bp=brandByRub.index[k(f.r)], hw=historical(f), active=[];
      if(bp)each(bp.b,function(b){
        var launch=(launchIdx.index[k(f.r,b.name,b.sup,f.l)]||{rows:[]}).rows;
        launch=keep(launch,function(r){
          var explicit=t(r[9]).toUpperCase();
          if(explicit)return (explicit==="COMPRA"?"Compra":"Consignacion")===b.mode;
          return b.mode==="Compra"||!brands.index[k(b.rub,b.sup,b.name,"Compra")];
        });
        var launchMonth=keep(launch,function(r){return mo(n(r[4]))===f.m;});
        var oldLaunch=keep(launch,function(r){return mo(n(r[4]))<=f.m;});
        var promo=(actionIdx.index[k(f.r,b.name,b.sup,f.l)]||{rows:[]}).rows;
        promo=keep(promo,function(r){return n(r[4])<=rangeEnd(f.m)&&n(r[5])>=f.m;});
        var start=f.m, anchor=0;
        each(oldLaunch,function(r){if(mo(n(r[4]))===f.m)start=Math.max(start,n(r[4])); anchor=r;});
        var assortment=keep(b.skus,function(s){return !s.start||s.start<=rangeEnd(f.m);});
        if(!assortment.length)return;
        var skus=keep(assortment,function(s){return s.active;});
        var wu=sum(assortment,function(s){return (hw.index[k(s.id)]||{}).u||0;});
        var wv=sum(assortment,function(s){return (hw.index[k(s.id)]||{}).v||0;});
        var fixedU=null,fixedV=null;
        if(launchMonth.length){
          var r=launchMonth[0];
          if(t(r[5])!=="")fixedU=whole(r[5]); else if(t(r[7])!=="")fixedU=Math.round(f.u*nonneg(r[7]));
          if(t(r[6])!=="")fixedV=Math.round(nonneg(r[6])*100); else if(t(r[8])!=="")fixedV=Math.round(f.v*nonneg(r[8]));
        }
        if(anchor && (!wu || !wv)){
          var launchBase=forecast.index[k(mo(n(anchor[4])),f.l,f.r)]||f;
          if(!wu)wu=t(anchor[7])!==""?nonneg(anchor[7]):ratio(nonneg(anchor[5]),launchBase.u);
          if(!wv)wv=t(anchor[8])!==""?nonneg(anchor[8]):ratio(nonneg(anchor[6])*100,launchBase.v);
        }
        each(promo,function(r){
          var days=Math.min(rangeEnd(f.m),n(r[5]))-Math.max(f.m,n(r[4]))+1;
          var part=days/(rangeEnd(f.m)-f.m+1);
          var mU=Math.max(0,1+part*n(r[6])),mV=Math.max(0,1+part*n(r[7]));
          wu*=mU;wv*=mV;if(fixedU!==null)fixedU=Math.round(fixedU*mU);if(fixedV!==null)fixedV=Math.round(fixedV*mV);
        });
        if(wu||wv||fixedU!==null||fixedV!==null||anchor)active.push({b:b,skus:skus,wu:wu,wv:wv,fu:fixedU,fv:fixedV,start:start,promo:promo});
      });
      function distribute(total, fixedKey, weightKey, candidates){
        var fixed=keep(candidates,function(a){return a[fixedKey]!==null;}), flex=keep(candidates,function(a){return a[fixedKey]===null;});
        var used=sum(fixed,function(a){return a[fixedKey];});
        if(used>total)warn("Lanzamiento",f.r+"/"+f.l+"/"+fmt(f.m),"Las marcas nuevas superan el forecast del rubro");
        if(used<=total && flex.length && !sum(flex,function(a){return a[weightKey];}))warn("Mix",f.r+"/"+f.l+"/"+fmt(f.m),"Sin ponderadores para distribuir el remanente");
        var fixedAmounts=used>total?split(total,fixed,function(a){return a[fixedKey];}):map(fixed,function(a){return a[fixedKey];});
        var remaining=split(Math.max(0,total-used),flex,function(a){return a[weightKey];});
        each(fixed,function(a,i){a[weightKey+"q"]=fixedAmounts[i];});
        each(flex,function(a,i){a[weightKey+"q"]=remaining[i];});
      }
      function distributeByMode(total, fixedKey, weightKey, col){
        var hasBreakdown=t(f.raw[col])!==""&&t(f.raw[col+1])!=="";
        if(!hasBreakdown){distribute(total,fixedKey,weightKey,active);return;}
        var basis=[nonneg(f.raw[col]),nonneg(f.raw[col+1])];
        if(total&&!sum(basis,function(x){return x;})){
          warn("Forecast",f.r+"/"+f.l,"El total ajustado requiere una apertura positiva por modalidad");
          return;
        }
        var amounts=split(total,basis,function(x){return x;});
        each(["Compra","Consignacion"],function(mode,i){
          distribute(amounts[i],fixedKey,weightKey,keep(active,function(a){return a.b.mode===mode;}));
        });
      }
      distributeByMode(f.u,"fu","wu",9);distributeByMode(f.v,"fv","wv",11);
      var su=0,sv=0;
      each(active,function(a){
        var u=a.wuq||0,v=a.wvq||0;su+=u;sv+=v;
        if((!u&&v)||(u&&!v))warn("Precio",a.b.name+"/"+f.l+"/"+fmt(f.m),"Unidades y facturacion no guardan correspondencia");
        var br=[f.m,f.l,f.r,a.b.sup,a.b.name,u,v/100,ratio(u,f.u),ratio(v,f.v),u?v/100/u:null,a.b.mode];
        demandBrand.push(br);
        if(u&&!a.skus.length){
          warn("Surtido",a.b.name+"/"+f.l+"/"+fmt(f.m),"La marca tiene forecast y ningun SKU activo para reabastecer");
          return;
        }
        var skus=a.skus, useHist=!!sum(skus,function(s){return (hw.index[k(s.id)]||{}).u||0;});
        var units=split(u,skus,function(s){return useHist?((hw.index[k(s.id)]||{}).u||0):s.weight;});
        each(skus,function(s,i){
          if(!units[i])return;
          var start=Math.max(a.start,s.start||a.start), stop=rangeEnd(f.m);
          var profile=[], totalTiming=0, d;
          for(d=start;d<=stop;d++){
            var w=1;
            each(a.promo,function(p){if(d>=n(p[4])&&d<=n(p[5]))w*=Math.max(0,1+n(p[6]));});
            profile.push(w);totalTiming+=w;
          }
          if(!totalTiming){profile=map(profile,function(){return 1;});totalTiming=profile.length;}
          get(s.daily,k(f.l),function(){return {l:f.l,periods:[]};}).periods.push({m:f.m,start:start,stop:stop,u:units[i],p:profile,w:totalTiming});
        });
      });
      var du=f.u-su,dv=(f.v-sv)/100;
      if(Math.abs(du)>toleranceU||Math.abs(dv)>toleranceV)warn("Conciliacion",f.r+"/"+f.l+"/"+fmt(f.m),"El total de marcas no concilia con el rubro");
      control.push([f.m,f.l,f.r,f.bu,f.bv/100,f.u,f.v/100,f.su,f.sv,su,sv/100,du,dv,Math.abs(du)<=toleranceU&&Math.abs(dv)<=toleranceV?"OK":"Revisar"]);
    });
    function demand(s,local,from,to){
      var periods=(s.daily.index[k(local)]||{periods:[]}).periods, q=0;
      each(periods,function(p){
        var first=Math.max(from,p.start),last=Math.min(to,p.stop), d;
        if(first>last)return;
        if(first===p.start && last===p.stop){q+=p.u;return;}
        for(d=first;d<=last;d++){
          var part=Math.min(1,last-d+1);
          q+=p.u*ratio(p.p[d-p.start],p.w)*part;
        }
      });
      return q;
    }
    each(groups.rows,function(g){
      var rub=rubrics.index[k(g.rub)], ov=overrides[k(g.rub,g.sup)];
      if(!rub){warn("Cobertura",g.rub,"Falta definir meses del rubro");return;}
      g.months=typeof ov==="undefined"?rub.months:ov;
      g.horizon=coverageEnd(month,g.months);
      g.lead=suppliers.index[k(g.sup)];
      if(!sum(g.skus,function(s){return s.orderable?1:0;}))return;
      var lastRequired=g.horizon>end?mo(Math.ceil(g.horizon)):month, m;
      for(m=mo(cut);m<=lastRequired;m=mo(m,1))if(!useful[k(m,g.rub)])warn("Forecast",g.rub+"/"+fmt(m),"Sin forecast para el horizonte de "+g.sup);
    });

    each(master.rows,function(s){
      if(!s.orderable)return;
      var centralStock=0, lots=[], d;
      each([t(settings[k("Deposito 1")]),t(settings[k("Deposito 2")])],function(p){
        var u=onHand(s,p);centralStock+=u;if(u>0)lots.push({p:p,d:cut,u:u});
      });
      var companyStock=centralStock;
      each(["D07","D10","D14","D20","D25","D30","D35"],function(l){companyStock+=onHand(s,l);});
      var targeted=(fmgBySku.index[k(s.id)]||{items:[]}).items;
      var localNeed=bag();
      each(targeted,function(f){
        var l=f.l, supplier=s.g.lead, horizon=end;
        if(supplier && supplier.lead!==null && forecast.index[k(mo(month,1),l,s.rub)]){
          horizon=Math.min(rangeEnd(mo(month,1)),end+Math.ceil(supplier.lead)+Math.ceil(supplier.verify)+transport(l));
        }
        if(f.end)horizon=Math.min(horizon,f.end);
        if(f.start>horizon)return;
        var have=onHand(s,l), first=0, max=0;
        var dated=keep(s.pending,function(p){return !p.central&&p.p===l;});
        for(d=cut+1;d<=horizon;d++){
          have+=sum(dated,function(p){return p.d+transport(l)===d?p.u:0;});
          have-=demand(s,l,d,d);
          if(d>=f.start){
            if(have+0.000001<f.min && !first)first=d;
            max=Math.max(max,f.min-have);
          }
        }
        get(localNeed,k(l),function(){return {l:l,first:first,max:Math.max(0,Math.ceil(max-0.000001)),f:f,horizon:horizon};});
      });
      each(s.pending,function(p){if(p.central)lots.push({p:"OC destino AEP",d:p.d,u:p.u});});
      lots.sort(function(a,b){return a.d-b.d || cmp(a.p,b.p);});
      localNeed.rows.sort(function(a,b){return (a.first||999999)-(b.first||999999) || cmp(a.l,b.l);});
      each(localNeed.rows,function(y){
        var l=y.l, use=[], want=y.max;
        each(lots,function(lot){
          var qty=Math.min(lot.u,want);
          if(qty<=0 || lot.d+transport(l)>y.horizon)return;
          lot.u-=qty;want-=qty; use.push({d:lot.d+transport(l),u:qty});
          transfers.push([s.id,s.b.name,lot.p,l,qty,lot.d,lot.d+transport(l)]);
        });
        var have=onHand(s,l), need=0, first=0, allocated=sum(use,function(x){return x.u;});
        var supplier=s.g.lead, earliest=supplier&&supplier.lead!==null?earliestIssue+Math.ceil(supplier.lead)+Math.ceil(supplier.verify)+transport(l):0;
        for(d=cut+1;d<=y.horizon;d++){
          have+=sum(use,function(p){return p.d===d?p.u:0;});
          have+=sum(s.pending,function(p){return !p.central&&p.p===l&&p.d+transport(l)===d?p.u:0;});
          have-=demand(s,l,d,d);
          if(d>=y.f.start&&have<y.f.min-0.000001&&!first)first=d;
          if(d>=y.f.start&&d>=Math.min(earliest||month,y.horizon))need=Math.max(need,y.f.min-have);
          else have=Math.max(0,have);
        }
        var qty=Math.max(0,Math.ceil(need-0.000001));
        s.fmg+=qty;
        if(qty)s.available.push({u:qty,date:first,l:l,kind:"FMG"});
        fmgDetail.push([s.id,s.b.name,l,y.f.min,onHand(s,l),allocated,first||null,qty,earliest||null,first&&(!earliest||first<earliest)?"Gestionar antes":""]);
      });
      var incoming=sum(s.pending,function(p){return p.d+(p.central?0:transport(p.p))<=end?p.u:0;});
      var rolling=sum(s.daily.rows,function(l){return demand(s,l.l,cut+1,end);});
      s.projected=companyStock+incoming-rolling;
      s.needBy=end;
      if(s.projected<0 && s.daily.rows.length) {
        var stockRun=companyStock;
        for(d=cut+1;d<=end;d++){
          stockRun+=sum(s.pending,function(p){return p.d+(p.central?0:transport(p.p))===d?p.u:0;});
          var sale=sum(s.daily.rows,function(l){return demand(s,l.l,d,d);});
          if(sale>0 && stockRun<sale){s.needBy=d;break;}
          stockRun-=sale;
        }
      }
      s.target=sum(s.daily.rows,function(l){return demand(s,l.l,end+1,s.g.horizon||end);});
      s.bridge=0;
      if(transition<month&&s.g.lead&&s.g.lead.lead!==null){
        var route=leadAep;
        each(s.daily.rows,function(l){route=Math.max(route,transport(l.l));});
        var beforeJanuary=month+Math.ceil(s.g.lead.lead)+Math.ceil(s.g.lead.verify)+route-1;
        var balance=companyStock;
        for(d=cut+1;d<=Math.min(beforeJanuary,end);d++){
          balance+=sum(s.pending,function(p){return p.d+(p.central?0:transport(p.p))===d?p.u:0;});
          balance-=sum(s.daily.rows,function(l){return demand(s,l.l,d,d);});
          if(d>=transition)s.bridge=Math.max(s.bridge,Math.ceil(-balance-0.000001));
        }
      }
      s.g.target+=s.target;s.g.projected+=s.projected;s.g.fmg+=s.fmg;
    });
    var gView=[], stockView=[], payable=bag();
    each(list(data.PagoEspecial),function(r){
      if(!t(r[0])||!n(r[2]))return;
      get(payable,k(t(r[0]),t(r[1]),n(r[2])),function(){return {terms:t(r[3]),method:t(r[4])};});
    });
    each(groups.rows,function(g){
      var eligible=keep(g.skus,function(s){return s.orderable;});
      if(!eligible.length)return;
      var need=Math.max(0,Math.ceil(g.target-g.projected-g.fmg-0.000001));
      var units=split(need,eligible,function(s){return Math.max(0,s.target-s.projected-s.fmg);});
      each(eligible,function(s,i){
        var qty=units[i]||0;
        g.regular+=qty;
        var bridge=Math.min(qty,s.bridge);
        if(bridge)s.available.push({u:bridge,date:s.needBy,l:"",kind:"Transicion"});
        if(qty>bridge)s.available.push({u:qty-bridge,date:bridge?end:s.needBy,l:"",kind:"Cobertura"});
        each(["D07","D10","D14","D20","D25","D30","D35"],function(l){
          var current=onHand(s,l);
          if(!current)return;
          var projected=current+sum(s.pending,function(p){return !p.central&&p.p===l&&p.d+transport(l)<=end?p.u:0;})-demand(s,l,cut+1,end);
          var goal=demand(s,l,end+1,g.horizon||end);
          if(projected>goal+0.000001)stockView.push([g.rub,g.sup,s.b.name,s.id,l,projected,goal,projected-goal]);
        });
      });
      gView.push([g.rub,g.sup,g.months,g.horizon?Math.floor(g.horizon):null,g.projected,g.target,g.fmg,g.regular,g.fmg+g.regular,g.mode]);
    });
    var purchaseBatches=bag();
    each(master.rows,function(s){
      if(!s.available.length)return;
      var v=s.g.lead,rub=rubrics.index[k(s.rub)];
      if(!rub)return;
      if(!v||v.lead===null)warn("Orden",s.id,"Falta plazo de proveedor");
      each(s.available,function(x){
        x.s=s;x.v=v;
        var localLead=x.l?transport(x.l):leadAep;
        if(!x.l)each(s.daily.rows,function(l){
          if(demand(s,l.l,month,end)>0)localLead=Math.max(localLead,transport(l.l));
        });
        x.localLead=localLead;
        x.deadline=v&&v.lead!==null?x.date-Math.ceil(v.lead)-Math.ceil(v.verify)-localLead:month;
        x.cap=rub.top?(top[k(s.b.name)]?Math.max(rub.max,2):rub.base):rub.max;
        get(purchaseBatches,k(s.rub,s.sup),function(){return {xs:[]};}).xs.push(x);
      });
    });
    var planDetail=[];
    each(purchaseBatches.rows,function(batch){
      var xs=batch.xs, cap=1, first=earliestIssue, i;
      each(xs,function(x){cap=Math.min(4,Math.max(cap,x.cap));});
      for(i=0;i<xs.length;i++)if(xs[i].deadline<(xs[i].kind==="Transicion"?transition:earliestIssue))warn("Fecha de OC",xs[i].s.id+"/"+xs[i].l,"La emision requerida cae antes del inicio del tramo");
      var windows=[first];
      for(i=1;i<cap;i++)windows.push(first+Math.floor(i*(end-first+1)/cap));
      each(xs,function(x){
        var s=x.s, issue=first, usable=Math.min(x.cap,windows.length), j;
        for(j=1;j<usable;j++)if(windows[j]<=x.deadline)issue=windows[j];
        if(x.kind==="Transicion")issue=transition;
        if(!x.v||x.v.lead===null)issue=null;
        var dep=issue?issue+Math.ceil(x.v.lead):null;
        var ready=dep?dep+Math.ceil(x.v.verify)+x.localLead:null;
        if(x.kind==="FMG"&&ready&&ready>x.date)warn("FMG",s.id+"/"+x.l,"No llega a la fecha de necesidad con la emision del PMC");
        var id=fmt(month).slice(0,6)+"|"+s.rub+"|"+s.sup+"|"+s.b.name+"|"+(issue?fmt(issue):"Sin fecha")+"|"+s.b.mode;
        var pay=payable.index[k(s.sup,s.b.name,issue)]||payable.index[k(s.sup,"",issue)], p=get(plan,k(id),function(){
          return {id:id,r:s.rub,s:s.sup,b:s.b.name,u:0,c:0,issue:issue,dep:dep,mode:s.b.mode,terms:(pay&&pay.terms)||(x.v&&x.v.terms)||"",method:(pay&&pay.method)||(x.v&&x.v.method)||"",source:issue?x.v.source:"Falta plazo"};
        });
        p.u+=x.u; p.c+=x.u*s.cost;
        planDetail.push([id,s.id,s.rub,s.sup,s.b.name,x.kind,x.l,x.u,s.cost,x.date,x.deadline,issue,dep,ready,s.b.mode]);
      });
    });
    function saleRows(rows) {
      var by=bag();
      each(rows,function(r){
        var b=get(by,k(r[0],r[2],r[3],r[4],r[10]),function(){return {m:r[0],r:r[2],p:r[3],b:r[4],u:0,v:0,mode:r[10]};});
        b.u+=r[5];b.v+=r[6];
      });
      by.rows.sort(function(a,b){return a.m-b.m||cmp(a.r,b.r)||cmp(a.b,b.b);});
      return map(by.rows,function(r){return [r.m,r.r,r.p,r.b,r.u,Math.round(r.v*100)/100,r.mode];});
    }
    plan.rows.sort(function(a,b){return cmp(a.r,b.r)||cmp(a.s,b.s)||cmp(a.b,b.b)||a.issue-b.issue;});
    output.PMC=map(plan.rows,function(p){var buy=p.mode==="Compra";return [p.s,p.b,Math.round(p.c*100)/100,p.u,p.issue,p.dep,buy?p.terms:"",buy?p.method:"",p.r,p.id,p.mode,!p.issue?"Sin fecha":p.issue<month?"Transicion":"Mes PMC",p.source];});
    var budget=bag();
    function budgetFor(m,r){return get(budget,k(m,r),function(){return {m:m,r:r,approved:null,issued:0,suggested:0,unitsBuy:0,unitsCons:0};});}
    function inBudget(m){return m===month||(transition<month&&m===mo(month,-1));}
    each(rubrics.rows,function(r){budgetFor(month,r.name);if(transition<month)budgetFor(mo(month,-1),r.name);});
    each(list(data.Presupuesto),function(r){
      var m=n(r[0]), rub=t(r[1]);
      if(!inBudget(m)||!rub||t(r[2])===""||t(r[4]).toUpperCase()!=="CARGADO")return;
      var b=budgetFor(m,rub);b.approved=(b.approved===null?0:b.approved)+n(r[2]);
    });
    each(list(data.OCEmitidas),function(r){
      var d=n(r[1]),m=mo(d),rub=t(r[2]);
      if(!t(r[0])||!d||d>cut||!inBudget(m)||!rub||t(r[10]).toUpperCase().indexOf("CONSIG")===0)return;
      budgetFor(m,rub).issued+=n(r[5]);
    });
    each(plan.rows,function(r){
      if(!r.issue)return;
      var b=budgetFor(mo(r.issue),r.r);
      if(r.mode==="Compra"){b.suggested+=Math.round(r.c*100)/100;b.unitsBuy+=r.u;}else b.unitsCons+=r.u;
    });
    budget.rows.sort(function(a,b){return a.m-b.m||cmp(a.r,b.r);});
    output.AjustePMC=map(budget.rows,function(b){
      var balance=b.approved===null?null:b.approved-b.issued;
      return [b.m,b.r,b.approved,b.issued,balance,b.suggested,balance===null?null:Math.max(0,b.suggested-balance),b.unitsBuy,b.unitsCons,balance===null?"Presupuesto pendiente":b.suggested>balance?"Revisar ampliacion":"Dentro del saldo"];
    });
    output.VentaMes=saleRows(keep(demandBrand,function(r){return r[0]===month;}));
    output.VentaFutura=saleRows(keep(demandBrand,function(r){return r[0]>month;}));
    output.VentaLocal=demandBrand;
    output.ControlForecast=control;
    output.CoberturaCalc=gView;
    output.FMGCalc=fmgDetail;
    output.Despachos=transfers;
    output.IngresosCalc=arrivals;
    output.Excedentes=stockView;
    output.DetalleOC=planDetail;
    output.Alertas=alerts;
    output.Seguimiento=tracking;
    var priorityOutput=bag();
    each(fmgDetail,function(r){
      if(r[3]!==null)get(priorityOutput,k(r[0],r[2]),function(){return r;});
    });
    output.Prioritarios=map(priorities.rows,function(p){
      var sku=p.s, found=priorityOutput.index[k(p.id,p.l)], local=sku?onHand(sku,p.l):null;
      var source=p.fmg&&p.essential?"FMG y esencial":p.fmg?"FMG":"Esencial";
      var status=!sku?"SKU sin maestro":sku.blocked?"Marca sin reposicion":!sku.orderable?"SKU no habilitado":p.min===null?"Minimo sin informar":found&&found[7]>0?"Reponer":local<p.min?"Debajo del minimo":"Sin faltante calculado";
      return [p.id,sku?sku.b.name:"",p.l,source,p.min,local,found?found[5]:null,found?found[7]:sku&&sku.orderable&&p.min!==null?0:null,found?found[6]:null,status];
    });
    var maxCover=t(settings[k("Alerta meses baja rotacion")])===""?6:nonneg(settings[k("Alerta meses baja rotacion")]);
    var fullHistory=!!(usedMonths[k(recentStart)]&&usedMonths[k(mo(cut,-2))]&&usedMonths[k(mo(cut,-1))]);
    var slow=[];
    if(!fullHistory)warn("Rotacion","Tres meses cerrados","Falta historico en al menos uno de los ultimos tres meses");
    if(fullHistory)each(master.rows,function(s){
      if(!s.stockTotal||s.start&&s.start>=recentStart)return;
      var recent=Math.max(0,s.recent), cover=recent?s.stockTotal/(recent/3):null;
      if(recent&&cover<=maxCover)return;
      var cause=recent?"Cobertura alta":"Sin venta en 3 meses";
      var action=s.blocked?"Gestionar salida de stock":recent?"Revisar futuras ordenes":"Revisar salida y reposicion";
      slow.push([s.id,s.b.name,s.sup,s.rub,s.b.mode,s.stockTotal,recent,cover,s.hasCost?s.stockTotal*s.cost:null,cause,action]);
    });
    slow.sort(function(a,b){return (b[8]||0)-(a[8]||0)||b[5]-a[5]||cmp(a[0],b[0]);});
    output.BajaRotacion=slow;
    output.Meta={month:month,cut:cut,rubrics:rubrics.rows.length,
      actualCut:actualCut||null,
      saleAlerts:sum(tracking,function(r){return /^(Revisar|Venta sin forecast|Sin forecast)/.test(r[11])?1:0;})};
    return output;
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports=calculate;
  } else {
    var nativeJSON=typeof JSON !== "undefined" ? JSON : null;
    function parse(s) {
      if(nativeJSON)return nativeJSON.parse(s);
      if(!/^[\],:{}\s]*$/.test(s.replace(/\\(?:["\\\/bfnrt]|u[0-9a-fA-F]{4})/g,"@").replace(/"[^"\\\n\r]*"|true|false|null|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?/g,"]").replace(/(?:^|:|,)(?:\s*\[)+/g,"")))throw Error("JSON de entrada invalido");
      return eval("("+s+")");
    }
    function encode(a) {
      if(nativeJSON)return nativeJSON.stringify(a);
      if(a===null||typeof a==="undefined")return "null";
      if(typeof a==="number")return isFinite(a)?String(a):"null";
      if(typeof a==="boolean")return String(a);
      if(typeof a==="string")return '"'+a.replace(/["\\\u0000-\u001f]/g,function(c){return "\\u"+("000"+c.charCodeAt(0).toString(16)).slice(-4);})+'"';
      if(Object.prototype.toString.call(a)==="[object Array]")return "["+map(a,encode).join(",")+"]";
      var parts=[], key;
      for(key in a)if(Object.prototype.hasOwnProperty.call(a,key))parts.push(encode(key)+":"+encode(a[key]));
      return "{"+parts.join(",")+"}";
    }
    try {
      var fs=new ActiveXObject("Scripting.FileSystemObject"), input=fs.OpenTextFile(WScript.Arguments(0),1,false,-1);
      var result=calculate(parse(input.ReadAll()));input.Close();
      var out=fs.OpenTextFile(WScript.Arguments(1),2,true,-1);
      out.Write(encode(result));out.Close();
    } catch(e) { WScript.StdErr.WriteLine(e.message || e.description || String(e));WScript.Quit(1); }
  }
}());

