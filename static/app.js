(function(){
  const feed = document.getElementById("newsFeed");
  let feedPos = 0;
  let feedPaused = false;
  if(feed){
    feed.addEventListener("mouseenter", () => feedPaused = true);
    feed.addEventListener("mouseleave", () => feedPaused = false);
  }
  function scrollFeed(){
    if(feed && !feedPaused){
      feedPos += 0.08;
      if(feed.scrollHeight - feed.clientHeight <= feedPos) feedPos = 0;
      feed.scrollTop = feedPos;
    }
    requestAnimationFrame(scrollFeed);
  }
  requestAnimationFrame(scrollFeed);

  const ticker = document.getElementById("tickerTrack");
  let tx = window.innerWidth;
  let tickerPaused = false;
  if(ticker){
    ticker.addEventListener("mouseenter", () => tickerPaused = true);
    ticker.addEventListener("mouseleave", () => tickerPaused = false);
  }
  function moveTicker(){
    if(ticker && !tickerPaused){
      tx -= 0.35;
      if(tx < -ticker.offsetWidth) tx = window.innerWidth;
      ticker.style.transform = `translateX(${tx}px)`;
    }
    requestAnimationFrame(moveTicker);
  }
  requestAnimationFrame(moveTicker);

  const clock = document.getElementById("clock");
  function renderClock(){ if(clock) clock.textContent = new Date().toLocaleString(); }
  renderClock();
  setInterval(renderClock, 1000);

  // Featured image and its text are one slide, so they can never drift out of sync.
  const slides = (window.__FEATURED_ITEMS__ || []).filter(x => x && x.image_url);
  const image = document.getElementById("featuredImage");
  const source = document.getElementById("featuredSource");
  const headline = document.getElementById("featuredHeadline");
  const faTitle = document.getElementById("featuredPersianTitle");
  const summary = document.getElementById("featuredSummary");
  const block = document.getElementById("featuredBlock");
  let slideIndex = 0;
  let slidePaused = false;

  function renderSlide(index){
    if(!slides.length || !image) return;
    slideIndex = ((index % slides.length) + slides.length) % slides.length;
    const item = slides[slideIndex];
    image.src = item.image_url || "";
    if(source) source.textContent = item.source_name || "";
    if(headline){
      headline.textContent = item.original_title || "";
      headline.href = item.url || "#";
    }
    if(faTitle) faTitle.textContent = item.translated_title || "";
    if(summary) summary.textContent = item.translated_summary || "";
    document.querySelectorAll("[data-slide-index]").forEach(el => {
      el.classList.toggle("active", Number(el.dataset.slideIndex) === slideIndex);
    });
  }

  if(block){
    block.addEventListener("mouseenter", () => slidePaused = true);
    block.addEventListener("mouseleave", () => slidePaused = false);
  }
  document.querySelectorAll("[data-slide-index]").forEach(el => {
    el.addEventListener("click", () => renderSlide(Number(el.dataset.slideIndex)));
  });
  if(slides.length){
    renderSlide(0);
    if(slides.length > 1){
      setInterval(() => { if(!slidePaused) renderSlide(slideIndex + 1); }, 8000);
    }
  }

  // Refresh market values without reloading the whole wallboard.
  async function refreshMarkets(){
    try{
      const r = await fetch("/api/markets", {cache: "no-store"});
      if(!r.ok) return;
      const d = await r.json();
      const set = (id, value, digits) => {
        const el = document.getElementById(id);
        if(!el) return;
        if(value === null || value === undefined || value === "") el.textContent = "-";
        else el.textContent = digits ? Number(value).toFixed(digits) : value;
      };
      set("usd-bank", d.bank && d.bank["USD/UAH"], 3);
      set("eur-bank", d.bank && d.bank["EUR/UAH"], 3);
      set("usd-buy", d.market && d.market.USD && d.market.USD.buy);
      set("usd-sell", d.market && d.market.USD && d.market.USD.sell);
      set("eur-buy", d.market && d.market.EUR && d.market.EUR.buy);
      set("eur-sell", d.market && d.market.EUR && d.market.EUR.sell);
      set("fuel-a95", d.fuel && d.fuel.A95_UPG);
    }catch(e){ console.debug("market refresh failed", e); }
  }
  setTimeout(refreshMarkets, 1200);
  setInterval(refreshMarkets, 300000);

  let refreshPaused = false;
  document.addEventListener("mouseenter", () => refreshPaused = true);
  document.addEventListener("mouseleave", () => refreshPaused = false);
  setInterval(() => { if(!refreshPaused) window.location.reload(); }, 300000);
})();

