import {DurableObject} from 'cloudflare:workers';
export class Records extends DurableObject {
 async all(){return Object.fromEntries(await this.ctx.storage.list())}
 async update(id,value){await this.ctx.storage.put(id,value)}
}
const enc=new TextEncoder(),decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0))
const security={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'same-origin','Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"}
function reply(body,status=200,type='text/plain',extra={}){
 return new Response(body,{status,headers:{...security,'Content-Type':type+'; charset=utf-8',...extra}})
}
const login=error=>reply(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><title>Search desk · Sign in</title><style>body{margin:0;background:#f6f6f1;color:#173c32;font:16px system-ui;display:grid;min-height:100dvh;place-items:center}form{width:min(78vw,345px);background:white;border:1px solid #d7ded7;padding:34px;border-radius:18px}h1{font:36px Georgia;margin-top:0}input,button{display:block;box-sizing:border-box;width:100%;font:inherit;border:1px solid #bccdc4;border-radius:8px;padding:13px;margin:8px 0 18px}button{background:#175f4d;color:white;cursor:pointer}</style><form method=post action=/login><h1>Search desk</h1><label>Personal access code<input required type=password name=code autocomplete=current-password></label><button>Sign in</button>${error?'Check your code and try again.':''}</form>`,error?401:200,'text/html')
async function sign(env,who,expires){
 const key=await crypto.subtle.importKey('raw',enc.encode(env[who]),{name:'HMAC',hash:'SHA-256'},false,['sign'])
 const payload=who+'.'+expires
 return payload+'.'+btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.sign('HMAC',key,enc.encode(payload)))))
}
function equal(a,b){let x=enc.encode(a),y=enc.encode(b);return x.length===y.length&&crypto.subtle.timingSafeEqual(x,y)}
function redirect(session=''){return reply(null,303,'text/plain',{'Location':'/','Set-Cookie':'__Host-desk='+session+'; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age='+(session?604800:0)})}
export default {async fetch(req,env){
 const u=new URL(req.url),p=u.pathname,post=req.method==='POST'
 if(!env.KEY||!env.OWNER||!env.HELPER)return reply('Unavailable',503)
 if(post&&req.headers.get('origin')!==u.origin)return reply('Forbidden',403)
 if(post&&p==='/logout')return redirect()
 if(post&&p==='/login'){
  if(Number(req.headers.get('content-length'))>512)return login(true)
  const code=String((await req.formData()).get('code')||'').trim()
  for(const who of ['HELPER','OWNER'])if(equal(code,env[who]))return redirect(await sign(env,who,Date.now()+604800000))
  return login(true)
 }
 const session=(req.headers.get('cookie')||'').match(/(?:^|; *)__Host-desk=([^;]+)/)?.[1]||''
 const [who,expires]=session.split('.')
 if(!['OWNER','HELPER'].includes(who)||!(Number(expires)>Date.now())||!equal(session,await sign(env,who,expires)))return p==='/'?login(false):reply('Sign in required',401)
 const records=env.RECORDS.getByName('desk')
 async function read(name){
  const r=await env.FILES.fetch(new URL('/'+name,u).href)
  if(!r.ok)throw Error('File unavailable')
  const bytes=new Uint8Array(await r.arrayBuffer())
  const key=await crypto.subtle.importKey('raw',decode(env.KEY),'AES-GCM',false,['decrypt'])
  return crypto.subtle.decrypt({name:'AES-GCM',iv:bytes.slice(0,12),additionalData:enc.encode(name)},key,bytes.slice(12))
 }
 if(p==='/')return reply(await read('home.bin'),200,'text/html')
 if(p==='/data'&&!post){
  const data=JSON.parse(new TextDecoder().decode(await read('data.bin')))
  const edits=await records.all()
  for(const job of data.jobs)if(Object.hasOwn(edits,job.key))Object.assign(job,edits[job.key])
  return reply(JSON.stringify(data),200,'application/json')
 }
 if(post&&p==='/update'){
  const {key,stage,notes}=await req.json()
  if(!/^[a-f0-9]{16}$/.test(key)||!['Saved','Applied','Interview','Offer','Closed'].includes(stage)||typeof notes!=='string'||notes.length>5000)return reply('Invalid update',400)
  await records.update(key,{stage,notes})
  return reply('Saved')
 }
 return reply('Not found',404)
}}
