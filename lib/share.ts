const base='https://bacbaqui-web.github.io/daily-k/p/';
// FNV-1a 64-bit: mirrored by scripts/share-pages.py.
export function shareKey(value:string){let h=BigInt('14695981039346656037');for(const b of new TextEncoder().encode(value))h=BigInt.asUintN(64,(h^BigInt(b))*BigInt('1099511628211'));return h.toString(16).padStart(16,'0')}
export function postShareUrl(id:string,comic=false){const match=/^aagag-(\d+)(?:-\d+)?$/.exec(id);return `${base}${comic?'c':''}${match?match[1]:'s'+shareKey(id)}/`}
export function shortNewsUrl(date:string,edition:string,id:string){return `${base}n${shareKey(`${date}/${edition}/${id}`)}/`}
