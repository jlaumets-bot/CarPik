"""Teeb Carpiki prototüübist (carpik.html) site/index.html, mis loeb päris andmeid failist report.js.
Käivita uuesti, kui prototüüp muutub: python tools_patch_site.py <carpik.html> site/index.html"""
import sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
h = src.read_text(encoding="utf-8")

P = []  # (vana, uus)
P.append(("<script>\n", "<script src=\"report.js\" onerror=\"window.REPORT=null\"></script>\n<script>\n", 1))
P.append(("const CARS=build();",
 "const LIVE=!!(window.REPORT&&REPORT.cars&&REPORT.cars.length);\n"
 "const CARS=LIVE?REPORT.cars:build();", 1))
P.append(("function photoOf(c){return PHOTOS[",
          "function photoOf(c){return c.img||PHOTOS[", 1))
# KPI-d päris statistikast; mediaani indeks ei tohi minna üle massiivi
P.append(("const tot=CARS.reduce((s,c)=>s+c.profit,0), med=[...CARS].sort((a,b)=>a.profit-b.profit)[15].profit;",
 "const tot=CARS.reduce((s,c)=>s+c.profit,0), med=([...CARS].sort((a,b)=>a.profit-b.profit)[Math.floor(CARS.length/2)]||{profit:0}).profit;", 1))
P.append(("[T('Listings checked'),'186 412',T('Last 7 nights'),[171,176,169,181,178,183,186]],",
 "[T('Listings checked'),LIVE?fmt(REPORT.stats.listingsChecked||0):'186 412',T('Last 7 nights'),LIVE?two(REPORT.stats.history||[]):[171,176,169,181,178,183,186]],", 1))
P.append(("[T('Cars on list'),String(CARS.length),L(`${hi} high confidence`,`${hi} kõrge kindlusega`),[28,30,26,30,30,29,30]],",
 "[T('Cars on list'),String(CARS.length),L(`${hi} high confidence`,`${hi} kõrge kindlusega`),LIVE?[CARS.length,CARS.length]:[28,30,26,30,30,29,30]],", 1))
P.append(("[T('Total expected profit'),eur(tot),L(`median ${eur(med)} per car`,`mediaan ${eur(med)} auto kohta`),[61,58,66,63,70,68,tot/1000]],",
 "[T('Total expected profit'),eur(tot),L(`median ${eur(med)} per car`,`mediaan ${eur(med)} auto kohta`),LIVE?[tot,tot]:[61,58,66,63,70,68,tot/1000]],", 1))
P.append(("[T('Average margin'),(avgM*100).toFixed(1)+' %',T('after all costs'),[9.8,10.4,9.1,11.2,10.9,11.5,avgM*100]]];",
 "[T('Average margin'),(avgM*100).toFixed(1)+' %',T('after all costs'),LIVE?[avgM,avgM]:[9.8,10.4,9.1,11.2,10.9,11.5,avgM*100]]];", 1))
P.append(("function renderKpis(){", "function two(a){a=a.filter(x=>x!=null);return a.length>1?a:[a[0]||0,a[0]||0]}\nfunction renderKpis(){", 1))
# võrdlusgraafik: päris auto24 hinnad
P.append(("const r2=rng(c.id.length*977+c.sale);const pts=[];\n  for(let i=0;i<Math.min(c.comps,40);i++){pts.push(c.sale*(1+(r2()+r2()+r2()-1.5)*0.12))}",
 "const r2=rng(c.id.length*977+c.sale);let pts=[];\n  if(c.compPrices&&c.compPrices.length){pts=c.compPrices.slice(0,40)}else{for(let i=0;i<Math.min(c.comps,40);i++){pts.push(c.sale*(1+(r2()+r2()+r2()-1.5)*0.12))}}", 1))
# kulujoa: hoidmisaja maks, riskipuhver, käibemaks
P.append(("[T('Car tax, year 1'),c.tax,'cost',T('Estonia, annual')],[T('Prep & inspection'),c.prep,'cost',T('cleaning, check, plates')]];",
 "[c.annualTax!=null?L('Car tax, holding period','Aastamaks, laoaeg'):T('Car tax, year 1'),c.tax,'cost',c.annualTax!=null?L(`Estonia, ${eur(c.annualTax)} a year`,`Eesti, ${eur(c.annualTax)} aastas`):T('Estonia, annual')],[T('Prep & inspection'),c.prep,'cost',T('cleaning, check, plates')]];\n"
 "  if(c.risk)items.push([L('Risk buffer','Riskipuhver'),c.risk,'cost',L('unexpected repairs','ootamatud remondid')]);", 1))
P.append(("h+=`<div class=\"wf-row\"><span class=\"lab\"><b>${T('Expected sale')}</b>${T('auto24 median')}</span>",
 "if(c.vatCost)h+=`<div class=\"wf-row\"><span class=\"lab\"><b>${L('VAT on sale','Käibemaks müügilt')}</b>${c.vat?L('24 % of sale price','24 % müügihinnast'):L('margin scheme, 24/124 of margin','kasuminorm, 24/124 juurdehindlusest')}</span><span class=\"track\"><span class=\"bar cost\" style=\"left:${(c.sale-c.vatCost)/max*100}%;width:${c.vatCost/max*100}%\"></span></span><span class=\"v\">− ${eur(c.vatCost)}</span></div>`;\n"
 "  h+=`<div class=\"wf-row\"><span class=\"lab\"><b>${T('Expected sale')}</b>${T('auto24 median')}</span>", 1))
