({paragraphs,width,height,size,color,bold}) => {
  const box=document.querySelector("main");
  box.style.cssText="position:absolute;top:0;left:0;font-family:'Microsoft YaHei','PingFang SC','Hiragino Sans GB','Arial Unicode MS',sans-serif;line-height:1.48;overflow-wrap:anywhere;word-break:normal";
  box.style.width=width+"px";box.style.color=color;box.style.fontWeight=bold?"bold":"normal";
  box.replaceChildren();
  paragraphs.forEach((parts,index)=>{
    const p=document.createElement("div");
    const next=paragraphs[index+1];
    const beforeEquation=next?.length===1 && next[0][0];
    p.style.marginBottom=!next?"0":beforeEquation?".12em":".55em";
    for(const [math,text] of parts){
      const span=document.createElement("span");
      if(math){
        span.dataset.tex=text;span.style.display="inline-block";span.style.verticalAlign="baseline";
        katex.render(text,span,{throwOnError:true,strict:"ignore",displayMode:parts.length===1});
        const d=span.querySelector(".katex-display");if(d)d.style.margin="0";
      }else span.textContent=text;
      p.append(span);
    }
    box.append(p);
  });
  const px=pt=>pt*96/72;
  let pt=size;
  for(;;pt--){
    box.style.fontSize=px(pt)+"px";
    if((box.offsetHeight<=height+.5 && box.scrollWidth<=width+1) || pt<=12)break;
  }
  const lines=[];
  const rect=(r)=>({x:r.x,y:r.y,w:r.width,h:r.height});
  for(const p of box.children){
    for(const sp of p.children){
      if(sp.dataset.tex){lines.push({...rect(sp.querySelector(".katex").getBoundingClientRect()),math:sp.dataset.tex});continue;}
      const node=sp.firstChild;if(!node)continue;
      const range=new Range();let last=null;
      for(let i=0;i<node.length;i++){
        range.setStart(node,i);range.setEnd(node,i+1);
        const r=range.getBoundingClientRect();if(!r.width)continue;
        if(last && Math.abs(last.y-r.y)<.35 && Math.abs(last.x+last.w-r.x)<1){
          last.str+=node.data[i];last.w=r.right-last.x;
        }else{last={...rect(r),str:node.data[i]};lines.push(last);}
      }
    }
  }
  return {lines,pt,used:box.offsetHeight};
}
