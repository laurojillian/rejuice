let c,W,H,margin,cfg
const mint='#58ecc8',orange='#ffb064',white='#f2f7fc',ice='#a7bcd1',dim='#869fb6',navy='#0a111c',panel='#132131',rule='#2b4154',blue='#89bffd'
function rect(x,y,w,h,fill,rad=0){c.beginPath();c.roundRect(x,y,w,h,rad);c.fillStyle=fill;c.fill()}
function line(x,y,x2,y2,color=rule,width=1){c.beginPath();c.moveTo(x,y);c.lineTo(x2,y2);c.strokeStyle=color;c.lineWidth=width;c.stroke()}
function text(t,x,y,size,color=white,weight=600,align='left',sp=0,maxWidth=Infinity){
 c.font=weight+' '+size+'px "Segoe UI", Arial, sans-serif';c.textAlign=align;c.textBaseline='middle';c.fillStyle=color;c.letterSpacing=sp+'px'
 const length=c.measureText(t).width
 if(!length)return
 c.fillText(t,x,y,Math.min(length+1,maxWidth));c.letterSpacing='0px'
}
function label(t,x,y,color=ice,size=20,align='left'){text(t,x,y,size,color,700,align,2.1)}
function circle(x,y,r,color,w){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.strokeStyle=color;c.lineWidth=w;c.stroke()}
function arrow(x,y,len,col=dim,w=3){line(x,y,x+len,y,col,w);line(x+len-10,y-10,x+len,y,col,w);line(x+len-10,y+10,x+len,y,col,w)}
function background(heading){
 const g=c.createLinearGradient(0,0,W,H);g.addColorStop(0,'#112334');g.addColorStop(.52,'#0c1724');g.addColorStop(1,'#0b1420')
 rect(0,0,W,H,g);rect(0,0,W,7,mint)
 c.save()
 const glow=c.createRadialGradient(W-155,95,0,W-155,95,460);glow.addColorStop(0,'#17424788');glow.addColorStop(1,'#17354600');rect(0,7,W,460,glow)
 for(let i=0;i<34;i++){
  c.beginPath()
  for(let j=0;j<=140;j++){
   let t=j/140*Math.PI*2,r=64+i*12+Math.sin(4*t+i*.066)*23+Math.sin(6*t+.38)*8
   let x=W-95+Math.cos(t)*r*1.52,y=3+Math.sin(t)*r*.82
   if(!j)c.moveTo(x,y);else c.lineTo(x,y)
  }
  c.strokeStyle='rgba(99,202,199,.105)';c.lineWidth=1.6;c.stroke()
 }
 c.restore()
 const m=margin
 if(cfg.brand){
  if(cfg.mark)stamp(cfg.mark,m+77,55,155,60)
  else stamp($('brand'),m+78,55,158,48)
  line(m+183,38,m+183,72,'#536e82',2)
 }
 const x=m+(cfg.brand?209:0)
 if(cfg.watermark)fit(cfg.watermark,x,55,24,ice,650,W-m-x-(cfg.p?420:570))
 else label('THE DIVISION 2',x,55,ice,21)
 fit(heading,W-m,55,22,mint,700,cfg.p?382:525,'right')
 line(m,97,W-m,97,rule,2)
}

