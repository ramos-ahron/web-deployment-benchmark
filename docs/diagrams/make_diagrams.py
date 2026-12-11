"""Rebuild the two README diagrams. Run from the repository root."""
import pathlib
PAPER,INK,MUTED,ACC,LINK='#f5f5f5','#2d3142','#4f5d75','#bf4520','#2563eb'
SANS="Geist, 'Segoe UI', Helvetica, Arial, sans-serif"; MONO="'Geist Mono', Consolas, Menlo, monospace"
def t(x,y,s,size=14,fill=INK,font=SANS,w=400,a='middle'):
    return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{w}" fill="{fill}" text-anchor="{a}">{s}</text>'
def box(x,y,w,h,name,subs,stroke=INK,fill='#ffffff',dash=''):
    o=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"{dash}/>'
    top=y+h/2-(len(subs)*18)/2+5
    o+=t(x+w/2,top,name,14,w=600)
    for i,s in enumerate(subs): o+=t(x+w/2,top+19*(i+1),s,11,MUTED,MONO)
    return o
def arrow(x1,y1,x2,label):
    mid=(x1+x2)/2
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y1}" stroke="{MUTED}" stroke-width="1.2" marker-end="url(#a)"/>'
            + t(mid,y1-10,label,10,MUTED,MONO))
def svg(slug,w,h,title,desc,body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-labelledby="{slug}-title {slug}-desc">\n'
            f'<title id="{slug}-title">{title}</title>\n<desc id="{slug}-desc">{desc}</desc>\n'
            f'<defs><marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="{MUTED}"/></marker></defs>\n'
            f'<rect width="{w}" height="{h}" fill="{PAPER}"/>\n{body}\n</svg>\n')
out=pathlib.Path('docs/diagrams')
# testbed
b=arrow(180,76,260,'HTTP')+arrow(428,76,508,'HTTP')+arrow(676,76,756,'SQL')
b+=box(12,36,168,80,'Load generator',['k6 2.3.0','2 vCPU, 2 GB'])
b+=box(260,36,168,80,'Load balancer',['Nginx 1.14','2 vCPU, 2 GB'])
b+=box(508,36,168,80,'Web VM (under test)',['WordPress','2 vCPU, 4 GB'],ACC,'#f6ece8')
b+=box(756,36,152,80,'Database VM',['MariaDB 10.1','2 vCPU, 2 GB'])
(out/'testbed.svg').write_text(svg('testbed',920,152,'Testbed',
 'A k6 load generator sends requests through an Nginx load balancer to the WordPress web VM, which queries a separate database VM.',b),encoding='utf-8')
# deployments
b=''
for x,head,note in ((12,'Native','no limits, whole VM'),(320,'One container','2 CPUs, 3 GiB'),(628,'Two containers','1 CPU, 1.5 GiB each')):
    b+=f'<rect x="{x}" y="12" width="280" height="244" rx="8" fill="none" stroke="rgba(45,49,66,0.25)"/>'
    b+=t(x+140,40,head,15,w=600)+t(x+140,60,note,11,MUTED,MONO)
    b+=box(x+20,196,240,44,'Web VM: Ubuntu 18.04',[])
b+=box(32,132,240,52,'Apache 2.4 + PHP 7.2',['mod_php prefork, port 80'])
b+=box(340,80,240,52,'Apache + PHP container',['port 80'],ACC,'#f6ece8')
b+=box(340,140,240,44,'Docker 20.10',[],MUTED,'none',' stroke-dasharray="4,3"')
b+=box(648,80,112,52,'Replica 1',['port 8081'],ACC,'#f6ece8')+box(776,80,112,52,'Replica 2',['port 8082'],ACC,'#f6ece8')
b+=box(648,140,240,44,'Docker 20.10',[],MUTED,'none',' stroke-dasharray="4,3"')
(out/'deployments.svg').write_text(svg('deployments',920,268,'The three deployments',
 'The same WordPress site served natively, from one container with 2 CPUs, or from two containers with 1 CPU each, on the same web VM.',b),encoding='utf-8')
