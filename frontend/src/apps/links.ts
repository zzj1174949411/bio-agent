type Environment = Record<string,string|undefined>;
function destination(value:string|undefined,fallback:string):string {
  if(!value || value!==value.trim() || /[\s\\]/.test(value) || value.startsWith('//'))return fallback;
  try {
    const url=new URL(value,'http://localhost');
    if(!['http:','https:'].includes(url.protocol)||url.username||url.password||url.search||url.hash)return fallback;
    return value.startsWith('/')||/^https?:\/\//.test(value)?value:fallback;
  }catch{return fallback;}
}
export function applicationLinks(env:Environment={}) {
  return {agent:destination(env.VITE_AGENT_URL,'/agent/'),knowledge:destination(env.VITE_KNOWLEDGE_URL,'/knowledge/'),control:destination(env.VITE_CONTROL_CENTER_URL,'/control-center/')};
}
export function applicationApiBase(env:Environment={}) {return destination(env.VITE_API_BASE_URL,'/api/v1').replace(/\/$/,'');}
const env=(import.meta as ImportMeta&{env?:Environment}).env??{};
export const appLinks=applicationLinks(env);
export const appApiBase=applicationApiBase(env);
