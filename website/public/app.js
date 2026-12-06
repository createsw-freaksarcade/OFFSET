'use strict';
const el = id => document.getElementById(id);
let songs = [], selected = null, chartIndex = 0;
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const duration = value => Number.isFinite(Number(value)) && Number(value)>0 ? `${Math.floor(value/60)}:${String(Math.floor(value%60)).padStart(2,'0')}` : '—';
function renderList() {
 const query = el('search').value.trim().toLocaleLowerCase();
 const filtered = songs.filter(s => `${s.title} ${s.artist}`.toLocaleLowerCase().includes(query));
 el('song-count').textContent = `전체 곡 ${filtered.length}`;
 el('song-list').innerHTML = filtered.map(s => `<button class="song ${s===selected?'selected':''}" data-id="${escapeText(s.id)}" role="option" aria-selected="${s===selected}"><img src="${escapeText(s.cover || '')}" alt="" loading="lazy"><span class="song-text"><strong>${escapeText(s.title)}</strong><span>${escapeText(s.artist)}</span></span><span class="song-bpm">${s.charts[0]?.bpm?`BPM ${escapeText(s.charts[0].bpm)}`:''}</span></button>`).join('') || '<p class="status">검색 결과가 없습니다.</p>';
}
function renderDetail() {
 const c=selected.charts[chartIndex];
 el('song-detail').innerHTML = `<img src="${escapeText(selected.cover||'')}" alt=""><div class="detail-text"><h2>${escapeText(selected.title)}</h2><p>${escapeText(selected.artist)}</p><div class="meta"><span class="pill">4 KEY</span><span>BPM ${escapeText(c.bpm||'—')}</span><span>길이 ${duration(c.length)}</span></div></div>`;
 el('difficulties').innerHTML=selected.charts.map((chart,i)=>`<button data-chart="${i}" class="${i===chartIndex?'selected':''}" aria-pressed="${i===chartIndex}" title="${escapeText(chart.name)}">${escapeText(chart.label)} ${chart.level ? escapeText(chart.level) : ''}<small>${escapeText(chart.name)}</small></button>`).join('');
 el('difficulty-name').textContent=`(${c.label}${c.level?' '+c.level:''})`;
 loadRanking();
}
let rankingRequest = 0;
async function loadRanking() {
 const id=++rankingRequest, status=el('ranking-status');
 el('ranking-body').innerHTML=''; status.hidden=false; status.textContent='랭킹을 불러오는 중입니다.';
 const key='sb_publishable_MhsmDFU2pbx_toUSfVUmBA_EButB8q2';
 const params=new URLSearchParams({select:'score,accuracy,max_combo,modes,offset_profiles(nickname)',song_id:`eq.${selected.id}`,chart_id:`eq.${selected.charts[chartIndex].id}`,order:'score.desc,accuracy.desc,played_at.asc',limit:'100'});
 try {
  const response=await fetch(`https://noukuqrrnlafywugdesz.supabase.co/rest/v1/offset_scores?${params}`,{headers:{apikey:key,Authorization:`Bearer ${key}`}});
  if(!response.ok)throw Error('ranking');
  const rows=await response.json(); if(id!==rankingRequest)return;
  if(!rows.length){status.textContent='아직 등록된 기록이 없습니다.';return;}
  el('ranking-body').innerHTML=rows.map((r,i)=>`<tr><td>${i+1}</td><td>${escapeText(r.offset_profiles?.nickname||'플레이어')}${r.modes ? `<small class="play-modes">${escapeText(r.modes)}</small>` : ''}</td><td>${Number(r.score).toLocaleString()}</td><td>${Number(r.accuracy).toFixed(2)}%</td><td>${Number(r.max_combo).toLocaleString()}</td></tr>`).join('');
  status.hidden=true;
 } catch(error){if(id===rankingRequest)status.textContent='랭킹을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.';}
}
el('search').addEventListener('input',renderList);
el('song-list').addEventListener('click',e=>{const row=e.target.closest('[data-id]');if(!row)return;selected=songs.find(s=>String(s.id)===row.dataset.id);chartIndex=0;renderList();renderDetail();});
el('difficulties').addEventListener('click',e=>{const button=e.target.closest('[data-chart]');if(!button)return;chartIndex=Number(button.dataset.chart);renderDetail();});
fetch('songs.json').then(r=>{if(!r.ok)throw Error('catalog');return r.json()}).then(data=>{songs=data.sort((a,b)=>a.title.localeCompare(b.title,undefined,{numeric:true,sensitivity:'base'}));if(!songs.length)throw Error('empty');selected=songs[0];renderList();renderDetail();}).catch(()=>{el('song-detail').textContent='곡 목록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.';el('ranking-status').textContent='곡 목록을 확인할 수 없습니다.';});
