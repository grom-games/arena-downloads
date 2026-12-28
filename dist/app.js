(() => {
 const note=document.getElementById('release-note');
 const platformIDs={macos:'mac',windows:'win'};
 function validateArtifact(value){
  if(!value || typeof value.url!=='string' || !/^[a-f0-9]{64}$/.test(value.sha256) || !Number.isSafeInteger(value.bytes) || value.bytes<=0)throw Error('artifact');
  const url=new URL(value.url,window.location.href);
  if(url.origin!==location.origin || !url.pathname.startsWith('/releases/') || !url.pathname.endsWith('.zip'))throw Error('URL');
  return url.href;
 }
 fetch('releases/current.json',{cache:'no-store'}).then(r=>{if(!r.ok)throw Error('manifest');return r.json()}).then(m=>{
  if(m.schema!==1)throw Error('schema');
  if(m.status!=='ready')return;
  if(!/^[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?$/.test(m.version)||!/^[a-f0-9]{40}$/.test(m.commit))throw Error('release');
  const files=Object.entries(platformIDs).map(([key,id])=>({id,artifact:m.platforms[key],url:validateArtifact(m.platforms[key])}));
  document.getElementById('version').textContent=m.version;
  const date=new Date(m.published_at);if(Number.isNaN(date.getTime()))throw Error('date');
  document.getElementById('release-date').textContent=date.toLocaleDateString('ru-RU');
  for(const f of files){const a=document.getElementById(f.id+'-link');a.href=f.url;a.removeAttribute('aria-disabled');a.removeAttribute('role');a.removeAttribute('tabindex');document.getElementById(f.id+'-meta').textContent=Math.ceil(f.artifact.bytes/1048576)+' МБ · SHA256: '+f.artifact.sha256;}
  note.textContent='Обе сборки опубликованы для одной версии. Перед установкой проверьте контрольную сумму.';
 }).catch(()=>{note.textContent='Список выпусков временно недоступен. Загрузки отключены до успешной проверки.'});
})();
