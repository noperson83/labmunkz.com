(() => {
  const root=document.getElementById('helperPage');if(!root)return;
  const $=id=>document.getElementById(id);
  const token=root.querySelector('[name=csrfmiddlewaretoken]').value;
  async function post(url,data) {
    const response=await fetch(url,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':token},body:JSON.stringify(data),cache:'no-store'});
    if(response.redirected)throw new Error('Your session expired. Log in again.');
    const result=await response.json();if(!response.ok)throw new Error(result.error||'Request failed.');return result;
  }
  $('helperPairForm').addEventListener('submit',async event=>{
    event.preventDefault();const button=event.currentTarget.querySelector('button');button.disabled=true;
    try {
      const result=await post(root.dataset.pair,{label:$('helperLabel').value});
      $('helperCode').value=result.code;$('helperPairResult').hidden=false;
      $('helperExpiry').textContent='One use / expires in 10 minutes';$('helperStatus').textContent='Pairing code ready.';
      setTimeout(()=>{$('helperCode').value='';$('helperPairResult').hidden=true;},result.expires_in*1000);
    }catch(error){$('helperStatus').textContent=error.message;}finally{button.disabled=false;}
  });
  $('helperCopy').addEventListener('click',async()=>{try{await navigator.clipboard.writeText($('helperCode').value);$('helperStatus').textContent='Pairing code copied.';}catch{$('helperCode').select();$('helperStatus').textContent='Copy the selected code.';}});
  root.querySelectorAll('[data-revoke]').forEach(button=>button.addEventListener('click',async()=>{
    if(!confirm('Disconnect this computer and cancel its current processing job?'))return;
    button.disabled=true;
    try{await post(button.dataset.revoke,{});button.closest('.helper-device').remove();$('helperStatus').textContent='Computer disconnected.';}catch(error){$('helperStatus').textContent=error.message;button.disabled=false;}
  }));
})();
