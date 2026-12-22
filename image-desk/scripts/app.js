'use strict';
const $ = id => document.getElementById(id);
const firstUse = location.hash==='#first-use';
let config;
$('videoMode').onchange=()=>{
  $('videoBox').hidden=$('videoMode').value==='shared';
  if($('videoBox').hidden) $('videoSecret').value='';
};
async function call(path, body) {
  const opts = body ? {method: 'POST', headers: {'X-Image-Desk':'1','Content-Type':'application/json'}, body:JSON.stringify(body)} : {};
  const response = await fetch(path, opts).catch(() => {throw Error('连接已断开，请双击桌面「智团生图工具」或技能目录的「启动生图工具.cmd」。')});
  const data = await response.json();
  if (!response.ok) throw Error(data.error.message);
  return data;
}
function message(text, error=false) {
  $('msg').className = error ? 'error' : 'ok';
  $('msg').textContent = text;
  $('msg').scrollIntoView({block:'nearest'});
}
function render(c) {
  config = c;
  $('online').textContent = '本地服务在线'; $('online').className = 'online ok';
  $('state').textContent = c.ready ? '已配置' : c.saved ? '待补全' : '未配置';
  $('state').className = c.ready ? 'badge ok' : 'badge';
  $('secret').value=''; $('secret').type='password'; $('reveal').textContent='显示'; $('reveal').setAttribute('aria-label','显示密钥');
  $('secret').placeholder=c.saved ? '已加密保存，留空沿用原密钥' : '粘贴你自己的智团 API Key';
  $('base').value=c.base; $('model').value=c.model;
  $('videoMode').value=c.separate_video?'separate':'shared';
  $('videoMode').onchange();
  $('videoSecret').value='';
  $('videoSecret').placeholder=c.separate_video?'已加密保存，留空沿用':'粘贴视频分组密钥';
  if(c.separate_video && !c.saved) $('state').textContent='仅视频已配置';
  $('clear').hidden=!c.saved && !c.separate_video; $('copyKey').disabled=!c.saved;
  $('masked').textContent = c.saved ? 'img-••••••••••••' : '保存密钥后可用';
  $('save').disabled=false;
  $('studio').hidden=!c.ready;
  $('settings').closest('.grid').after($('studio'));
  $('tip').textContent = c.ready ? '更换密钥会刷新本地令牌，其他工具需重新复制令牌。' : '仅保存不会扣费，保存后再回到 Codex 检查配置。';
}
$('reveal').onclick=()=>{
  const reveal=$('secret').type==='password';
  $('secret').type=reveal?'text':'password';
  $('reveal').textContent=reveal?'隐藏':'显示';
  $('reveal').setAttribute('aria-label', $('reveal').textContent+'密钥');
};
async function submit(fields) {
  if($('save').disabled) return;
  const inputs=['save','clear','draw','secret','videoMode','videoSecret'];
  for(const id of inputs) $(id).disabled=true;
  $('msg').className='';
  $('msg').textContent='正在保存并回读本机配置…';
  try {
    const result=await call('/config',{...fields, revision:config.revision});
    const current=await call('/config');
    if(result.revision!==current.revision || result.ready!==current.ready ||
       result.separate_video!==current.separate_video || (fields.key && !current.ready) ||
       (fields.clear && (current.saved || current.separate_video))) {
      throw Error('保存后的配置与回读结果不一致，请刷新页面核对。');
    }
    render(current);
    if(!config.ready) { $('preview').removeAttribute('src'); $('download').removeAttribute('href'); $('preview').hidden=$('download').hidden=$('useResult').hidden=true; $('prompt').value=''; $('feedback').textContent=''; resetGenerated(); }
    if(!config.saved && !config.separate_video) message('已清除配置，原本地令牌已失效。');
    else if(!config.ready) message('已保存原生视频密钥。默认短片仍需图片密钥。');
    else message('图片密钥已保存，本机回读通过。尚未验证智团权限。'+
      (firstUse?'请回到 Codex 查看进度。如果等待已超时，请说「继续刚才的创作」。':'请回到 Codex 说「已保存，检查动画配置」。'));
  } catch(e) {
    $('state').textContent='保存未确认';
    $('state').className='badge error';
    message(e.message,true);
  } finally {
    for(const id of inputs) $(id).disabled=false;
  }
}
$('settings').onsubmit=e=>{
  e.preventDefault();
  const key=$('secret').value.trim(), base=$('base').value.trim(), model=$('model').value.trim();
  const separate_video=$('videoMode').value==='separate';
  if(!separate_video && config.separate_video && !confirm('保存后将删除独立视频密钥。已有任务需要原密钥才能恢复。继续？')) return;
  if(!separate_video && !key && !config.saved){message('请先粘贴服务商 API 密钥。',true);$('secret').focus();return}
  if(base && base!==config.base && !confirm(`请确认这是你信任的服务商接口：\n${base}\n\n生图时密钥将发送到该地址。`)) return;
  submit({key,base,model,separate_video,video_key:$('videoSecret').value.trim()});
};
$('clear').onclick=()=>{if(confirm('清除本地配置？所有使用本地令牌的工具都将失去访问权限。'))submit({clear:true})};
for (const [id,get] of Object.entries({copyBase:()=>$('address').textContent,copyModel:()=>'default',copyKey:async()=>(await call('/local-token',{})).token})) {
  $(id).onclick=async()=>{
    try {await navigator.clipboard.writeText(await get());$(id).textContent='已复制';setTimeout(()=>$(id).textContent='复制',1800)}
    catch(e) {message('复制失败，请允许本机页面访问剪贴板。',true)}
  };
}
call('/config').then(c=>{
  render(c);
  if(c.ready) $('msg').textContent='已读取本机图片配置。更换密钥后请重新保存。';
  else if(firstUse) $('msg').textContent='首次使用只需保存一次。Codex 最多等候 3 分钟，保存后可继续刚才的创作，生成会使用你的智团额度。';
}).catch(e=>{
  $('online').textContent='配置读取异常';
  $('state').textContent='读取失败';
  message(e.message,true);
});
$('draw').onclick=async()=>{
  const prompt=$('prompt').value.trim(), status=$('feedback');
  if(!prompt){status.textContent='请先填写画面描述。';$('prompt').focus();return}
  if(!confirm('将通过自己的智团账户生成 1 张图片，可能产生费用。确认生成？'))return;
  $('save').disabled=$('clear').disabled=$('draw').disabled=true;
  status.textContent='正在生成，请勿关闭或重复提交…';
  try {
    const result=await call('/draw',{prompt,size:$('size').value,revision:config.revision});
    const url='data:image/'+(result.ext==='jpg'?'jpeg':result.ext)+';base64,'+result.data;
    $('preview').src=url; $('download').href=url; $('download').download='zhituan-'+Date.now()+'.'+result.ext;
    $('preview').hidden=$('download').hidden=$('useResult').hidden=false;
    generated=result;
    status.textContent='生成成功。关闭页面前请下载保存。';
  }catch(e){status.textContent=e.message+' 请先检查智团用量，避免重复扣费。'}
  finally{$('save').disabled=$('clear').disabled=$('draw').disabled=false}
};
let generated, source, sourceURL, videoURL, fromDraw=false, videoReady=false, busy=false;
let selection=0;
function clipMessage(text, error=false) {
  $('clipMessage').className=error?'note error':'note';
  $('clipMessage').textContent=text;
}
function controls() {
  $('converterState').textContent=videoReady?'本机转码组件已就绪。':'首次做短片请回到 Codex，按提示安装转码组件（约 39 MB）。';
  $('installVideo').hidden=videoReady;
  $('renderVideo').hidden=!videoReady;
  $('renderVideo').disabled=busy || !source;
  for(const id of ['installVideo','chooseClip','useResult','motionStyle','clipAudio']){
    $(id).disabled=busy;
  }
}
function resetVideo() {
  $('clipPlayer').pause();
  $('clipPlayer').removeAttribute('src');
  $('clipPlayer').load();
  $('clipPlayer').hidden=$('saveVideo').hidden=true;
  $('saveVideo').removeAttribute('href');
  if(videoURL) URL.revokeObjectURL(videoURL);
  videoURL=null;
}
function setSource(blob, name, isDraw) {
  if(busy) return;
  if(blob && blob.size>24*1024*1024) {
    clipMessage('图片超过 24 MB，请选择较小的图片。',true);
    return;
  }
  selection++;
  resetVideo();
  if(sourceURL) URL.revokeObjectURL(sourceURL);
  source=blob;
  sourceURL=blob?URL.createObjectURL(blob):null;
  fromDraw=isDraw;
  $('clipName').textContent=name;
  $('clipEmpty').hidden=!!source;
  $('clipSource').hidden=!source;
  if(source) $('clipSource').src=sourceURL;
  else $('clipSource').removeAttribute('src');
  clipMessage(videoReady?'构图以居中裁切为准，重要内容请放在画面中央。':'首次使用需单独安装视频组件，不影响生图。');
  controls();
}
function resetGenerated() {
  generated=null;
  if(fromDraw){
    busy=false;
    setSource(null,'PNG、JPG、WebP · 最大 24 MB',false);
  }
}
$('chooseClip').onclick=()=>$('clipInput').click();
$('clipInput').onchange=()=>{
  const file=$('clipInput').files[0];
  if(file) setSource(file,file.name,false);
  $('clipInput').value='';
};
$('useResult').onclick=()=>{
  if(!generated) return;
  const bytes=Uint8Array.from(atob(generated.data), ch=>ch.charCodeAt(0));
  const mime=generated.ext==='jpg'?'jpeg':generated.ext;
  setSource(new Blob([bytes],{type:'image/'+mime}),'本次生成的图片',true);
  $('motion').scrollIntoView({block:'center'});
};
$('installVideo').onclick=async()=>{
  if(busy || !confirm('从 PyPI 下载约 39 MB 的 FFmpeg 组件？校验通过后保存在当前用户目录。不安装系统软件，不上传图片。')) return;
  busy=true; controls();
  clipMessage('正在下载并校验组件，请不要重复点击…');
  try {
    videoReady=(await call('/video/install',{confirm:'download-ffmpeg'})).ready;
    if(!videoReady) throw Error('视频组件校验未通过。');
    clipMessage('视频组件已就绪，今后可离线制作。');
  } catch(e) {clipMessage(e.message,true)}
  finally {busy=false; controls()}
};
$('renderVideo').onclick=async()=>{
  if(!source || !videoReady || busy) return;
  const ticket=selection;
  busy=true; controls();
  clipMessage('正在本机制作，请保持页面打开…');
  try {
    const resp=await fetch('/video/render',{method:'POST',body:source,headers:{
      'Content-Type':'application/octet-stream','X-Image-Desk':'1',
      'X-Motion':$('motionStyle').value,'X-Silent':$('clipAudio').checked?'0':'1'
    }});
    if(!resp.ok) {
      if(resp.status===409) videoReady=(await call('/video/status')).ready;
      throw Error((await resp.json()).error.message);
    }
    const mp4=await resp.blob();
    if(!mp4.size || mp4.type!=='video/mp4') throw Error('未收到有效短片，请更新技能。');
    if(ticket!==selection) return;
    resetVideo();
    videoURL=URL.createObjectURL(mp4);
    $('clipPlayer').src=videoURL;
    $('clipPlayer').hidden=$('saveVideo').hidden=false;
    $('clipSource').hidden=true;
    $('saveVideo').href=videoURL;
    $('saveVideo').download='image-desk-'+Date.now()+'.mp4';
    clipMessage('短片已完成，关闭页面或换图前请下载。');
  } catch(e) {
    if(ticket===selection) clipMessage(e instanceof TypeError?'本地服务已断开，请重新打开控制台。':e.message,true);
  } finally {busy=false; controls()}
};
call('/video/status').then(status=>{
  videoReady=status.ready;
  controls();
  clipMessage(videoReady?'组件已就绪，选一张图片开始制作。':'首次使用需单独安装视频组件，不影响生图。');
}).catch(()=>{
  $('converterState').textContent='转码组件状态未知，请回到 Codex 复查。';
  clipMessage('请检查本机服务，更新后请重启电脑并使用新版启动器。',true);
});
