document.querySelector('nav button').onclick=()=>window.print()
document.querySelector('#suggest')?.addEventListener('click',e=>{
 const box=document.querySelector('[name=terms]')
 if(!box.value||confirm('Replace the current terms with Saiko terms?'))box.value=e.target.dataset.terms
})
