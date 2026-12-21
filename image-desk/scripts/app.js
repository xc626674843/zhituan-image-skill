'use strict';
const $ = id => document.getElementById(id);
let config;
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
}
function render(c) {
  config = c;
  $('online').textContent = '本地服务在线'; $('online').className = 'online ok';
  $('state').textContent = c.ready ? '已配置' : c.saved ? '待补全' : '未配置';
  $('state').className = c.ready ? 'badge ok' : 'badge';
  $('secret').value=''; $('secret').type='password'; $('reveal').textContent='显示'; $('reveal').setAttribute('aria-label','显示密钥');
  $('secret').placeholder=c.saved ? '已加密保存，留空沿用原密钥' : '粘贴你自己的智团 API Key';
  $('base').value=c.base; $('model').value=c.model;
  $('clear').hidden=!c.saved; $('copyKey').disabled=!c.saved;
  $('masked').textContent = c.saved ? 'img-••••••••••••' : '保存密钥后可用';
  $('save').disabled=false;
  $('studio').hidden=!c.ready;
  $('tip').textContent = c.ready ? '更换密钥会刷新本地令牌，其他工具需重新复制令牌。' : '请使用支持 gpt-image-2 的图像分组密钥。仅保存不会扣费。';
}
$('reveal').onclick=()=>{
  const reveal=$('secret').type==='password';
  $('secret').type=reveal?'text':'password';
  $('reveal').textContent=reveal?'隐藏':'显示';
  $('reveal').setAttribute('aria-label', $('reveal').textContent+'密钥');
};
async function submit(fields) {
  $('save').disabled=true;
  try {
    render(await call('/config',{...fields, revision:config.revision}));
    if(config.ready) $('prompt').focus();
    else { $('preview').removeAttribute('src'); $('download').removeAttribute('href'); $('preview').hidden=$('download').hidden=true; $('prompt').value=''; $('feedback').textContent=''; }
    message(!config.saved?'已清除配置，原本地令牌已失效。':config.ready?'默认配置已保存。尚未向服务商发起请求。':'密钥已加密保存，补齐地址和模型后即可生图。');
  } catch(e) {message(e.message,true)} finally {$('save').disabled=false}
}
$('settings').onsubmit=e=>{
  e.preventDefault();
  const key=$('secret').value.trim(), base=$('base').value.trim(), model=$('model').value.trim();
  if(!key && !config.saved){message('请先粘贴服务商 API 密钥。',true);$('secret').focus();return}
  if(base && base!==config.base && !confirm(`请确认这是你信任的服务商接口：\n${base}\n\n生图时密钥将发送到该地址。`)) return;
  submit({key,base,model});
};
$('clear').onclick=()=>{if(confirm('清除本地配置？所有使用本地令牌的工具都将失去访问权限。'))submit({clear:true})};
for (const [id,get] of Object.entries({copyBase:()=>$('address').textContent,copyModel:()=>'default',copyKey:async()=>(await call('/local-token',{})).token})) {
  $(id).onclick=async()=>{
    try {await navigator.clipboard.writeText(await get());$(id).textContent='已复制';setTimeout(()=>$(id).textContent='复制',1800)}
    catch(e) {message('复制失败，请允许本机页面访问剪贴板。',true)}
  };
}
call('/config').then(render).catch(e=>{$('online').textContent='连接异常';message(e.message,true)});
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
    $('preview').hidden=$('download').hidden=false;
    status.textContent='生成成功。关闭页面前请下载保存。';
  }catch(e){status.textContent=e.message+' 请先检查智团用量，避免重复扣费。'}
  finally{$('save').disabled=$('clear').disabled=$('draw').disabled=false}
};
