const $ = id => document.getElementById(id);
let EDGE={stocks:[],removed:[],latest:null,setups:{same_range:[],inside_candles:[],ema21_support:[]},weekly:{same_range:[],inside_candles:[],ema10_support:[]},setupMeta:null};
const edgeEsc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const edgeTradingViewUrl=(symbol,interval="1D")=>`https://www.tradingview.com/chart/?symbol=${encodeURIComponent("NSE:"+String(symbol??"").trim())}&interval=${interval}`;
const edgeNum=(v,d=2)=>v==null?"—":Number(v).toLocaleString("en-IN",{minimumFractionDigits:d,maximumFractionDigits:d});
function edgeStockRows(rows,kind,interval="1D"){
 const cols={same_range:4,inside_candles:4,ema21_support:6,ema10_support:6}[kind];
 if(!rows?.length)return `<tr><td colspan="${cols}">No stocks currently match this setup.</td></tr>`;
 return rows.map(x=>{
  const d=x.details||{},a=d.same_range||{},b=d.inside_candles||{},c=d.ema21_support||d.ema10_support||{};
  const common=`<td><a class="edge-symbol-link" href="${edgeTradingViewUrl(x.symbol,interval)}" target="_blank" rel="noopener noreferrer">${edgeEsc(x.symbol)}</a></td><td>${edgeEsc(x.name)}</td><td>${edgeNum(x.close)}</td><td>${edgeEsc(x.market_cap_category||"—")}</td>`;
  if(kind==="same_range"||kind==="inside_candles")return `<tr>${common}</tr>`;
  return `<tr>${common}<td>${edgeNum(c.ema21??c.ema10)}</td><td>${c.low_distance_pct==null?"—":edgeNum(c.low_distance_pct)+"%"}</td></tr>`;
 }).join("");
}
let EDGE_ACTIVE_TAB="all";
let EDGE_SUBTAB={daily:"tightness",weekly:"tightness"};
function renderEdge(){
 const stocks=EDGE.stocks||[],removed=EDGE.removed||[],latest=EDGE.latest;
 $("edge-meta").textContent=latest?`Earnings Surprise Acceleration · Last scan ${new Date(latest.scanned_at).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})} IST`:`Earnings Surprise Acceleration · No scan has been saved yet`;
 const countByCap={
  "Small Cap":stocks.filter(x=>x.market_cap_category==="Small Cap").length,
  "Mid Cap":stocks.filter(x=>x.market_cap_category==="Mid Cap").length,
  "Large Cap":stocks.filter(x=>x.market_cap_category==="Large Cap").length
 };
 const metricSet=EDGE_ACTIVE_TAB==="weekly"?{
  same:(EDGE.weekly.same_range||[]).length,
  inside:(EDGE.weekly.inside_candles||[]).length,
  ema:(EDGE.weekly.ema10_support||[]).length,
  emaLabel:"10 EMA Support",
  emaDesc:"Weekly support setup"
}:{
  same:(EDGE.setups.same_range||[]).length,
  inside:(EDGE.setups.inside_candles||[]).length,
  ema:(EDGE.setups.ema21_support||[]).length,
  emaLabel:"21 EMA Support",
  emaDesc:"Daily support setup"
};
 const cards=EDGE_ACTIVE_TAB==="all"?[
  ["All Edge Stocks",stocks.length,"Latest saved snapshot"],
  ["Small Cap",countByCap["Small Cap"],"₹1,000–30,000 Cr"],
  ["Mid Cap",countByCap["Mid Cap"],"₹30,000–60,000 Cr"],
  ["Large Cap",countByCap["Large Cap"],"₹60,000–2,00,000 Cr"]
 ]:[
  ["All Edge Stocks",stocks.length,"Latest saved snapshot"],
  ["Same Range",metricSet.same,"Candle Tightness · Type 1"],
  ["Inside Candles",metricSet.inside,"Candle Tightness · Type 2"],
  [metricSet.emaLabel,metricSet.ema,metricSet.emaDesc]
 ];
 $("edge-cards").innerHTML=cards.map(x=>`<div class="c"><div class="k">${x[0]}</div><div class="v">${x[1]}</div><div class="d">${x[2]}</div></div>`).join("");
 document.querySelectorAll("[data-edge-tab]").forEach(btn=>{
  const active=btn.dataset.edgeTab===EDGE_ACTIVE_TAB;
  btn.classList.toggle("active",active);btn.setAttribute("aria-selected",String(active));
 });
 document.querySelectorAll(".edge-panel").forEach(panel=>panel.hidden=panel.id!==`edge-panel-${EDGE_ACTIVE_TAB}`);
 const activeSubtab=EDGE_SUBTAB[EDGE_ACTIVE_TAB]||"tightness";
 document.querySelectorAll(`[data-edge-subtab-scope="${EDGE_ACTIVE_TAB}"]`).forEach(btn=>{
  const active=btn.dataset.edgeSubtab===activeSubtab;
  btn.classList.toggle("active",active);btn.setAttribute("aria-selected",String(active));
 });
 const tightPanel=$("edge-"+EDGE_ACTIVE_TAB+"-tightness"),emaPanel=$("edge-"+EDGE_ACTIVE_TAB+"-ema");
 if(tightPanel)tightPanel.hidden=activeSubtab!=="tightness";
 if(emaPanel)emaPanel.hidden=activeSubtab!=="ema";
 const filterRows=(rows,q,f)=>(rows||[]).filter(x=>(f==="all"||x.market_cap_category===f)&&(!q||String(x.symbol).toLowerCase().includes(q)||String(x.name).toLowerCase().includes(q)));
 const q=($("edge-search")?.value||"").trim().toLowerCase(),f=$("edge-filter")?.value||"all";
 const shown=filterRows(stocks,q,f);
 $("edge-tbody").innerHTML=shown.length?shown.map(x=>`<tr><td><a class="edge-symbol-link" href="${edgeTradingViewUrl(x.symbol)}" target="_blank" rel="noopener noreferrer" title="Open ${edgeEsc(x.symbol)} on TradingView">${edgeEsc(x.symbol)}</a></td><td>${edgeEsc(x.name)}</td><td>${edgeNum(x.close)}</td><td class="${Number(x.change_pct)>0?"up":Number(x.change_pct)<0?"dn":""}">${x.change_pct==null?"—":edgeNum(x.change_pct)+"%"}</td><td>${x.volume==null?"—":Number(x.volume).toLocaleString("en-IN")}</td><td>${edgeEsc(x.market_cap_category||"—")}</td></tr>`).join(""):`<tr><td colspan="6">${stocks.length?"No stocks match the selected filter.":"No saved scan results found in data/edge_stocks.json."}</td></tr>`;
 const dailyQ=($("edge-daily-search")?.value||"").trim().toLowerCase(),dailyF=$("edge-daily-filter")?.value||"all";
 const setupFilters=["same_range","inside_candles","ema21_support"];
 for(const kind of setupFilters){
  const rows=filterRows(EDGE.setups[kind],dailyQ,dailyF);
  const slug={same_range:"same-range",inside_candles:"inside-candles",ema21_support:"ema21-support"}[kind];
  $("edge-"+slug).innerHTML=edgeStockRows(rows,kind);
  $("edge-count-"+slug).textContent=`${rows.length} stocks`;
 }
 const weeklyQ=($("edge-weekly-search")?.value||"").trim().toLowerCase(),weeklyF=$("edge-weekly-filter")?.value||"all";
 const weeklyKinds=["same_range","inside_candles","ema10_support"];
 for(const kind of weeklyKinds){
  const rows=filterRows(EDGE.weekly?.[kind]||[],weeklyQ,weeklyF);
  const slug=kind==="same_range"?"same-range":kind==="inside_candles"?"inside-candles":"ema10-support";
  const weeklyColspan=kind==="ema10_support"?6:4;
  $("edge-weekly-"+slug).innerHTML=!EDGE.weeklyAvailable
   ? `<tr><td colspan="${weeklyColspan}">No weekly OHLC candles were loaded for this scan. Check the weekly data warnings in the status line and terminal output.</td></tr>`
   : rows.length?edgeStockRows(rows,kind,"1W"):`<tr><td colspan="${weeklyColspan}">No stocks match this weekly setup among ${EDGE.weeklySymbolsWithData} stocks with weekly data.</td></tr>`;
  $("edge-count-weekly-"+slug).textContent=EDGE.weeklyAvailable?`${rows.length} stocks`:"Not scanned";
 }
 $("edge-removed").innerHTML=removed.length?removed.map(x=>`<tr><td><b>${edgeEsc(x.symbol)}</b></td><td>${edgeEsc(x.name)}</td><td>${edgeNum(x.close)}</td></tr>`).join(""):`<tr><td colspan="3">No removed stocks in the latest comparison.</td></tr>`;
 $("edge-foot").textContent=latest?`${stocks.length} Edge Stock(s) · Last scan: ${new Date(latest.scanned_at).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})} IST. Daily and weekly setup matches use completed candles only.`:"Scan results are informational and are not buy/sell recommendations.";
}