function stamp(pic,x,y,w,h){
 const sw=pic.naturalWidth||pic.width,sh=pic.naturalHeight||pic.height
 const scale=Math.min(w/sw,h/sh),pw=sw*scale,ph=sh*scale
 c.drawImage(pic,x-pw/2,y-ph/2,pw,ph)
}
// Game sprites encode coverage in red or RGB on black. Artwork can have real alpha.
// Keep the original illustration separate and cache one white mask per source.
function cardArt(pic){
 const w=pic.naturalWidth,h=pic.naturalHeight,mask=document.createElement('canvas')
 mask.width=w;mask.height=h
 const g=mask.getContext('2d')
 g.drawImage(pic,0,0)
 const frame=g.getImageData(0,0,w,h),pixels=frame.data
 let transparent=false,black=0,peak=0
 const colors=new Set()
 for(let i=0;i<pixels.length;i+=4){
  const level=Math.max(pixels[i],pixels[i+1],pixels[i+2])
  if(pixels[i+3]<8){transparent=true;continue}
  if(level<12)black++
  if(pixels[i+3]>64){
   peak=Math.max(peak,level)
   if(colors.size<64)colors.add((pixels[i]>>4)*256+(pixels[i+1]>>4)*16+(pixels[i+2]>>4))
  }
 }
 const artwork=colors.size>=64&&(transparent||black<w*h*.25)
 let left=w,top=h,right=-1,bottom=-1
 for(let i=0;i<pixels.length;i+=4){
  const level=Math.max(pixels[i],pixels[i+1],pixels[i+2])/Math.max(1,peak)
  const coverage=artwork ? .24+.76*Math.sqrt(level) : transparent ? 1 : level
  pixels[i]=pixels[i+1]=pixels[i+2]=255
  pixels[i+3]*=coverage
  if(pixels[i+3]<24)continue
  const x=(i/4)%w,y=Math.floor(i/4/w)
  left=Math.min(x,left);right=Math.max(x,right);top=Math.min(y,top);bottom=Math.max(y,bottom)
 }
 if(right<left)return null
 const icon=document.createElement('canvas')
 icon.width=right-left+1;icon.height=bottom-top+1
 icon.getContext('2d').putImageData(frame,-left,-top)
 return {icon,illustration:artwork?pic:icon}
}
const trimTo=(str,n)=>str.length<=n?str:str.slice(0,n-1).trimEnd()+'…'
function fit(t,x,y,size,color,weight,width,align='left'){
 t=safe(t)
 c.font=weight+' '+size+'px "Segoe UI", Arial, sans-serif'
 const shrink=Math.min(1,width/Math.max(1,c.measureText(t).width))
 if(shrink<.72)t=trimTo(t,Math.max(4,Math.floor(t.length*shrink/.72)))
 text(t,x,y,size,color,weight,align,0,width)
}
function wrap(t,x,y,width,sz,limit,color=white,weight=600){
 const words=safe(t).split(' ')
 let rows=[],part=''
 c.font=weight+' '+sz+'px "Segoe UI", Arial, sans-serif'
 for(const w of words){
  if(part&&c.measureText(part+' '+w).width>width){rows.push(part);part=''}
  part+=(part?' ':'')+w
 }
 if(part)rows.push(part)
 rows.slice(0,limit).forEach((s,i)=>fit(s+(i===limit-1&&rows.length>limit?'…':''),x,y+i*sz*1.26,sz,color,weight,width))
}
function badge(x,y,w,h,txt,col,sz=23){
 rect(x,y,w,h,col+'19',8);fit(txt,x+w/2,y+h/2-1,sz,col,700,w-14,'center')
}
function foot(page){
 const m=margin,y=H-47
 line(m,H-87,W-m,H-87,rule,2)
 const [first,second]=data.labels
 fit(first+'    →    '+second,m,y,23,white,650,W-2*m-(cfg.p?308:430))
 const tag=(page.total>1?page.no+' / '+page.total+'     ':'')+(page.pp?'pp = percentage points':'Export comparison')
 fit(tag,W-m,y,21,ice,500,cfg.p?295:410,'right')
}
function renderIcon(e,x,y,r){
 const pic=cfg.images[e.icon]
 if(pic)stamp(pic.icon,x,y,r*2,r*2)
 else{
  c.save();c.translate(x,y);c.rotate(Math.PI/4);rect(-r*.57,-r*.57,r*1.14,r*1.14,'#294559',8);c.restore()
  text((e.family||e.category).split(' ').map(s=>s[0]).join('').slice(0,2).toUpperCase(),x,y,Math.round(r*.70),white,700,'center')
 }
}
function groupName(e){
 if(e.trigger)return 'Exotic talent'
 if(e.family==='Weapon'&&e.category!=='Weapon')return e.category+' · Weapon'
 return e.category
}
function subline(e){
 if(e.trigger)return 'Exotic gloves   /   On reload'
 if(e.family==='Schematic')return [e.layout&&'Layout · '+e.layout,e.expertise&&'Expertise '+e.expertise].filter(Boolean).join('     /     ')||'Prototype schematic'
 if(e.family==='Weapon')return e.category+'   /   '+status(e)
 if(e.family==='Cosmetic')return e.status==='B only'?'New appearance':'Appearance   /   '+e.status
 if(e.family==='Gear set')return e.links?.length?'Linked talent   /   '+e.links[0].name:e.status
 return e.origins?.[0]||e.status
}
function deltaColor(row){return row.delta.startsWith('−')?orange:row.delta.startsWith('+')?mint:blue}
function detailCard(page){
 const {e,rows}=page.list[0],p=cfg.p,m=margin,show=cfg.icons,impact=cfg.impact
 background(trimTo(groupName(e).toUpperCase(),p?23:34))
 const x=show?m+(p?184:204):m,iy=p?231:213
 if(show){
  const cx=m+(p?72:80)
  circle(cx,iy,74,'#456075',2);circle(cx,iy,84,'#30495e',1)
  for(let j=0;j<40;j++){const t=j*Math.PI/20
   line(cx+Math.cos(t)*81,iy+Math.sin(t)*81,cx+Math.cos(t)*(j%5===0?91:85),iy+Math.sin(t)*(j%5===0?91:85),j%5===0?orange:'#59778a',2)}
  renderIcon(e,cx,iy,60)
 }
 const width=W-m-x-(p?0:514)
 fit((e.caption||e.family||e.category).toUpperCase(),x,iy-(p?65:54),p?24:23,orange,700,width)
 fit(e.name,x,iy+5,p?83:84,white,700,width)
 fit(subline(e),x,iy+(p?77:65),p?28:25,ice,500,width)
 if(!p){
  let x0=W-m-474
  const title=rows.some(v=>v.ratio)?'BALANCE CHANGE':e.status==='B only'?'NEW DEFINITION':e.status==='A only'?'EARLIER EXPORT':'DEFINITION CHANGE'
  label(title,x0,iy-27,ice,19)
  fit(e.trigger&&rows[0]?.kind==='rate'&&rows[0].diff>0?'More damage per stack':e.kind,x0,iy+13,32,mint,700,460)
  const detail=e.status==='Linked changes'?'Via linked definition':e.status==='B only'?'In '+cfg.second:e.status==='A only'?'In '+cfg.first:e.status
  fit(e.trigger&&rows[1]?.kind==='cap'&&rows[1].diff<0?'Lower stack cap':detail,x0,iy+53,30,orange,650,460)
 }
 const count=rows.length
 const cardW=p||count===1?W-2*m:(W-2*m-24)/2
 const start=p?369:338,cardH=p?((impact?604:760)-(count-1)*20)/count:(impact?278:393)
 rows.forEach((v,i)=>{
  const x0=m+(p?0:i*(cardW+24)),y=start+(p?i*(cardH+20):0),left=x0+33,col=deltaColor(v)
  rect(x0,y,cardW,cardH,panel,15);rect(x0,y+23,5,39,col,3)
  if(v.presence&&['A only','B only'].includes(e.status)){
   const illustration=show&&cfg.images[e.icon]?.illustration
   const mx=illustration&&!p?x0+404:left,available=x0+cardW-mx-32
   if(illustration)stamp(illustration,p?W/2:x0+205,y+cardH*(p?.30:.50),p?550:340,p?cardH*.53:cardH-34)
   const top=y+cardH*(p&&illustration?.635:.21)
   label(e.status==='B only'?'FIRST IN THIS PAIR':'LAST IN THIS PAIR',mx,top,mint,21)
   fit(e.status==='B only'?data.labels[1]:data.labels[0],mx,top+64,46,white,700,available)
   const detail=e.origins?.length?'Source · '+e.origins.join(' / '):e.family==='Cosmetic'?'Appearance · '+e.category:e.caption||e.category
   wrap(detail,mx,top+128,available,29,2,ice)
   return
  }
  const title=v.label+(v.mode==='PvP'?' · PvP':'')+(v.via?' · '+v.via:'')
  fit(title,left,y+44,p?36:31,white,650,cardW-230)
  badge(x0+cardW-183,y+20,154,50,v.delta,col,p?29:26)
  const cell=(cardW-114)/2,step=cell+48,base=y+cardH*.39
  const av=v.a,bv=v.b,ratio=v.ratio
  for(let j=0;j<2;j++){
   const cx=left+j*step,cl=j?col:ice
   fit((j?cfg.second:cfg.first).toUpperCase(),cx,base,p?24:21,cl,700,cell-16)
   const value=j?bv:av
   if(value.length>14)wrap(value,cx,y+cardH*.58,cell-(j?0:82),p?32:29,p&&count===1?5:2,j?white:ice)
   else fit(value,cx,y+cardH*.645,p?84:74,j?white:'#c5d4e3',700,cell-(j?0:85))
   if(ratio){
    rect(cx,y+cardH-37,cell,11,'#293c4f',5)
    rect(cx,y+cardH-37,cell*ratio[j],11,j?col:'#849eb8',5)
   }
  }
  arrow(left+cell-54,y+cardH*.65,57,dim,4)
 })
 if(impact){
  const y=p?1002:646
  label('PLAYER IMPACT',m,y+20,mint,p?24:20)
  const msg=impactText(e)
  const extra=stableText(e)
  wrap(msg,m,y+(p?82:65),W-m*2,p?35:30,extra?2:(p?4:3))
  if(extra)fit(extra,m,y+(p?199:143),p?29:24,ice,500,W-2*m)
 }else fit(e.status,m,H-130,24,ice,600,W-2*m)
 foot(page)
}
function roundupCard(page){
 const m=margin,p=cfg.p,show=cfg.icons,impact=cfg.impact
 background('CHANGE SUMMARY')
 const n=page.list.length,fields=page.list.reduce((a,b)=>a+b.rows.length,0)
 fit(cfg.title||'Balance changes',m,p?181:168,p?76:69,white,700,p?W-2*m:1000)
 if(!p)text(n+' '+(n===1?'entry':'entries')+'   /   '+fields+' '+(fields===1?'field':'fields'),W-m,177,29,ice,600,'right')
 const start=p?282:256,gap=p?12:10,extra=p?65:48
 const height=Math.min(p?310:200,((p?(impact?1048:1235):(impact?726:793))-start-gap*(n-1)-extra*(fields-n))/n)
 const labelx=m+(show?(p?131:132):28),colA=p?570:885,colB=p?753:1143,end=p?945:1412
 for(const [x,s] of [[labelx,'DEFINITION'],[colA,cfg.first.toUpperCase()],[colB,cfg.second.toUpperCase()],[end,'CHANGE']])fit(s,x,start-31,p?21:20,x===colB?mint:ice,700,p?166:228,x===labelx?'left':'center')
 let y=start
 for(const {e,rows} of page.list){
  const h=height+extra*(rows.length-1)
  rect(m,y,W-m*2,h,panel,12)
  // Landscape values sit beside the name. Portrait values start below it.
  const center=y+(p?(height-65)/2:h/2)
  const width=p?W-m-labelx-25:m+430-labelx
  const caption=e.caption||groupName(e),titleSize=p?36:35,captionSize=p?25:23
  const spacing=Math.min(39,height*.41)
  c.textBaseline='middle'
  c.font='700 '+titleSize+'px "Segoe UI", Arial, sans-serif'
  const above=c.measureText(safe(e.name)).actualBoundingBoxAscent
  c.font='500 '+captionSize+'px "Segoe UI", Arial, sans-serif'
  const below=c.measureText(safe(caption)).actualBoundingBoxDescent
  const titleY=center-(spacing+below-above)/2
  if(show)renderIcon(e,m+66,center,p?45:39)
  fit(e.name,labelx,titleY,titleSize,white,700,width)
  fit(caption,labelx,titleY+spacing,captionSize,ice,500,width)
  rows.forEach((v,j)=>{
   const vy=p?(y+height-37+j*extra):(y+h/2+(j-(rows.length-1)/2)*(extra+12))
   const t=v.label+(v.mode==='PvP'?' · PvP':'')
   fit(t,p?labelx:m+455,vy,p?24:25,'#c9d8e6',550,p?colA-labelx-94:306)
   fit(v.a,colA,vy,p?37:38,ice,600,p?139:184,'center')
   if(!p)arrow(colA+102,vy,45,dim)
   fit(v.b,colB,vy,42,white,700,p?155:212,'center')
   badge(end-(p?69:84),vy-26,p?138:168,52,v.delta,deltaColor(v),p?27:29)
  })
  y+=h+gap
 }
 if(impact){
  const example=page.list.find(o=>o.rows.some(v=>v.kind==='radius'))||page.list[0]
  const msg=example.e.name+' · '+impactText(example.e)
  if(p){
   label('PLAYER IMPACT',m,1096,mint,22)
   wrap(msg,m,1149,W-m*2,30,3)
  }else{
   label('PLAYER IMPACT',m,768,mint,19)
   c.font='600 25px Segoe UI, sans-serif';wrap(msg,m+231,c.measureText(msg).width<W-m*2-231?768:752,W-m*2-231,25,2)
  }
 }
 foot(page)
}
function draw(target,page,options){
 cfg=options
 W=cfg.p?1080:1600;H=cfg.p?1350:900;margin=cfg.p?48:64
 target.width=options.width;target.height=options.height
 c=target.getContext('2d',{alpha:false})
 c.scale(target.width/W,target.height/H)
 if(options.summary)roundupCard(page);else detailCard(page)

}
