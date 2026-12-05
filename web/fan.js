// Shared Timestral fan chart: history, q10–q90 band, q50, a "today" marker and direct end labels.
(function(){
const C={txt:"#ededed",mut:"#a1a1a6",dim:"#85858b",grid:"rgba(237,237,237,.05)",hist:"#c8c8cc",acc:"#f0a35e",band:"rgba(240,163,94,.13)",edge:"rgba(240,163,94,.45)"};
const money=v=>"$"+(+v).toFixed(2);
const today={id:"today",beforeDatasetsDraw(c,_,o){const i=o.index;if(i==null)return;const {ctx,chartArea:a,scales:{x}}=c,px=x.getPixelForValue(i);
  ctx.save();ctx.fillStyle="rgba(255,255,255,.022)";ctx.fillRect(px,a.top,a.right-px,a.bottom-a.top);
  ctx.strokeStyle="rgba(255,255,255,.18)";ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(px,a.top);ctx.lineTo(px,a.bottom);ctx.stroke();
  ctx.setLineDash([]);ctx.font="500 11px Geist,system-ui,sans-serif";ctx.fillStyle=C.mut;ctx.textAlign="left";
  ctx.fillText("Today",px+6,a.top+12);ctx.fillStyle=C.dim;ctx.fillText("Forecast",px+6,a.top+26);ctx.restore()}};
const ends={id:"ends",afterDatasetsDraw(c){const {ctx,chartArea:a}=c;ctx.save();ctx.font="500 11px 'Geist Mono',ui-monospace,monospace";ctx.textAlign="left";ctx.textBaseline="middle";
  const ys=[];c.data.datasets.forEach((d,k)=>{if(!d.endLabel)return;const m=c.getDatasetMeta(k);let j=d.data.length-1;while(j>=0&&d.data[j]==null)j--;if(j<0)return;
    const p=m.data[j];let y=p.y;ys.forEach(q=>{if(Math.abs(q-y)<13)y=q+(y>=q?13:-13)});ys.push(y);
    ctx.fillStyle=d.endColor||d.borderColor;ctx.fillText(d.endLabel+" "+money(d.data[j]),a.right+8,y)});ctx.restore()}};
window.fanChart=function(el,{labels,history,q10,q50,q90,compact}){
  const H=history.length,n=q50.length,pad=Array(H-1).fill(null),last=history[H-1];
  const fwd=a=>[...pad,last,...a];
  return new Chart(el,{type:"line",plugins:[today,ends],data:{labels,datasets:[
    {label:"Spot price",data:[...history,...Array(n).fill(null)],borderColor:C.hist,borderWidth:1.6,pointRadius:0,tension:.25,endLabel:null},
    {label:"High case (q90)",data:fwd(q90),borderColor:C.edge,backgroundColor:C.band,borderWidth:1,pointRadius:0,fill:"+1",tension:.3,endLabel:"q90",endColor:C.mut},
    {label:"Low case (q10)",data:fwd(q10),borderColor:C.edge,borderWidth:1,pointRadius:0,tension:.3,endLabel:"q10",endColor:C.mut},
    {label:"Timestral median (q50)",data:fwd(q50),borderColor:C.acc,borderWidth:2.2,pointRadius:0,tension:.3,endLabel:"q50",endColor:C.acc}]},
    options:{spanGaps:true,responsive:true,maintainAspectRatio:false,animation:false,layout:{padding:{right:compact?64:76,top:4}},
      interaction:{mode:"index",intersect:false},
      plugins:{today:{index:H-1},legend:{display:false},
        tooltip:{backgroundColor:"#0f0f10",borderColor:"rgba(237,237,237,.14)",titleFont:{family:"Geist Mono",size:11},bodyFont:{family:"Geist Mono",size:12},borderWidth:1,titleColor:C.txt,bodyColor:C.mut,padding:10,boxPadding:4,usePointStyle:true,
          filter:t=>t.raw!=null&&!(t.dataIndex==H-1&&t.datasetIndex>0),callbacks:{label:t=>" "+t.dataset.label+"  "+money(t.raw)}}},
      scales:{x:{grid:{display:false},border:{color:"rgba(237,237,237,.12)"},ticks:{color:C.dim,maxTicksLimit:compact?4:7,maxRotation:0,font:{family:"Geist Mono",size:11}}},
        y:{grid:{color:C.grid},border:{display:false},ticks:{color:C.dim,maxTicksLimit:5,font:{family:"Geist Mono",size:11},callback:v=>"$"+(+v).toFixed(2)}}}}})};
})();