async function loadEdge(){
 const status=$("edge-status");status.textContent="Loading Edge Stocks and setup results…";
 try{
  const [edgeResponse,setupResponse]=await Promise.all([
   fetch("data/edge_stocks.json?ts="+Date.now(),{cache:"no-store"}),
   fetch("data/edge_setups.json?ts="+Date.now(),{cache:"no-store"}).catch(()=>null)
  ]);
  if(!edgeResponse.ok)throw new Error(`Could not load data/edge_stocks.json (HTTP ${edgeResponse.status}).`);
  const j=await edgeResponse.json();let setupData=null;
  if(setupResponse?.ok)setupData=await setupResponse.json();
  const weeklyMeta=setupData?.weekly||{};
  const weeklySetupArrays=weeklyMeta.setups||{};
  const inferredWeeklyCount=Object.values(weeklyMeta.candle_date_counts||{}).reduce((total,value)=>total+Number(value||0),0);
  const weeklySymbolsWithData=Number(weeklyMeta.symbols_with_data??inferredWeeklyCount);
  const weeklyAvailable=weeklySymbolsWithData>0 || Object.values(weeklySetupArrays).some(rows=>Array.isArray(rows)&&rows.length>0);
  EDGE={stocks:(j.stocks||[]).map(x=>({...x})),removed:j.removed_from_scan||[],latest:j.scanned_at?{scanned_at:j.scanned_at}:null,
   setups:setupData?.setups||{same_range:[],inside_candles:[],ema21_support:[]},weekly:weeklySetupArrays,weeklyAvailable,weeklySymbolsWithData,setupMeta:setupData};
  renderEdge();
  const weeklyWarningCount=(weeklyMeta.data_warnings||[]).length;
  const latestRunAt=setupData?.generated_at||j.scanned_at;
  status.textContent=latestRunAt?`Latest run: ${new Date(latestRunAt).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})} IST`:"Latest run: unavailable";
 }catch(e){
  status.textContent="Could not load local EDGE data: "+e.message;
  $("edge-tbody").innerHTML=`<tr><td colspan="6">${edgeEsc(e.message)}</td></tr>`;
 }
}

$("edge-run").onclick=()=>window.open("https://chartink.com/screener/earnings-surprise-acceleration-4","_blank","noopener,noreferrer");
$("edge-reload").onclick=loadEdge;
$("edge-search").oninput=renderEdge;
$("edge-filter").onchange=renderEdge;
["edge-daily-search","edge-daily-filter","edge-weekly-search","edge-weekly-filter"].forEach(id=>{
 const el=$(id);if(el)el.addEventListener(id.includes("search")?"input":"change",renderEdge);
});
document.querySelectorAll("[data-edge-tab]").forEach(btn=>btn.addEventListener("click",()=>{
 EDGE_ACTIVE_TAB=btn.dataset.edgeTab;renderEdge();
}));
document.querySelectorAll("[data-edge-subtab]").forEach(btn=>btn.addEventListener("click",()=>{
 EDGE_SUBTAB[btn.dataset.edgeSubtabScope]=btn.dataset.edgeSubtab;renderEdge();
}));

loadEdge();
