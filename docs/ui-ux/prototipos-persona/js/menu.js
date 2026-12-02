const $=id=>document.getElementById(id);
const modelo={ok:['ok','Qwen 2.5 7B pronto'],sem:['off','nenhum modelo carregado'],carrega:['wait','carregando o modelo…'],baixa:['wait','baixando o motor de IA…'],erro:['off','o serviço local não respondeu']};
const destino={continuar:'Abriria a Jornada.',nova:'Abriria o assistente de Nova Jornada.',jornadas:'Abriria a lista de Jornadas.',mundos:'Abriria os Mundos salvos.',sair:'Fecharia o jogo.',modelos:'Abriria Modelos.'};
const retrato='<svg class="marca" aria-hidden="true" width="42" height="50" viewBox="0 0 42 50"><path fill="#812e40" d="M0 0h42v50H0z"/><path fill="#eacc95" d="M5 48q0-13 13-16l1-5-4-6 1-10 8-4 6 6 1 5 4 4-4 1-1 6-6 1 2 4 9 5 4 9z"/><path fill="#322535" d="M8 32l4-16q0-12 12-11l7 6-2 7-5-5-6 6-1 12z"/></svg>';
let abrindo=false,avisoTimer,fimTimer;
function render(){
  const sit=$('situacao').value,estado=$('estado').value,falha=estado==='erro',periodo=$('periodo').selectedOptions[0].text;
  $('legenda').textContent=periodo;$('abertura').hidden=!abrindo;$('acoes').hidden=abrindo;$('servico').hidden=abrindo;
  document.querySelectorAll('.acao').forEach(b=>b.disabled=(falha&&b.dataset.acao!=='sair')||(b.dataset.acao==='continuar'&&['sem','dano','lista'].includes(sit)));
  $('resumo').hidden=!falha&&sit==='sem';$('resumo').classList.toggle('aviso',falha||['dano','lista'].includes(sit));
  $('dados').innerHTML=falha?'<p>O serviço local não respondeu. Veja o aviso no rodapé.</p>':sit==='lista'?'<p>Carregando…</p>':sit==='sem'?'':`${sit==='retrato'?retrato:'<b class="marca" aria-hidden="true">IV</b>'}<h2>A Garça de Três Penas</h2><p>Ilsa de Vel<br>Taverna do Corvo Manco, Aldovar</p><p>${periodo} · 12 de Alvorim, Solário · Ano 476</p><p>${sit==='dano'?'O arquivo desta Jornada está danificado. Restaure um backup na tela Jornadas.':'Em Cena: “A carta da garça e o segredo da ponte de Aldovar”'}</p><div class="rodape"><small>Salvo há 2 h</small><button data-acao="jornadas">Ver todas</button></div>`;
  const [led,texto]=modelo[estado];$('servico').dataset.led=led;$('servico').innerHTML=`${falha?'Erro: falha na conexão':'Conectado'} · ${texto} · <b>Modelos ▸</b>`;
}
function abertura(cenario){clearTimeout(avisoTimer);clearTimeout(fimTimer);abrindo=true;$('demora').hidden=true;$('painel').close();render();
  if(cenario==='longa')avisoTimer=setTimeout(()=>$('demora').hidden=false,2500);
  fimTimer=setTimeout(()=>{abrindo=false;$('estado').value=cenario==='falha'?'erro':'ok';render()}, {rapida:900,longa:8000,falha:1600}[cenario]);
}
const preferencia=matchMedia('(prefers-reduced-motion: reduce)');let pausaManual=false;
function movimento(){
  const fixa=preferencia.matches;
  const pausa=fixa||pausaManual;
  $('parar').checked=pausa;$('parar').disabled=fixa;
  document.body.classList.toggle('repouso',pausa);estampa.pausar(pausa);
}
$('parar').onchange=()=>{pausaManual=$('parar').checked;movimento()};preferencia.addEventListener('change',movimento);
$('laboratorio').onclick=()=>{$('laboratorio').focus();$('painel').showModal()};$('periodo').onchange=()=>{estampa.montar($('periodo').value);render()};
$('situacao').onchange=render;$('estado').onchange=()=>{clearTimeout(avisoTimer);clearTimeout(fimTimer);abrindo=false;render()};
document.addEventListener('click',e=>{const b=e.target.closest('button');if(b?.dataset.acao)anunciar('Protótipo · '+destino[b.dataset.acao]);if(b?.dataset.abre)abertura(b.dataset.abre)});
$('acoes').addEventListener('keydown',e=>{if(!['ArrowUp','ArrowDown'].includes(e.key)||!e.target.matches('.acao'))return;const lista=[...document.querySelectorAll('.acao:enabled')];e.preventDefault();lista[(lista.indexOf(e.target)+(e.key==='ArrowDown'?1:-1)+lista.length)%lista.length].focus()});
estampa.montar($('periodo').value);movimento();render();
