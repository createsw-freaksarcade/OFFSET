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
function loadRanking() {
 const status=el('ranking-status');
 el('ranking-body').innerHTML=''; status.hidden=false; status.textContent='온라인 랭킹 연결을 준비 중입니다.';
}
el('search').addEventListener('input',renderList);
el('song-list').addEventListener('click',e=>{const row=e.target.closest('[data-id]');if(!row)return;selected=songs.find(s=>String(s.id)===row.dataset.id);chartIndex=0;renderList();renderDetail();});
el('difficulties').addEventListener('click',e=>{const button=e.target.closest('[data-chart]');if(!button)return;chartIndex=Number(button.dataset.chart);renderDetail();});
fetch('songs.json').then(r=>{if(!r.ok)throw Error('catalog');return r.json()}).then(data=>{songs=data.sort((a,b)=>a.title.localeCompare(b.title,undefined,{numeric:true,sensitivity:'base'}));if(!songs.length)throw Error('empty');selected=songs[0];renderList();renderDetail();}).catch(()=>{el('song-detail').textContent='곡 목록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.';el('ranking-status').textContent='곡 목록을 확인할 수 없습니다.';});
