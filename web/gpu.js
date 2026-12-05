// GPU fleet as a dot grid: grey = running, amber = short outage (Windsurance pays), red = long outage (SLA refunds).
(function(){
window.gpuFleet=function(cv,{n=512,gap}={}){
  const ctx=cv.getContext("2d"),still=matchMedia("(prefers-reduced-motion: reduce)").matches;
  let W,H,cols,rows,s,st=new Float32Array(n),kind=new Uint8Array(n);
  function size(){const r=cv.getBoundingClientRect(),d=devicePixelRatio||1;W=r.width;cols=W<520?32:(n>300?64:32);rows=Math.ceil(n/cols);
    s=gap||W/cols;H=rows*s;cv.style.height=H+"px";cv.width=W*d;cv.height=H*d;ctx.setTransform(d,0,0,d,0,0)}
  function hit(){const i=Math.random()*n|0;if(st[i]>0)return;const long=Math.random()<.12;kind[i]=long?2:1;st[i]=long?1:.55+Math.random()*.4}
  for(let k=0;k<14;k++)hit();
  function draw(){ctx.clearRect(0,0,W,H);const r=Math.max(1.6,s*.17);
    for(let i=0;i<n;i++){const x=(i%cols+.5)*s,y=((i/cols|0)+.5)*s,a=st[i];
      ctx.beginPath();ctx.arc(x,y,a>0?r*1.25:r,0,7);
      ctx.fillStyle=a>0?(kind[i]==2?`rgba(229,72,77,${.35+.65*a})`:`rgba(240,163,94,${.35+.65*a})`):"rgba(237,237,237,.16)";ctx.fill()}}
  let last=0;function tick(t){const dt=Math.min(.05,(t-last)/1000||0);last=t;
    for(let i=0;i<n;i++)if(st[i]>0){st[i]-=dt*(kind[i]==2?.12:.45);if(st[i]<0)st[i]=0}
    if(Math.random()<dt*7)hit();draw();if(cv.isConnected)requestAnimationFrame(tick)}
  size();addEventListener("resize",()=>{size();draw()});still?draw():requestAnimationFrame(tick)};
})();