// Live Kyiv weather + Ukraine alerts/threat layer.
(function(){
  const weatherIcon=code=>({0:'☀️',1:'🌤️',2:'⛅',3:'☁️',45:'🌫️',48:'🌫️',51:'🌦️',53:'🌦️',55:'🌧️',61:'🌦️',63:'🌧️',65:'🌧️',71:'🌨️',73:'❄️',75:'❄️',80:'🌦️',81:'🌧️',82:'⛈️',85:'🌨️',86:'❄️',95:'⛈️',96:'⛈️',99:'⛈️'}[code]||'🌡️');
  async function weather(){const el=document.getElementById('kyivWeather');try{const r=await fetch('/api/weather?_='+Date.now(),{cache:'no-store',headers:{'Cache-Control':'no-cache'}});if(!r.ok)throw new Error('HTTP '+r.status);const d=await r.json();if(el&&d.ok){const precip=d.snow?`برف ${d.snow} سانتی‌متر`:d.rain?`باران ${d.rain} میلی‌متر`:d.precipitation?`بارش ${d.precipitation} میلی‌متر`:'بدون بارش';el.innerHTML=`<span class="weather-icon">${weatherIcon(d.weather_code)}</span><span><b>کی‌یف</b> · ${d.description_fa} · ${d.temperature}°C · باد ${d.wind} km/h · ${precip}</span>`;}else if(el){el.innerHTML='<span class="weather-icon">⚠️</span><span>آب‌وهوای کی‌یف موقتاً در دسترس نیست</span>';}}catch(e){console.warn('Kyiv weather update failed:',e);if(el)el.innerHTML='<span class="weather-icon">⚠️</span><span>آب‌وهوای کی‌یف موقتاً در دسترس نیست</span>';}}
  let map, geoLayer, pointLayers=[];
  const norm=x=>String(x||'').toLowerCase().replace(/oblast|region|city|ska|skyi|skaia|’|'/g,'').replace(/[^a-zа-яіїєґ]+/gi,'');
  function statusForFeature(feature, alerts){const vals=Object.values(feature.properties||{}).filter(v=>typeof v==='string').map(norm);let best='green';for(const a of alerts){const an=norm(a.location);if(vals.some(v=>v&&an&&(v.includes(an)||an.includes(v)))){if(a.level==='red')return'red';if(a.level==='yellow')best='yellow'}}return best}
  async function ensureMap(alertRows){if(!window.L||!document.getElementById('ukraineAlertMap'))return;if(!map){map=L.map('ukraineAlertMap',{zoomControl:false,attributionControl:false,scrollWheelZoom:false,dragging:false,doubleClickZoom:false,boxZoom:false,keyboard:false}).setView([49.0,31.2],5);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:8}).addTo(map)}
    try{const gj=await fetch('https://cdn.jsdelivr.net/gh/darmat1/ukraine-geo-data@main/geodata/Ukraine.geojson',{cache:'force-cache'}).then(r=>{if(!r.ok)throw Error('geojson');return r.json()});if(geoLayer)map.removeLayer(geoLayer);geoLayer=L.geoJSON(gj,{style:f=>{const st=statusForFeature(f,alertRows);return{color:'#fff',weight:1,fillColor:st==='red'?'#ef4444':st==='yellow'?'#eab308':'#22c55e',fillOpacity:.68}},onEachFeature:(f,l)=>{const name=Object.values(f.properties||{}).find(v=>typeof v==='string'&&v.length>3)||'Region';const st=statusForFeature(f,alertRows);l.bindTooltip(`${name}: ${st==='red'?'Air raid':st==='yellow'?'Partial / warning':'No active alert'}`)}}).addTo(map);map.fitBounds(geoLayer.getBounds(),{padding:[2,2]})}catch(e){pointLayers.forEach(m=>map.removeLayer(m));pointLayers=[];alertRows.forEach(a=>{if(!a.coords)return;const col=a.level==='red'?'#ef4444':'#eab308';pointLayers.push(L.circleMarker(a.coords,{radius:7,color:col,fillColor:col,fillOpacity:.8}).bindTooltip(`${a.location}: ${a.type||'alert'}`).addTo(map))})}}
  const situationSignals={alert:null};
  function setSituationSignal(source,level){
    const safe=['green','yellow','red'].includes(level)?level:'green';
    situationSignals[source]=safe;
    // Page border follows Kyiv City's official differentiated alert state ONLY.
    // Threat-feed analysis must never pin or override the border.
    const effective=situationSignals.alert || 'green';
    const frame=document.getElementById('situationFrame'); if(!frame)return;
    frame.classList.remove('situation-green','situation-yellow','situation-red');
    frame.classList.add('situation-'+effective);
    frame.dataset.level=effective;
    frame.dataset.alertSignal=situationSignals.alert;
  }
  async function alerts(){
    try{
      const r=await fetch('/api/alerts?_='+Date.now(),{cache:'no-store',headers:{'Cache-Control':'no-cache'}});
      if(!r.ok)throw new Error('HTTP '+r.status); const d=await r.json();
      if(d&&d.ok&&['green','yellow','red'].includes(d.level))setSituationSignal('alert',d.level);
    }catch(e){
      console.warn('Kyiv alert border update failed:',e); // keep last known signal on failure
    }
  }

  async function translateThreats(k){
    const nodes=[...k.querySelectorAll('.threat-post[data-original]')];
    for(const node of nodes){
      const original=node.dataset.original;
      try{
        const r=await fetch('/api/threats/translate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:original})});
        if(!r.ok)continue;
        const d=await r.json();
        if(d.ok&&d.translation){
          const body=node.querySelector('.threat-body');
          if(body){body.textContent=d.translation;body.dir='rtl';body.lang='fa'}
          const originalEl=node.querySelector('.threat-original');
          if(originalEl)originalEl.style.display='block';
        }
      }catch(e){}
    }
  }
  async function threats(){
    const k=document.getElementById('kyivThreats');if(!k)return;
    try{
      const r=await fetch('/api/threats?_='+Date.now(),{cache:'no-store',headers:{'Cache-Control':'no-cache'}});
      if(!r.ok)throw new Error('HTTP '+r.status);
      const d=await r.json();
      // Kyiv's differentiated warning: drone-only threat = yellow; missile/ballistic/
      // combined/high-speed/aviation threat = red. This signal is aggregated with
      // /api/alerts, so a stale green response can never overwrite yellow/red.
      const threatTypes=(d.types||[]).map(x=>String(x).toLowerCase());
      const severe=threatTypes.some(x=>/ракет|баліст|швидкіс|авіац|missile|ballistic|mig/.test(x));
      const threatLevel=d.active?(severe?'red':'yellow'):'green';
      const esc=s=>String(s||'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
      const attr=s=>esc(s).replace(/`/g,'&#96;');
      const badge=d.active?'🔴 تهدید فعال':'🟢 در پیام‌های تازه تهدید فعالی دیده نشد';
      const types=(d.types||[]).map(esc).join(' · ')||'—';
      const rows=(d.items||[]).slice(0,6).map(x=>{
        const original=x.original_text||x.text||'';
        return `<div class="threat-post" data-original="${attr(original)}"><b>${esc(x.source)}</b> · <small>${x.datetime?new Date(x.datetime).toLocaleTimeString('fa-IR',{hour:'2-digit',minute:'2-digit'}):''}</small><br><div class="threat-body" dir="auto">${esc(original)}</div><div class="threat-original" dir="auto" style="display:none;margin-top:5px;opacity:.62;font-size:10px">${esc(original)}</div></div>`
      }).join('');
      k.innerHTML=`<div class="threat-line"><b>${badge}</b></div><div class="threat-line"><b>نوع تهدید:</b> ${types}</div><div class="threat-line"><small>آخرین بروزرسانی: ${d.updated_at?new Date(d.updated_at).toLocaleString('fa-IR'):'—'}</small></div>${rows}<small>ابتدا متن رسمی نمایش داده می‌شود؛ ترجمه فارسی پس از آماده‌شدن خودکار جایگزین می‌شود.</small>`;
      translateThreats(k); // intentionally not awaited
    }catch(e){k.textContent='دریافت اطلاعات تهدیدهای کی‌یف ناموفق بود — تلاش مجدد تا ۳۰ ثانیه دیگر.'}
  }

  weather();alerts();threats();setInterval(weather,300000);setInterval(()=>{alerts();threats()},30000);
})();

