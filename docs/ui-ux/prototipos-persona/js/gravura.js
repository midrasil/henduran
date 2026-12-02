/* Uma matriz de impressão por período. O relevo e a arquitetura ficam imóveis;
   só as camadas do céu e os vaga-lumes recebem os passos de 100 ms. */
const estampa=(()=>{
  const svg=document.querySelector('#gravura');
  // céu, disco, montanhas, tinta, estrelas (densidade), nuvens, aves, luzes, vaga-lumes, astro
  const periodos={
    madrugada:['#494866','#ddd8d3','#73728a','#232133',1.2,0,0,1,0,[315,178]],
    amanhecer:['#cd8c88','#ffe2af','#a06374','#3c283b',.3,1,0,1,0,[315,324]],
    manha:['#adcac0','#ffedb7','#728f85','#233d3e',0,1,1,0,0,[305,144]],
    tarde:['#d5bc92','#fff0bb','#9a857a','#383441',0,1,1,0,0,[602,173]],
    entardecer:['#c16c66','#f8d599','#935565','#322535',.25,1,0,1,1,[401,305]],
    noite:['#36314b','#ece3c5','#514960','#211f31',2.2,0,0,1,1,[590,161]]};
  let vivos=[],timer,passo=0,repouso=false;
  const repetir=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
  const path=(d,fill,attrs='')=>`<path d="${d}" fill="${fill}" ${attrs}/>`;
  const linha=(d,cor,w=1)=>path(d,'none',`stroke="${cor}" stroke-width="${w}"`);
  function montar(id){
    const [ceu,sol,monte,tinta,estrelas,nuvens,aves,luz,moscas,[cx,cy]]=periodos[id];
    const lua=id==='madrugada'||id==='noite';let seed=1729;
    const r=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
    const ruido=(x,k)=>Math.sin(x*.012+k)*17+Math.sin(x*.032+k)*7+Math.sin(x*.108+2*k)*2;
    function serra(y,k,cor,amplitude){
      const pontos=Array.from({length:103},(_,i)=>{let x=i*8-8;return [x,y+ruido(x,k)+amplitude*Math.sin(x*.007+k)]});
      let costa='M'+pontos.map(p=>p.join(' ')).join(' L');
      return path(costa+' V820 H-8Z',cor)+repetir(13,i=>linha(costa,tinta,.9).replace('/>',` opacity=".32" transform="translate(${i*1.8} ${2+i*4})"/>`));
    }
    function torre(x,y,w,h,agulha){
      // As duas fortalezas ficam atrás de suas encostas. Prolongar a alvenaria
      // até abaixo do relevo deixa a própria crista recortar o pé de cada torre.
      const fundacao=800;
      let corpo=path(`M${x} ${y}h${w}V${fundacao}h-${w}z`,sol)+path(`M${x+w*.55} ${y}h${w*.45}V${fundacao}h-${w*.45}z`,tinta);
      corpo+=repetir(Math.floor(h/6),i=>linha(`M${x+2+r()*w*.2} ${y+4+i*6}l${w*(.14+r()*.26)} -1`,tinta,1.3));
      corpo+=agulha?path(`M${x-6} ${y+2}l${w*.55+6} -${w*1.2} ${w*.45+6} ${w*1.2}z`,tinta)+linha(`M${x+1} ${y-2}l${w*.54} -${w*1.13}`,sol,2):repetir(4,i=>path(`M${x+i*w/4} ${y+1}v-8h${w*.16}v8z`,tinta));
      if(agulha)corpo+=linha(`M${x+w*.55} ${y-w*1.2}v-23`,tinta,2)+path(`M${x+w*.55+1} ${y-w*1.2-22}q12 5 30 0l-9 7 8 2q-15 4-29 0z`,'#813449');
      for(let j=0;j<2;j++)corpo+=path(`M${x+w*.19} ${y+13+j*26}q3 -9 6 0v9h-6z`,tinta);
      if(luz)corpo+=path(`M${x+w*.71} ${y+19}q2 -7 4 0v7h-4z`,sol);
      return `<g stroke="${tinta}" stroke-width="2">${corpo}</g>`;
    }
    const fortaleza=()=>torre(392,373,46,118,true)+torre(459,326,44,136,true)+torre(504,387,49,119,false)+torre(435,399,44,108,false)+torre(369,422,34,88,false)+torre(541,412,30,85,true);
    const floresta=repetir(64,i=>{let x=i*14-35,y=725+ruido(x,12),h=20+r()*65;return path(`M${x} ${y+20}l6 -${h} 6 ${h*.37} -3 -1 7 ${h*.32} -5 -2 8 ${h*.31}z`,tinta)});
    let move=[];
    const movel=(tipo,x,y,desenho)=>{move.push({tipo,x,y,f:r()*6.28,v:r()});return `<g data-vivo="${tipo}">${desenho}</g>`};
    const ar=repetir(Math.round(50*estrelas),()=>movel('estrela',r()*800,r()*385,path('M0 -3l.8 2.2L3 0 .8.8 0 3-.8.8-3 0-.8-.8z',sol)))+
      repetir(nuvens?7:0,()=>movel('nuvem',r()*800,50+r()*240,repetir(6,i=>linha(`M${i*2+r()*13} ${i*2}q30 -2 ${50+r()*42} -1`,sol,1.5))))+
      repetir(aves?4:0,()=>movel('ave',r()*800,100+r()*140,path('M-11 -4Q-4 -5 0 0 5-6 11-5 5-2 0 3-6-2-11-4z',tinta)));
    const vagalumes=repetir(moscas?26:0,()=>movel('lume',r()*800,530+r()*200,path('M0 -2l1 1 2 1-2 1-1 2-1-2-1-1 1-1z',sol)));
    svg.innerHTML=`<defs><pattern id="talho" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(26)"><path d="M0 0v9m3-9v6" stroke="${sol}" stroke-width="1.6"/></pattern></defs><rect width="800" height="800" fill="${ceu}"/>`+
      `<g transform="translate(${cx} ${cy})">`+repetir(144,i=>path(`M-1.1 ${-112-r()*12}l1 ${-40-r()*120} 1.2 ${55+r()*22}z`,sol,`opacity=".45" transform="rotate(${i*2.5})"`))+
      repetir(3,i=>`<circle r="${96+i*5}" fill="none" stroke="${sol}" stroke-width="${i===1?2:.8}"/>`)+
      (lua?path('M28 -82A87 87 0 1 0 58 68Q-45 62 28-82Z',sol):'<circle r="91" fill="'+sol+'"/>')+'</g>'+ar+
      serra(401,2,monte,58)+serra(468,4,ceu,42)+`<g transform="translate(80 367) scale(.31)">${fortaleza()}</g>`+serra(510,8,monte,58)+
      fortaleza()+path('M-20 680l127-48 38 3 89-61 35-4 44-42 28-3 26-29 30-2 12-15 42 3 11-12 37 7 16-5 46 18 29 3 51 44 49 9 37 31 83 25v215H-20z',tinta)+
      path('M98 648l224-112 47-38 77-14-34 23-47 12-35 28-60 36-26 5z M244 623l149-88 32-23 61-21-24 22-43 20-40 35z M350 592l94-61 40-23-17 25z M457 556l58-51 31 7-34 7z','url(#talho)')+
      serra(674,2,monte,43)+floresta+serra(708,12,tinta,7)+vagalumes;
    vivos=[...svg.querySelectorAll('[data-vivo]')].map((el,i)=>({...move[i],el}));passo=0;ritmo();
  }
  function quadro(){for(const {tipo,x,y,f,v,el} of vivos){let dx=0,dy=0,op=1,sy=1;
    if(tipo==='nuvem'||tipo==='ave')dx=((x+passo*(tipo==='ave'?.48+v*.32:.16+v*.24)+100)%900)-100-x;
    if(tipo==='ave'){dy=Math.sin(passo*.05+f)*4;sy=Math.floor(passo/6+f)%2?.5:1}
    if(tipo==='estrela')op=Math.sin(passo*.05+f)>-.6?1:.18;
    if(tipo==='lume'){dx=Math.sin(passo*(.02+v*.03)+f)*8;dy=Math.cos(passo*.04+f)*4;op=Math.sin(passo*.08+f)>0?1:.12}
    el.setAttribute('transform',`translate(${(x+dx).toFixed(1)} ${(y+dy).toFixed(1)}) scale(1 ${sy})`);el.setAttribute('opacity',repouso?1:op);
  }}
  function ritmo(){clearInterval(timer);quadro();if(!document.hidden&&!repouso)timer=setInterval(()=>{passo++;quadro()},100)}
  document.addEventListener('visibilitychange',ritmo);
  return {montar,pausar(valor){repouso=valor;ritmo()}};
})();
