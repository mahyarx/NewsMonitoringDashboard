(function(){
 const fmt=s=>{s=Number(s||0);const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),sec=Math.floor(s%60);return h?`${h}h ${m}m`:(m?`${m}m ${sec}s`:`${sec}s`)};
 const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 async function json(url){const r=await fetch(url,{cache:'no-store',credentials:'same-origin'});if(!r.ok)throw new Error(`${r.status} ${url}`);return r.json()}
 async function load(){const count=document.getElementById('onlineCount');try{const [u,c]=await Promise.all([json('/api/admin/live'),json('/api/admin/clicks')]);const online=u.filter(x=>x.online);count.textContent=`${online.length} online · ${u.length} seen today`;count.classList.remove('live-error');
  document.getElementById('liveUsersBody').innerHTML=u.length?u.map(x=>`<tr class="${x.online?'is-online':''}"><td><b>${esc(x.device_name||x.client_id)}</b><div class="small">${esc(x.client_id.slice(0,12))}</div></td><td>${esc(x.ip)}</td><td>${x.online?'🟢 Online':'⚪ Offline'}<br><span class="small">${x.visible?'👁 Active tab':'◌ Background'}</span></td><td class="small">${esc(x.url)}</td><td>${fmt(x.active_seconds)}</td><td>${fmt(x.background_seconds)}</td><td>${x.clicks}</td><td>${new Date(x.last_seen+'Z').toLocaleString()}</td></tr>`).join(''):'<tr><td colspan="8">No visitors recorded today.</td></tr>';
  document.getElementById('clicksBody').innerHTML=c.map(x=>`<tr><td>${new Date(x.created_at+'Z').toLocaleString()}</td><td>${esc(x.client_id.slice(0,12))}</td><td>${esc(x.target_text)}</td><td class="small">${esc(x.target_url)}</td></tr>`).join('');
 }catch(e){count.textContent='Live visibility error — '+e.message;count.classList.add('live-error')}}
 document.getElementById('refreshLive')?.addEventListener('click',load);load();setInterval(load,10000);
})();
