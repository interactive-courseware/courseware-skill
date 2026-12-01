(() => {
  const math = /\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]/g;
  function typeset(root) {
    if (!root || !window.katex) return;
    const textNodes=[];
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const n=walker.currentNode;
      if (n.parentElement && !n.parentElement.closest(".katex,script,style,option,textarea,canvas") &&
          (n.data.includes("\\(") || n.data.includes("\\["))) textNodes.push(n);
    }
    for (const n of textNodes) {
      const fragment=document.createDocumentFragment();
      let pos=0;
      for (const match of n.data.matchAll(math)) {
        fragment.append(n.data.slice(pos,match.index));
        const tag=document.createElement("span");
        const tex=match[1]||match[2];
        tag.className=match[2]?"display-equation":"inline-equation";
        katex.render(tex,tag,{displayMode:Boolean(match[2]),throwOnError:true,strict:"ignore",output:"htmlAndMathml"});
        fragment.append(tag);
        pos=match.index+match[0].length;
      }
      if(pos){fragment.append(n.data.slice(pos));n.replaceWith(fragment);}
    }
  }
  window.typesetLessonMath=typeset;
  function start() {
    typeset(document.body);
    new MutationObserver(records=>{
      const fresh=new Set();
      for(const record of records)for(const n of record.addedNodes){
        const parent=n.nodeType===Node.ELEMENT_NODE?n:n.parentElement;
        if(parent && !parent.closest(".katex,.inline-equation,.display-equation") &&
           (parent.textContent.includes("\\(")||parent.textContent.includes("\\["))) fresh.add(parent);
      }
      fresh.forEach(typeset);
    }).observe(document.body,{childList:true,subtree:true,characterData:true});
  }
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start);else start();
})();