# auto andmed: puuduvad väärtused, teenindusajalugu, õnnetus, hinnangud
P.append(("<p class=\"sub\">${fmt(c.km)} km · ${T(c.fuel)} · CO₂ ${c.co2} g/km · ${fmt(c.mass)} kg · ${c.seller}</p>",
 "<p class=\"sub\">${fmt(c.km)} km · ${T(c.fuel)}${c.co2?` · CO₂ ${c.co2} g/km`:''}${c.mass?` · ${fmt(c.mass)} kg`:''}${c.seller?` · ${c.seller}`:''}</p>", 1))
P.append(("<li>${T(c.service?'Full service history listed.':'Service history not mentioned in the ad. Ask the seller.')}</li>\n    <li>${T(c.accident?'Listed as accident-free.':'Previous damage mentioned in the ad.')}</li>",
 "<li>${T(c.service?'Full service history listed.':'Service history not mentioned in the ad. Ask the seller.')}</li>\n"
 "    ${c.accident===null||c.accident===undefined?`<li>${L('Accident history not stated. Ask the seller.','Õnnetuste ajalugu pole märgitud. Küsi müüjalt.')}</li>`:`<li>${T(c.accident?'Listed as accident-free.':'Previous damage mentioned in the ad.')}</li>`}\n"
 "    ${c.estimated?`<li>${L('Tax estimated: ','Maks on hinnang: ')}${(c.notes||[]).join('; ')}</li>`:''}\n"
 "    ${c.p25?`<li>${L(`Similar cars on auto24: ${eur(c.p25)} to ${eur(c.p75)} (middle half).`,`Sarnased autod auto24-s: ${eur(c.p25)} kuni ${eur(c.p75)} (keskmine pool).`)}</li>`:''}", 1))
P.append(("if(a.dataset.act==='open')toast(T('Demo data: this listing does not exist.'));",
 "if(a.dataset.act==='open'){const c=CARS.find(x=>x.id===drawer.dataset.id);if(c&&c.url)window.open(c.url,'_blank','noopener');else toast(T('Demo data: this listing does not exist.'))}", 1))
# eksport: päris CSV
P.append(("$('#exportBtn').addEventListener('click',()=>toast(T('Demo only: Excel export is part of the Dealer plan.')));",
 "$('#exportBtn').addEventListener('click',()=>{if(!LIVE)return toast(T('Demo only: Excel export is part of the Dealer plan.'));\n"
 "  const cols=['year','make','model','km','fuel','buy','transport','reg','tax','prep','risk','landed','vatCost','sale','profit','margin','comps','conf','url'];\n"
 "  const q=v=>{v=v==null?'':String(v);return /[\";\\n]/.test(v)?'\"'+v.replace(/\"/g,'\"\"')+'\"':v};\n"
 "  const csv='\\ufeff'+['country;site;city',...cols].join(';')+'\\n'+CARS.map(c=>[c.src.c,c.src.site,c.city,...cols.map(k=>c[k])].map(q).join(';')).join('\\n');\n"
 "  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));a.download='ostunimekiri-'+(REPORT.stats.date||'')+'.csv';a.click()});", 1))
# päis ja jalus
P.append(("<p>Ready at 06:42 · home market Estonia · compared against auto24.ee · <span id=\"savedCount\">",
 "<p><span id=\"readyAt\">Ready at 06:42 · home market Estonia · compared against auto24.ee ·</span> <span id=\"savedCount\">", 1))
P.append(("<span>Sample data. Prices, taxes and listings are made up.</span>", "<span id=\"liveFoot\">Sample data. Prices, taxes and listings are made up.</span>", 1))
P.append(("#dashDate,#exProfit", "#dashDate,#readyAt,#liveFoot,#exProfit", 1))
P.append(("function renderDate(){$('#dashDate').textContent=new Intl.DateTimeFormat(L('en-GB','et-EE'),{weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(new Date())}",
 "function renderDate(){const d=LIVE?new Date(REPORT.generated):new Date();$('#dashDate').textContent=new Intl.DateTimeFormat(L('en-GB','et-EE'),{weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(d);\n"
 "  if(LIVE){const t=new Intl.DateTimeFormat(L('en-GB','et-EE'),{hour:'2-digit',minute:'2-digit'}).format(d);$('#readyAt').textContent=L(`Ready at ${t} · home market Estonia · compared against auto24.ee ·`,`Valmis kell ${t} · koduturg Eesti · võrdlus auto24.ee hindadega ·`);document.querySelectorAll('.proto').forEach(e=>e.remove());\n"
 "  $('#liveFoot').textContent=L(`Real listings. Taxes from Estonian law, costs from your settings. ${REPORT.stats.candidates||0} cars compared with ${REPORT.stats.homeListings||0} auto24 listings.`,`Päris kuulutused. Maksud Eesti seaduse järgi, kulud sinu seadetest. ${REPORT.stats.candidates||0} autot võrreldi ${REPORT.stats.homeListings||0} auto24 kuulutusega.`)}}", 1))
P.append(("<li>${L(`${eur(c.sale-c.buy)} below the auto24 median before costs.`,`${eur(c.sale-c.buy)} alla auto24 mediaani, enne kulusid.`)}</li>",
 "<li>${L(`${eur(c.sale-(c.buyGross||c.buy))} below the auto24 median before costs.`,`${eur(c.sale-(c.buyGross||c.buy))} alla auto24 mediaani, enne kulusid.`)}</li>", 1))
P.append(("const demo=location.hash==='#demo';", "const demo=location.hash==='#demo'||(LIVE&&location.hash!=='#home');", 1))

for old, new, n in P:
    c = h.count(old)
    if c != n:
        sys.exit(f"Paika ei leitud ({c}x): {old[:80]}")
    h = h.replace(old, new)
dst.write_text(h, encoding="utf-8")
print("ok", len(P), "muudatust")
